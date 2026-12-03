import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard,
  UploadCloud,
  ScanSearch,
  ShieldCheck,
  Share2,
  BrainCircuit,
  Wand2,
  FileSpreadsheet,
  Image as ImageIcon,
  Music,
  Film,
  BarChart3,
  FileDown,
  History,
  Settings,
  Menu,
  X,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  Sun,
  Moon,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { useTheme } from '../../contexts/ThemeContext';
import { Badge, cn } from '../ui/DesignSystem';

export const NAV_ITEMS = [
  { name: 'Dashboard', to: '/dashboard', icon: LayoutDashboard },
  { name: 'Universal Upload', to: '/upload', icon: UploadCloud },
  { name: 'Data Profiling', to: '/profiling', icon: ScanSearch },
  { name: 'Quality Assessment', to: '/quality', icon: ShieldCheck },
  { name: 'Knowledge Graph', to: '/knowledge-graph', icon: Share2 },
  { name: 'AI Analysis', to: '/ai-analysis', icon: BrainCircuit },
  { name: 'AI Repair Studio', to: '/repair-studio', icon: Wand2 },
  { name: 'Document & Dataset Cleaning', to: '/cleaning', icon: FileSpreadsheet },
  { name: 'Image Enhancement', to: '/enhance/image', icon: ImageIcon },
  { name: 'Audio Enhancement', to: '/enhance/audio', icon: Music },
  { name: 'Video Enhancement', to: '/enhance/video', icon: Film },
  { name: 'Quality Analytics', to: '/analytics', icon: BarChart3 },
  { name: 'Reports & Exports', to: '/reports', icon: FileDown },
  { name: 'Processing History', to: '/history', icon: History },
  { name: 'Settings', to: '/settings', icon: Settings },
];

export const AppShell: React.FC = () => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen flex bg-transparent text-ink-900">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-ink-950/30 backdrop-blur-xs lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Frosted Matte Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex flex-col glass-panel border-r border-matte-border/80 transition-all duration-200 lg:static',
          collapsed ? 'w-[74px]' : 'w-64',
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        )}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-matte-border/70">
          <div className={cn('flex items-center gap-2.5 overflow-hidden', collapsed && 'justify-center w-full')}>
            <div className="w-8 h-8 rounded-xl bg-accent-blue text-white flex items-center justify-center font-semibold text-xs shrink-0 shadow-soft-sm">
              DQ
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="text-xs font-semibold text-ink-900 truncate leading-tight">SemanticDQ</p>
                <p className="text-[10px] text-ink-500 truncate">Multimodal AI Platform</p>
              </div>
            )}
          </div>
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="hidden lg:flex p-1.5 rounded-lg text-ink-500 hover:bg-matte-subtle/70 hover:text-ink-900"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
          <button
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1.5 rounded-lg text-ink-500 hover:bg-matte-subtle/70"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 px-2.5 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                title={collapsed ? item.name : undefined}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium transition-colors',
                    isActive
                      ? 'bg-accent-blue text-white shadow-soft-sm'
                      : 'text-ink-700 hover:bg-white/70 hover:text-ink-900',
                    collapsed && 'justify-center px-2'
                  )
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.name}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-matte-border/70">
          <div className={cn('flex items-center gap-2.5 p-2 rounded-xl bg-white/60 border border-matte-border/60', collapsed && 'justify-center')}>
            <div className="w-8 h-8 rounded-full bg-accent-lavender-soft text-accent-lavender flex items-center justify-center text-xs font-semibold shrink-0">
              {user?.full_name?.slice(0, 2).toUpperCase() || 'US'}
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold text-ink-900 truncate">{user?.full_name || 'Public User'}</p>
                <p className="text-[10px] text-ink-500 truncate">Open Access · {user?.role || 'ANALYST'}</p>
              </div>
            )}
            {!collapsed && (
              <button
                onClick={() => logout()}
                className="p-1.5 rounded-lg text-ink-500 hover:text-accent-blue hover:bg-accent-blue-soft/60"
                title="Start fresh guest workspace"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 glass-panel border-b border-matte-border/80 px-4 sm:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-xl text-ink-700 hover:bg-white/70"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <p className="text-xs sm:text-sm font-semibold text-ink-900 truncate">
                Generative AI-Driven Data Quality Assessment for Semantic Web Applications
              </p>
              <p className="text-[11px] text-ink-500 hidden sm:block">
                Multimodal Assessment · RDF/SHACL · Interactive Knowledge Graphs · Open-Source AI Repair
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              title={theme === 'dark' ? 'Switch to Warm Light UI' : 'Switch to Obsidian Dark UI'}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-matte-border bg-matte-surface/90 text-xs font-medium text-ink-700 hover:text-ink-900 hover:border-accent-blue/40 transition-colors shadow-soft-sm"
            >
              {theme === 'dark' ? (
                <>
                  <Sun className="w-3.5 h-3.5 text-status-warning" />
                  <span className="hidden sm:inline">Light</span>
                </>
              ) : (
                <>
                  <Moon className="w-3.5 h-3.5 text-accent-lavender" />
                  <span className="hidden sm:inline">Dark</span>
                </>
              )}
            </button>
            <Badge tone="lavender" className="hidden md:inline-flex">
              Open-Source AI Layer
            </Badge>
            <Badge tone="blue">{user?.role}</Badge>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">
          <div className="max-w-7xl mx-auto">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
};
