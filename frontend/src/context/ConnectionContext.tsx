import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { checkHealth } from '../services/api';

interface ConnectionContextType {
  isConnected: boolean;
  latencyMs: number | null;
  lastChecked: Date | null;
  refreshKey: number;
  triggerRefresh: () => void;
  checkStatus: () => Promise<void>;
}

const ConnectionContext = createContext<ConnectionContextType | undefined>(undefined);

export const ConnectionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [isConnected, setIsConnected] = useState<boolean>(true);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);
  const [refreshKey, setRefreshKey] = useState<number>(0);

  const triggerRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  const checkStatus = useCallback(async () => {
    const start = performance.now();
    try {
      await checkHealth();
      setLatencyMs(Math.round(performance.now() - start));
      setIsConnected(true);
      setLastChecked(new Date());
    } catch (err) {
      setIsConnected(false);
      setLatencyMs(null);
      setLastChecked(new Date());
    }
  }, []);

  useEffect(() => {
    checkStatus();
    const interval = setInterval(checkStatus, 10000);
    return () => clearInterval(interval);
  }, [checkStatus]);

  return (
    <ConnectionContext.Provider
      value={{
        isConnected,
        latencyMs,
        lastChecked,
        refreshKey,
        triggerRefresh,
        checkStatus,
      }}
    >
      {children}
    </ConnectionContext.Provider>
  );
};

export const useConnection = () => {
  const context = useContext(ConnectionContext);
  if (!context) throw new Error('useConnection must be used within ConnectionProvider');
  return context;
};
