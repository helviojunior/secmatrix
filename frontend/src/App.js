import React, { useEffect, useState, useCallback, useRef } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "contexts/AuthContext";
import { UiSettingsProvider } from "contexts/UiSettingsContext";
import { I18nProvider } from "i18n";
import AppLayout from "components/layout/AppLayout";
import Login from "pages/Login";
import Setup from "pages/Setup";
import BootStatus from "pages/BootStatus";
import OidcCallback from "pages/OidcCallback";
import Dashboard from "pages/Dashboard";
import Companies from "pages/admin/Companies";
import CompanyForm from "pages/admin/CompanyForm";
import AdminSettings from "pages/admin/Settings";
import UsersList from "pages/users/UsersList";
import UserForm from "pages/users/UserForm";
import PentestList from "pages/pentests/PentestList";
import PentestForm from "pages/pentests/PentestForm";
import PentestDashboard from "pages/pentests/PentestDashboard";
import PentestTechnique from "pages/pentests/PentestTechnique";
import PentestOwaspItem from "pages/pentests/PentestOwaspItem";
import ActivityForm from "pages/pentests/ActivityForm";
import PentestReports from "pages/pentests/PentestReports";
import RetestList from "pages/pentests/RetestList";
import RetestDetail from "pages/pentests/RetestDetail";
import RetestActivityPage from "pages/pentests/RetestActivityPage";
import UnlinkedActivities from "pages/pentests/UnlinkedActivities";
import ActivityList from "pages/pentests/ActivityList";
import DetectionList from "pages/pentests/DetectionList";
import DetectionForm from "pages/pentests/DetectionForm";
import DependencyGraph from "pages/pentests/DependencyGraph";
import Timeline from "pages/pentests/Timeline";
import ChatGPTSettingsPage from "pages/admin/ChatGPTSettings";
import PentestTypes from "pages/admin/PentestTypes";
import PentestTypeForm from "pages/admin/PentestTypeForm";
import PptxTemplates from "pages/admin/PptxTemplates";
import PptxTemplateDetail from "pages/admin/PptxTemplateDetail";
import PptxLayoutMapping from "pages/admin/PptxLayoutMapping";
import ReportThemes from "pages/admin/ReportThemes";
import Backup from "pages/admin/Backup";
import ReportThemeForm from "pages/admin/ReportThemeForm";
import ApiDocs from "pages/admin/ApiDocs";
import McpDocs from "pages/admin/McpDocs";
import Profile from "pages/Profile";
import SessionExpiredModal from "components/SessionExpiredModal";
import api from "lib/api";
import "./App.css";

// The document editor pulls in the rich-text engine, so it is only loaded when
// someone actually opens it.
const EvidenceEditorPage = React.lazy(() =>
  import("pages/pentests/EvidenceEditorPage")
);

function App() {
  const [darkMode, setDarkMode] = useState(true);
  // Boot gate. The app cannot route until the first /api/auth/config/ succeeds:
  //   'loading' -> first call in flight
  //   'error'   -> call failed (backend starting / 502): show a status box and
  //                keep retrying, instead of falling through to the login screen
  //   'ready'   -> config loaded; `setupCompleted` is meaningful
  const [bootState, setBootState] = useState("loading");
  // false = the super-admin has no password yet (route everything to /setup).
  const [setupCompleted, setSetupCompleted] = useState(true);
  const retryTimer = useRef(null);

  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  }, [darkMode]);

  const loadConfig = useCallback(() => {
    if (retryTimer.current) {
      clearTimeout(retryTimer.current);
      retryTimer.current = null;
    }
    return api.get("/api/auth/config/")
      .then((res) => {
        setSetupCompleted(res.data?.setup_completed !== false);
        setBootState("ready");
      })
      .catch(() => {
        // Backend unreachable / 5xx (e.g. still starting). Show the status box
        // and retry automatically so it recovers on its own.
        setBootState("error");
        retryTimer.current = setTimeout(loadConfig, 5000);
      });
  }, []);

  useEffect(() => {
    loadConfig();
    return () => {
      if (retryTimer.current) clearTimeout(retryTimer.current);
    };
  }, [loadConfig]);

  return (
    <div className="App">
      <BrowserRouter>
        {/* idioma pré-login resolvido no provider; após o login adotamos o do
            usuário/empresa (ver AuthContext). */}
        <I18nProvider>
        <AuthProvider>
          <UiSettingsProvider>
          <SessionExpiredModal />
          <React.Suspense fallback={null}>
          {bootState !== "ready" ? (
          <BootStatus variant={bootState} onRetry={loadConfig} />
          ) : setupCompleted === false ? (
          <Routes>
            <Route path="/setup" element={<Setup onCompleted={() => setSetupCompleted(true)} />} />
            <Route path="*" element={<Navigate to="/setup" replace />} />
          </Routes>
          ) : (
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/sso/callback" element={<OidcCallback />} />

            {/* Authenticated routes */}
            <Route element={<AppLayout darkMode={darkMode} setDarkMode={setDarkMode} />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/users" element={<UsersList />} />
              <Route path="/users/new" element={<UserForm />} />
              <Route path="/users/:id/edit" element={<UserForm />} />
              <Route path="/pentests" element={<PentestList />} />
              <Route path="/pentests/new" element={<PentestForm />} />
              <Route path="/pentests/:id" element={<PentestDashboard />} />
              <Route path="/pentests/:id/technique/:techniqueId" element={<PentestTechnique />} />
              <Route path="/pentests/:id/technique/:techniqueId/activity/new" element={<ActivityForm />} />
              <Route path="/pentests/:id/technique/:techniqueId/activity/:activityId/edit" element={<ActivityForm />} />
              <Route path="/pentests/:id/technique/:techniqueId/activity/:activityId/editor" element={<EvidenceEditorPage />} />
              <Route path="/pentests/:id/owasp/:owaspItemId" element={<PentestOwaspItem />} />
              <Route path="/pentests/:id/owasp/:owaspItemId/activity/new" element={<ActivityForm />} />
              <Route path="/pentests/:id/owasp/:owaspItemId/activity/:activityId/edit" element={<ActivityForm />} />
              <Route path="/pentests/:id/owasp/:owaspItemId/activity/:activityId/editor" element={<EvidenceEditorPage />} />
              <Route path="/pentests/:id/activities" element={<ActivityList />} />
              <Route path="/pentests/:id/unlinked" element={<UnlinkedActivities />} />
              <Route path="/pentests/:id/detections" element={<DetectionList />} />
              <Route path="/pentests/:id/detections/:activityId" element={<DetectionForm />} />
              <Route path="/pentests/:id/retests" element={<RetestList />} />
              <Route path="/pentests/:id/retests/:retestId" element={<RetestDetail />} />
              <Route path="/pentests/:id/retests/:retestId/activity/:retestActivityId" element={<RetestActivityPage />} />
              <Route path="/pentests/:id/dependencies" element={<DependencyGraph />} />
              <Route path="/pentests/:id/timeline" element={<Timeline />} />
              <Route path="/pentests/:id/reports" element={<PentestReports />} />
              <Route path="/pentests/:id/edit" element={<PentestForm />} />
              <Route path="/admin/companies" element={<Companies />} />
              <Route path="/admin/companies/new" element={<CompanyForm />} />
              <Route path="/admin/companies/:id/edit" element={<CompanyForm />} />
              <Route path="/admin/pentest-types" element={<PentestTypes />} />
              <Route path="/admin/pentest-types/new" element={<PentestTypeForm />} />
              <Route path="/admin/pentest-types/:id/edit" element={<PentestTypeForm />} />
              <Route path="/admin/pptx-templates" element={<PptxTemplates />} />
              <Route path="/admin/pptx-templates/:id" element={<PptxTemplateDetail />} />
              <Route path="/admin/pptx-templates/:id/layouts/:layoutId/mapping" element={<PptxLayoutMapping />} />
              <Route path="/admin/pptx-templates/:id/component/:componentType/mapping" element={<PptxLayoutMapping />} />
              <Route path="/admin/report-themes" element={<ReportThemes />} />
              <Route path="/admin/report-themes/new" element={<ReportThemeForm />} />
              <Route path="/admin/report-themes/:id/edit" element={<ReportThemeForm />} />
              <Route path="/admin/chatgpt" element={<ChatGPTSettingsPage />} />
              <Route path="/admin/backup" element={<Backup />} />
              <Route path="/admin/settings" element={<AdminSettings />} />
              <Route path="/admin/api-docs" element={<ApiDocs />} />
              <Route path="/admin/mcp-docs" element={<McpDocs />} />
              <Route path="/profile" element={<Profile />} />
            </Route>

            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
          )}
          </React.Suspense>
          </UiSettingsProvider>
        </AuthProvider>
        </I18nProvider>
      </BrowserRouter>
    </div>
  );
}

export default App;
