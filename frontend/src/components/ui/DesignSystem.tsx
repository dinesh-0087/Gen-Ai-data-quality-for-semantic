import React from 'react';
import { Loader2 } from 'lucide-react';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: Array<string | undefined | null | false>) {
  return twMerge(clsx(inputs));
}

export const GlassCard: React.FC<
  React.HTMLAttributes<HTMLDivElement> & { hoverable?: boolean }
> = ({ children, className, hoverable = false, ...props }) => (
  <div
    className={cn(
      'glass-card rounded-2xl transition-all duration-200',
      hoverable && 'hover:shadow-glass-hover hover:border-accent-blue/30',
      className
    )}
    {...props}
  >
    {children}
  </div>
);

export const CardHeader: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({
  children,
  className,
  ...props
}) => (
  <div
    className={cn(
      'px-6 py-4 border-b border-matte-border/70 flex items-center justify-between gap-3',
      className
    )}
    {...props}
  >
    {children}
  </div>
);

export const CardBody: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({
  children,
  className,
  ...props
}) => (
  <div className={cn('p-6', className)} {...props}>
    {children}
  </div>
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'lavender' | 'outline' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
  leftIcon?: React.ReactNode;
}

export const Button: React.FC<ButtonProps> = ({
  children,
  className,
  variant = 'primary',
  size = 'md',
  isLoading = false,
  leftIcon,
  disabled,
  ...props
}) => {
  const variants = {
    primary: 'bg-accent-blue text-white hover:bg-accent-blue-hover shadow-soft-sm',
    lavender: 'bg-accent-lavender text-white hover:bg-accent-lavender-hover shadow-soft-sm',
    outline: 'bg-white/80 text-ink-800 border border-matte-border hover:bg-matte-subtle/60',
    ghost: 'text-ink-600 hover:bg-matte-subtle/60 hover:text-ink-900',
    danger: 'bg-status-danger text-white hover:opacity-90 shadow-soft-sm',
  };
  const sizes = {
    sm: 'text-xs px-3 py-1.5 gap-1.5 rounded-lg',
    md: 'text-sm px-4 py-2 gap-2 rounded-xl',
    lg: 'text-sm px-5 py-2.5 gap-2 rounded-xl',
  };
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-accent-blue/30 disabled:opacity-50 disabled:cursor-not-allowed select-none',
        variants[variant],
        sizes[size],
        className
      )}
      disabled={disabled || isLoading}
      {...props}
    >
      {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : leftIcon}
      <span>{children}</span>
    </button>
  );
};

export const Badge: React.FC<
  React.HTMLAttributes<HTMLSpanElement> & {
    tone?: 'blue' | 'lavender' | 'success' | 'warning' | 'danger' | 'neutral';
  }
> = ({ children, className, tone = 'neutral', ...props }) => {
  const tones = {
    blue: 'bg-accent-blue-soft text-accent-blue border-accent-blue/20',
    lavender: 'bg-accent-lavender-soft text-accent-lavender border-accent-lavender/20',
    success: 'bg-status-success-soft text-status-success border-status-success/20',
    warning: 'bg-status-warning-soft text-status-warning border-status-warning/20',
    danger: 'bg-status-danger-soft text-status-danger border-status-danger/20',
    neutral: 'bg-matte-subtle text-ink-700 border-matte-border',
  };
  return (
    <span
      className={cn(
        'inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border',
        tones[tone],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
};

export const PageHeader: React.FC<{
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}> = ({ title, subtitle, actions }) => (
  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
    <div>
      <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-ink-900">{title}</h1>
      {subtitle && <p className="text-sm text-ink-600 mt-1">{subtitle}</p>}
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

export const StatTile: React.FC<{
  label: string;
  value: string | number;
  hint?: string;
  icon: React.ReactNode;
  accent?: 'blue' | 'lavender' | 'success' | 'warning' | 'danger';
}> = ({ label, value, hint, icon, accent = 'blue' }) => {
  const iconColors = {
    blue: 'bg-accent-blue-soft text-accent-blue',
    lavender: 'bg-accent-lavender-soft text-accent-lavender',
    success: 'bg-status-success-soft text-status-success',
    warning: 'bg-status-warning-soft text-status-warning',
    danger: 'bg-status-danger-soft text-status-danger',
  };
  return (
    <GlassCard hoverable className="p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium text-ink-500 uppercase tracking-wider">{label}</p>
          <p className="text-2xl font-semibold text-ink-900 mt-1.5 tabular-nums">{value}</p>
          {hint && <p className="text-xs text-ink-500 mt-1">{hint}</p>}
        </div>
        <div className={cn('p-2.5 rounded-xl', iconColors[accent])}>{icon}</div>
      </div>
    </GlassCard>
  );
};

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <GlassCard className="p-10 text-center">
    <div className="w-12 h-12 rounded-2xl bg-accent-blue-soft text-accent-blue flex items-center justify-center mx-auto mb-3">
      {icon}
    </div>
    <h3 className="text-sm font-semibold text-ink-900">{title}</h3>
    <p className="text-xs text-ink-600 mt-1 max-w-md mx-auto">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </GlassCard>
);

export function formatBytes(bytes: number): string {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}
