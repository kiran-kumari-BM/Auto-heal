import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppLayout } from './components/layout/AppLayout';
import { Overview } from './pages/Overview';
import { Infrastructure } from './pages/Infrastructure';
import { Monitoring } from './pages/Monitoring';
import { Incidents } from './pages/Incidents';
import { Diagnosis } from './pages/Diagnosis';
import { RecoveryCenter } from './pages/RecoveryCenter';
import { RecoveryHistory } from './pages/RecoveryHistory';
import { AuditLogs } from './pages/AuditLogs';
import { Policies } from './pages/Policies';
import { DemoLab } from './pages/DemoLab';
import { Analytics } from './pages/Analytics';
import { Settings } from './pages/Settings';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<AppLayout />}>
          <Route index element={<Overview />} />
          <Route path="infrastructure" element={<Infrastructure />} />
          <Route path="monitoring" element={<Monitoring />} />
          <Route path="incidents" element={<Incidents />} />
          <Route path="diagnosis" element={<Diagnosis />} />
          <Route path="recovery-center" element={<RecoveryCenter />} />
          <Route path="recovery-history" element={<RecoveryHistory />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="audit-logs" element={<AuditLogs />} />
          <Route path="policies" element={<Policies />} />
          <Route path="demo-lab" element={<DemoLab />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
