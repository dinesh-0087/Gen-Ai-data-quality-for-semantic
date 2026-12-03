from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path

from fastapi import HTTPException, status

from .config import settings

VALID_BUCKETS = {"dq-originals", "dq-processed", "dq-reports"}


def _bucket_root(bucket: str) -> Path:
    if bucket not in VALID_BUCKETS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage bucket.")
    root = (settings.storage_dir / bucket).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_private_path(bucket: str, storage_path: str) -> Path:
    root = _bucket_root(bucket)
    candidate = (root / storage_path).resolve()
    if root not in candidate.parents and candidate != root:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid storage path traversal attempt.")
    return candidate


def save_private_bytes(bucket: str, owner_id: str, relative_subpath: str, content: bytes) -> tuple[str, Path, str]:
    storage_path = f"{owner_id}/{relative_subpath}".replace("\\", "/")
    full_path = resolve_private_path(bucket, storage_path)
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(content)
    sha256 = hashlib.sha256(content).hexdigest()
    return storage_path, full_path, sha256


def create_signed_download_token(bucket: str, storage_path: str, owner_id: str, expires_in_seconds: int = 900) -> str:
    exp = int(time.time()) + expires_in_seconds
    payload = f"{bucket}|{storage_path}|{owner_id}|{exp}"
    sig = hmac.new(settings.jwt_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def verify_signed_download_token(bucket: str, storage_path: str, owner_id: str, token: str) -> bool:
    try:
        exp_str, sig = token.split(".", 1)
        exp = int(exp_str)
        if time.time() > exp:
            return False
        payload = f"{bucket}|{storage_path}|{owner_id}|{exp}"
        expected = hmac.new(settings.jwt_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)
    except Exception:
        return False


def delete_private_file(bucket: str, storage_path: str) -> bool:
    try:
        path = resolve_private_path(bucket, storage_path)
        if path.exists() and path.is_file():
            path.unlink()
            return True
    except Exception:
        pass
    return False
