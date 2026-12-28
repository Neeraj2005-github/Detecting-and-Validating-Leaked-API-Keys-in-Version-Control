import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { lazy, Suspense } from 'react';
import ResearchWorkbenchPage from './pages/ResearchWorkbenchPage';

const Cp1WorkbenchPage = lazy(() => import('./pages/Cp1WorkbenchPage'));

function WorkbenchRoute() {
  const location = useLocation();
  const segment = location.pathname.split('/').filter(Boolean)[1];
  return <Suspense fallback={<p role="status">Loading CP1 workbench…</p>}><Cp1WorkbenchPage tab={segment || 'home'} /></Suspense>;
}

export default function App() {
  return <BrowserRouter>
    <Routes>
      <Route path="/" element={<Navigate to="/workbench" replace />} />
      <Route path="/workbench" element={<ResearchWorkbenchPage />} />
      <Route path="/vaultguard/:tab" element={<WorkbenchRoute />} />
      <Route path="/cp1/:tab" element={<WorkbenchRoute />} />
      <Route path="*" element={<Navigate to="/workbench" replace />} />
    </Routes>
  </BrowserRouter>;
}
