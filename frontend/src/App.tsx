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
import { Applications } from './pages/Applications';
import { Settings } from './pages/Settings';
import { Login } from './pages/Login';
import { Signup } from './pages/Signup';
import { useAuth } from './context/AuthContext';

const RequireAuth: React.FC<{ children: React.ReactElement }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen bg-[#060911] flex items-center justify-center text-cyan-400 font-mono text-xs">
        Verifying organization session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return children;
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route
          path="/"
          element={
            <RequireAuth>
              <AppLayout />
            </RequireAuth>
          }
        >
          <Route index element={<Overview />} />
          <Route path="infrastructure" element={<Infrastructure />} />
          <Route path="applications" element={<Applications />} />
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
