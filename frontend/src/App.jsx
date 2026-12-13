import React, { useEffect, useState } from 'react';
import { api } from './api';
import Layout from './components/Layout';
import AnalyticsPage from './pages/AnalyticsPage';
import EvaluationPage from './pages/EvaluationPage';
import IncidentsPage from './pages/IncidentsPage';
import OverviewPage from './pages/OverviewPage';
import PipelinePage from './pages/PipelinePage';
import PromptsPage from './pages/PromptsPage';
import ReportsPage from './pages/ReportsPage';
import ResponsibleAIPage from './pages/ResponsibleAIPage';
import ReviewPage from './pages/ReviewPage';

const VALID_PAGES = new Set([
  'overview',
  'incidents',
  'pipeline',
  'analytics',
  'reports',
  'review',
  'prompts',
  'evaluation',
  'responsible',
]);

function readPageFromPath() {
  if (typeof window === 'undefined') return 'overview';
  const seg = window.location.pathname.replace(/^\/+|\/+$/g, '').split('/')[0];
  return VALID_PAGES.has(seg) ? seg : 'overview';
}

export default function App() {
  const [activePage, setActivePage] = useState(readPageFromPath);
  const [apiConfig, setApiConfig] = useState(null);
  const [activeEngineLabel, setActiveEngineLabel] = useState(null);
  const [availableModes, setAvailableModes] = useState({ gemini_api: false, deterministic_non_ai: true });
  const [displayMode, setDisplayMode] = useState('auto');
  const [batchIds, setBatchIds] = useState([]);

  const publicDemoMode = Boolean(apiConfig?.public_demo_mode);

  const navigateTo = (pageId) => {
    const target = VALID_PAGES.has(pageId) ? pageId : 'overview';
    setActivePage(target);
    if (typeof window !== 'undefined') {
      const nextUrl = target === 'overview' ? '/' : `/${target}`;
      if (window.location.pathname !== nextUrl) {
        window.history.pushState({ page: target }, '', nextUrl);
      }
    }
  };

  useEffect(() => {
    const onPop = () => setActivePage(readPageFromPath());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const refreshGlobalStatus = (modeOverride = displayMode) => {
    api.configStatus().then(setApiConfig).catch(() => {});
    api
      .dashboardOverview(modeOverride)
      .then((ov) => {
        setActiveEngineLabel(ov.engine_label);
        if (ov.available_modes) setAvailableModes(ov.available_modes);
      })
      .catch(() => {});
  };

  useEffect(() => {
    refreshGlobalStatus(displayMode);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [activePage, displayMode]);

  const handleRunBatch = (ids) => {
    setBatchIds(ids);
    navigateTo('pipeline');
  };

  const renderPage = () => {
    switch (activePage) {
      case 'overview':
        return (
          <OverviewPage
            onNavigate={navigateTo}
            apiConfig={apiConfig}
            displayMode={displayMode}
            onDisplayModeChange={setDisplayMode}
            onStateChange={() => refreshGlobalStatus(displayMode)}
          />
        );
      case 'incidents':
        return <IncidentsPage onRunBatch={handleRunBatch} displayMode={displayMode} publicDemoMode={publicDemoMode} />;
      case 'pipeline':
        return (
          <PipelinePage
            preselectedIds={batchIds}
            apiConfig={apiConfig}
            displayMode={displayMode}
            onNavigate={navigateTo}
            onStateChange={() => refreshGlobalStatus(displayMode)}
            publicDemoMode={publicDemoMode}
          />
        );
      case 'analytics':
        return <AnalyticsPage displayMode={displayMode} />;
      case 'reports':
        return <ReportsPage onNavigate={navigateTo} displayMode={displayMode} />;
      case 'review':
        return <ReviewPage onStateChange={() => refreshGlobalStatus(displayMode)} displayMode={displayMode} publicDemoMode={publicDemoMode} />;
      case 'prompts':
        return <PromptsPage apiConfig={apiConfig} publicDemoMode={publicDemoMode} />;
      case 'evaluation':
        return <EvaluationPage apiConfig={apiConfig} publicDemoMode={publicDemoMode} />;
      case 'responsible':
        return <ResponsibleAIPage apiConfig={apiConfig} displayMode={displayMode} />;
      default:
        return (
          <OverviewPage
            onNavigate={navigateTo}
            apiConfig={apiConfig}
            displayMode={displayMode}
            onDisplayModeChange={setDisplayMode}
          />
        );
    }
  };

  return (
    <Layout
      activePage={activePage}
      onNavigate={navigateTo}
      apiConfig={apiConfig}
      activeEngineLabel={activeEngineLabel}
      displayMode={displayMode}
      onDisplayModeChange={setDisplayMode}
      availableModes={availableModes}
    >
      {renderPage()}
    </Layout>
  );
}
