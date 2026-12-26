import { BrowserRouter, HashRouter } from 'react-router-dom';

/**
 * Sandboxed preview frames run on an opaque origin where history.pushState
 * is blocked. Probe once and fall back to hash routing — route structure is
 * identical either way.
 */
function detectRouter() {
  try {
    window.history.pushState(null, '', window.location.href);
    return BrowserRouter;
  } catch {
    return HashRouter;
  }
}
import { ThemeProvider } from '@/context/ThemeContext';
import { AuthProvider } from '@/context/AuthContext';
import { ToastProvider } from '@/context/ToastContext';
import { ProtectedRoute, PublicOnlyRoute, RoleRoute } from '@/router/guards';
import { AppLayout } from '@/components/layout/AppLayout';
import { HomePage } from '@/pages/home/HomePage';
import { LoginPage } from '@/pages/LoginPage';
import { SignupPage } from '@/pages/SignupPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { CasesPage } from '@/pages/cases/CasesPage';
import { CaseLayout } from '@/pages/cases/CaseLayout';
import { CaseOverviewPage } from '@/pages/cases/CaseOverviewPage';
import { CaseGraphPage } from '@/pages/cases/CaseGraphPage';
import { CaseEvidencePage } from '@/pages/cases/CaseEvidencePage';
import { DocumentReviewPage } from '@/pages/cases/DocumentReviewPage';
import { CaseDocumentsPage } from '@/pages/cases/CaseDocumentsPage';
import { CaseEntitiesPage } from '@/pages/cases/CaseEntitiesPage';
import { CaseEntityProfilePage } from '@/pages/cases/CaseEntityProfilePage';
import { CaseRelationshipsPage } from '@/pages/cases/CaseRelationshipsPage';
import { CaseImpactPage } from '@/pages/cases/CaseImpactPage';
import { CaseReportsPage } from '@/pages/cases/CaseReportsPage';
import { CaseTeamPage } from '@/pages/cases/CaseTeamPage';
import { CaseReviewPage } from '@/pages/cases/CaseReviewPage';
import { CaseTimelinePage } from '@/pages/cases/CaseTimelinePage';
import { CaseMapPage } from '@/pages/cases/CaseMapPage';
import { CaseHypothesesPage, CaseContradictionsPage, CaseGapsPage } from '@/pages/cases/CaseRecordPages';
import { InvestigationIntelligencePage } from '@/pages/cases/InvestigationIntelligencePage';
import { CopilotPage } from '@/pages/cases/CopilotPage';
import { CaseCopilotPage } from '@/pages/cases/CaseCopilotPage';
import { CaseSnapshotsPage } from '@/pages/cases/CaseSnapshotsPage';
import { UsersPage } from '@/pages/UsersPage';
import { SettingsPage } from '@/pages/settings/SettingsPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { Navigate, Route, Routes, useParams } from 'react-router-dom';

/**
 * A page about one thing starts afresh when the address names another one.
 * Otherwise the previous case would stay on screen under the new address,
 * also when that case does not exist or may not be opened.
 */
function OnePer({ param, page: Page }) {
  return <Page key={useParams()[param]} />;
}

export default function App() {
  const Router = detectRouter();
  return (
    <Router
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <ThemeProvider>
        <AuthProvider>
          <ToastProvider>
            <Routes>
              {/* Public */}
              <Route
                path="/"
                element={
                  <PublicOnlyRoute>
                    <HomePage />
                  </PublicOnlyRoute>
                }
              />
              <Route
                path="/login"
                element={
                  <PublicOnlyRoute>
                    <LoginPage />
                  </PublicOnlyRoute>
                }
              />
                <Route
                  path="/signup"
                  element={
                    <PublicOnlyRoute>
                      <SignupPage />
                    </PublicOnlyRoute>
                  }
                />

              {/* Protected shell */}
              <Route
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                <Route path="/dashboard" element={<DashboardPage />} />

                {/* Live case area — served by the platform API (backend/) */}
                <Route path="/cases" element={<CasesPage />} />
                <Route path="/cases/:caseId" element={<OnePer param="caseId" page={CaseLayout} />}>
                  <Route index element={<CaseOverviewPage />} />
                  <Route path="team" element={<CaseTeamPage />} />
                  <Route path="documents" element={<CaseDocumentsPage />} />
                  <Route path="entities" element={<CaseEntitiesPage />} />
                  <Route path="entities/:entityId" element={<OnePer param="entityId" page={CaseEntityProfilePage} />} />
                  <Route path="relationships" element={<CaseRelationshipsPage />} />
                  <Route path="graph" element={<CaseGraphPage />} />
                  <Route path="evidence" element={<CaseEvidencePage />} />
                  <Route path="documents/:documentId" element={<OnePer param="documentId" page={DocumentReviewPage} />} />
                  <Route path="timeline" element={<CaseTimelinePage />} />
                  <Route path="map" element={<CaseMapPage />} />
                  <Route path="impact" element={<CaseImpactPage />} />
                  <Route path="hypotheses" element={<CaseHypothesesPage />} />
                  <Route path="contradictions" element={<CaseContradictionsPage />} />
                  <Route path="gaps" element={<CaseGapsPage />} />
                  {/* Trying out what happens without a piece of evidence is on the Impact tab. */}
                  <Route path="simulation" element={<Navigate to="../impact" replace />} />
                  <Route path="investigation" element={<InvestigationIntelligencePage />} />
                  <Route path="copilot" element={<CaseCopilotPage />} />
                  <Route path="reports" element={<CaseReportsPage />} />
                  <Route path="snapshots" element={<CaseSnapshotsPage />} />
                  <Route path="review" element={<CaseReviewPage />} />
                </Route>
                <Route path="/copilot" element={<CopilotPage />} />

                {/* Old addresses: investigations are cases. */}
                <Route path="/investigations/*" element={<Navigate to="/cases" replace />} />
                <Route
                  path="/users"
                  element={
                    <RoleRoute roles={['SUPERVISOR', 'ADMIN']}>
                      <UsersPage />
                    </RoleRoute>
                  }
                />
                <Route path="/settings" element={<SettingsPage />} />
              </Route>

              {/* Fallback */}
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </ToastProvider>
        </AuthProvider>
      </ThemeProvider>
    </Router>
  );
}
