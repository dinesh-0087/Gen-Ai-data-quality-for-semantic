from __future__ import annotations

import io
import math
import os
import struct
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

_TMP_DIR = Path(tempfile.mkdtemp(prefix="dq_phase4_test_"))
os.environ["DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["SQLITE_DB_PATH"] = str(_TMP_DIR / "data" / "test4.db")
os.environ["STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["TEMP_DIR"] = str(_TMP_DIR / "tmp")

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()
client = TestClient(app)


def _make_noisy_image() -> bytes:
    rng = np.random.default_rng(42)
    base = np.full((120, 160, 3), 90, dtype=np.uint8)
    cv2.rectangle(base, (30, 30), (130, 90), (200, 180, 120), -1)
    noisy = np.clip(base.astype(np.int16) + rng.integers(-25, 25, base.shape), 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".png", noisy)
    assert ok
    return buf.tobytes()


def _make_wav_bytes() -> bytes:
    sr = 16000
    dur = 0.6
    n = int(sr * dur)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            sample = int(2000 * math.sin(2 * math.pi * 440.0 * i / sr))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _make_mp4_bytes(tmp_dir: Path) -> bytes:
    p = tmp_dir / "src.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(p), fourcc, 15.0, (160, 120))
    for i in range(12):
        frame = np.full((120, 160, 3), 60 + i * 5, dtype=np.uint8)
        cv2.circle(frame, (30 + i * 8, 60), 15, (220, 200, 160), -1)
        writer.write(frame)
    writer.release()
    return p.read_bytes()


def test_phase4_multimedia_image_audio_video_enhancement():
    token = client.post(
        "/api/auth/login", json={"email": "analyst@semanticdq.local", "password": "Analyst@1234"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Image Enhancement (2x upscale + denoise + CLAHE)
    up_img = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"files": ("noisy.png", _make_noisy_image(), "image/png")},
    )
    assert up_img.status_code == 201
    img_id = up_img.json()["uploaded"][0]["dataset"]["id"]

    img_enh = client.post(
        f"/api/media/image/{img_id}/enhance",
        headers=headers,
        json={"denoise": True, "sharpen": True, "upscale_factor": 2, "enhance_contrast": True},
    )
    assert img_enh.status_code == 200, img_enh.text
    assert img_enh.json()["after"]["width"] == 320
    assert img_enh.json()["after"]["height"] == 240
    assert img_enh.json()["repair_result"]["verification_status"] in ("PASSED", "PASSED_WITH_WARNINGS")

    # 2. Audio Enhancement (WAV -> MP3 + WAV)
    up_aud = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"files": ("tone.wav", _make_wav_bytes(), "audio/wav")},
    )
    assert up_aud.status_code == 201
    aud_id = up_aud.json()["uploaded"][0]["dataset"]["id"]

    aud_mp3 = client.post(
        f"/api/media/audio/{aud_id}/enhance",
        headers=headers,
        json={"denoise": True, "hum_removal": True, "normalize": True, "output_format": "mp3"},
    )
    assert aud_mp3.status_code == 200, aud_mp3.text
    assert aud_mp3.json()["repair_result"]["output_format"] == "mp3"
    assert aud_mp3.json()["repair_result"]["file_size_bytes"] > 0

    # 3. Video Enhancement (160x120 15fps -> 720p 30fps aspect-preserved MP4)
    mp4_bytes = _make_mp4_bytes(_TMP_DIR)
    up_vid = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"files": ("clip.mp4", mp4_bytes, "video/mp4")},
    )
    assert up_vid.status_code == 201
    vid_id = up_vid.json()["uploaded"][0]["dataset"]["id"]

    vid_enh = client.post(
        f"/api/media/video/{vid_id}/enhance",
        headers=headers,
        json={"denoise": True, "target_resolution": "720p", "target_fps": "30", "preserve_aspect_ratio": True},
    )
    assert vid_enh.status_code == 200, vid_enh.text
    assert vid_enh.json()["after"]["height"] == 720
    assert vid_enh.json()["after"]["width"] == 960  # 4:3 aspect ratio preserved!
    assert vid_enh.json()["after"]["fps"] == 30.0
