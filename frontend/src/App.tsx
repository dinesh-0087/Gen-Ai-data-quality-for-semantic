import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { AppShell } from './components/layout/AppShell';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { UniversalUploadPage } from './pages/UniversalUploadPage';
import { DataProfilingPage } from './pages/DataProfilingPage';
import { ProcessingHistoryPage } from './pages/ProcessingHistoryPage';
import { SettingsPage } from './pages/SettingsPage';
import { QualityAssessmentPage } from './pages/QualityAssessmentPage';
import { KnowledgeGraphPage } from './pages/KnowledgeGraphPage';
import { AIAnalysisPage } from './pages/AIAnalysisPage';
import { AIRepairStudioPage } from './pages/AIRepairStudioPage';
import { DocumentDatasetCleaningPage } from './pages/DocumentDatasetCleaningPage';
import { ImageEnhancementPage } from './pages/ImageEnhancementPage';
import { AudioEnhancementPage } from './pages/AudioEnhancementPage';
import { VideoEnhancementPage } from './pages/VideoEnhancementPage';
import { QualityAnalyticsPage } from './pages/QualityAnalyticsPage';
import { ReportsExportsPage } from './pages/ReportsExportsPage';

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-xs text-ink-600">
        Loading Generative AI-Driven Data Quality Assessment Platform...
      </div>
    );
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => (
  <BrowserRouter>
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <AppShell />
            </ProtectedRoute>
          }
        >
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="upload" element={<UniversalUploadPage />} />
          <Route path="profiling" element={<DataProfilingPage />} />
          <Route path="quality" element={<QualityAssessmentPage />} />
          <Route path="knowledge-graph" element={<KnowledgeGraphPage />} />
          <Route path="ai-analysis" element={<AIAnalysisPage />} />
          <Route path="repair-studio" element={<AIRepairStudioPage />} />
          <Route path="cleaning" element={<DocumentDatasetCleaningPage />} />
          <Route path="enhance/image" element={<ImageEnhancementPage />} />
          <Route path="enhance/audio" element={<AudioEnhancementPage />} />
          <Route path="enhance/video" element={<VideoEnhancementPage />} />
          <Route path="analytics" element={<QualityAnalyticsPage />} />
          <Route path="reports" element={<ReportsExportsPage />} />
          <Route path="history" element={<ProcessingHistoryPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Routes>
    </AuthProvider>
  </BrowserRouter>
);

export default App;
