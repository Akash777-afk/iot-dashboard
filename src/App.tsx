import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { AuthContext } from './context/AuthContext';
import { Login } from './pages/Login/Login';
import { Dashboard } from './pages/Dashboard/Dashboard';
import { Devices } from './pages/Devices/Devices';
import { DeviceDetail } from './pages/DeviceDetail/DeviceDetail';
import { SimApplet } from './pages/SimApplet/SimApplet';
import { Analytics } from './pages/Analytics/Analytics';
import { Chatbot } from './components/Chatbot/Chatbot';
import { loadRealDataset, SessionExpiredError, type DatasetSource } from './data/realDataset';
import { resetToDefaultDataset } from './data/devices';
import {
  DEMO_MODE,
  DEMO_USER,
  clearSession,
  getCurrentUser,
  setUnauthorizedHandler,
  type AuthUser,
} from './api/client';

function DatasetLoadingScreen({ error }: { error: string | null }) {
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100vh',
        gap: 12,
        fontFamily: 'inherit',
        color: '#475569',
      }}
    >
      <div
        style={{
          width: 36,
          height: 36,
          border: '3px solid #cbd5e1',
          borderTopColor: '#2563eb',
          borderRadius: '50%',
          animation: 'spin 0.8s linear infinite',
        }}
      />
      <style>{'@keyframes spin { to { transform: rotate(360deg); } }'}</style>
      <p style={{ margin: 0, fontSize: 14 }}>
        {error ? 'Could not load the master dataset — showing sample data instead.' : 'Loading device dataset…'}
      </p>
    </div>
  );
}

function RequireAuth({ authenticated, children }: { authenticated: boolean; children: ReactNode }) {
  if (!authenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

/** Persistent, impossible-to-miss banner shown whenever the app is running on the synthetic
    fallback dataset instead of the real master data — so that never passes as unnoticed. */
function FallbackDataBanner({ onRetry, retrying }: { onRetry: () => void; retrying: boolean }) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 12,
        flexWrap: 'wrap',
        padding: '9px 18px',
        background: '#dc2626',
        color: '#fff',
        fontSize: 13,
        fontWeight: 600,
        textAlign: 'center',
      }}
    >
      <span>⚠ Could not load the real master dataset — every page is showing sample/placeholder data, not your Excel data.</span>
      <button
        type="button"
        onClick={onRetry}
        disabled={retrying}
        style={{
          border: '1px solid rgba(255,255,255,0.6)',
          borderRadius: 6,
          background: 'transparent',
          color: '#fff',
          padding: '3px 10px',
          fontSize: 12,
          fontWeight: 700,
          cursor: retrying ? 'default' : 'pointer',
          opacity: retrying ? 0.6 : 1,
        }}
      >
        {retrying ? 'Retrying…' : 'Retry'}
      </button>
    </div>
  );
}

/** Always shown in demo mode, so nobody mistakes it for the real, saved system. */
function DemoModeBanner() {
  return (
    <div
      role="status"
      style={{
        padding: '8px 18px',
        background: '#dbeafe',
        color: '#1e3a8a',
        borderBottom: '1px solid #93c5fd',
        fontSize: 13,
        fontWeight: 600,
        textAlign: 'center',
      }}
    >
      Demo mode — sample data from the bundled snapshot, no sign-in. Changes you make aren't saved.
    </div>
  );
}

/** Shown when the backend couldn't be reached and the app fell back to the bundled CSV, so
    nobody makes changes believing they're being saved. */
function SnapshotModeBanner({ onRetry, retrying }: { onRetry: () => void; retrying: boolean }) {
  return (
    <div
      role="status"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 12,
        flexWrap: 'wrap',
        padding: '8px 18px',
        background: '#fef3c7',
        color: '#78350f',
        borderBottom: '1px solid #fcd34d',
        fontSize: 13,
        fontWeight: 600,
        textAlign: 'center',
      }}
    >
      <span>Backend offline — showing a read-only snapshot. Changes you make won't be saved.</span>
      <button
        type="button"
        onClick={onRetry}
        disabled={retrying}
        style={{
          border: '1px solid #d97706',
          borderRadius: 6,
          background: 'transparent',
          color: '#78350f',
          padding: '3px 10px',
          fontSize: 12,
          fontWeight: 700,
          cursor: retrying ? 'default' : 'pointer',
          opacity: retrying ? 0.6 : 1,
        }}
      >
        {retrying ? 'Reconnecting…' : 'Reconnect'}
      </button>
    </div>
  );
}

/** Retries the fetch+parse a couple of times before giving up — the dataset file is ~200MB,
    so a transient network/memory hiccup is more likely here than for typical page assets. */
async function loadRealDatasetWithRetries(maxAttempts = 3): Promise<DatasetSource> {
  let lastErr: unknown;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      return await loadRealDataset();
    } catch (err) {
      // Retrying can't fix a rejected session — the user has to sign in again.
      if (err instanceof SessionExpiredError) throw err;
      lastErr = err;
      console.error(`Master dataset load attempt ${attempt}/${maxAttempts} failed:`, err);
    }
  }
  throw lastErr;
}

function App() {
  const navigate = useNavigate();
  // Restored from sessionStorage on refresh; null until someone signs in.
  const [user, setUser] = useState<AuthUser | null>(() => (DEMO_MODE ? DEMO_USER : getCurrentUser()));
  const authenticated = user !== null;
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const [datasetReady, setDatasetReady] = useState(false);
  const [datasetError, setDatasetError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [datasetSource, setDatasetSource] = useState<DatasetSource | null>(null);
  // Bumped on sign-out so a dataset download still in flight can't land after the user left.
  const loadGeneration = useRef(0);

  const signOut = useCallback(
    (notice: string | null) => {
      loadGeneration.current++;
      clearSession();
      resetToDefaultDataset(); // drop the real device data from memory
      setUser(null);
      setDatasetReady(false);
      setDatasetSource(null);
      setDatasetError(null);
      setRetrying(false);
      setLoginNotice(notice);
      navigate('/login', { replace: true });
    },
    [navigate]
  );

  useEffect(() => {
    setUnauthorizedHandler(signOut);
    return () => setUnauthorizedHandler(null);
  }, [signOut]);

  const attemptLoad = () => {
    const generation = loadGeneration.current;
    loadRealDatasetWithRetries()
      .then((source) => {
        if (generation !== loadGeneration.current) return;
        setDatasetSource(source);
        setDatasetError(null);
        setDatasetReady(true);
        setRetrying(false);
      })
      .catch((err) => {
        if (generation !== loadGeneration.current) return;
        if (err instanceof SessionExpiredError) return; // the unauthorized handler already signed out
        console.error('Failed to load master dataset after retries:', err);
        setDatasetError(String(err));
        setDatasetReady(true);
        setRetrying(false);
      });
  };

  // Device data is only fetched once someone is signed in — the API refuses it otherwise.
  useEffect(() => {
    if (authenticated) attemptLoad();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated]);

  const handleRetryClick = () => {
    setRetrying(true);
    attemptLoad();
  };

  const handleLogin = (signedIn: AuthUser) => {
    setLoginNotice(null);
    setUser(signedIn);
    navigate('/', { replace: true });
  };

  const handleLogout = () => signOut(null);

  if (!authenticated) {
    return (
      <Routes>
        <Route path="/login" element={<Login onLogin={handleLogin} notice={loginNotice} />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  if (!datasetReady) {
    return <DatasetLoadingScreen error={datasetError} />;
  }

  return (
    <AuthContext.Provider value={{ authenticated, user, logout: handleLogout }}>
      {datasetError && <FallbackDataBanner onRetry={handleRetryClick} retrying={retrying} />}
      {DEMO_MODE && !datasetError && <DemoModeBanner />}
      {!DEMO_MODE && !datasetError && datasetSource === 'snapshot' && (
        <SnapshotModeBanner onRetry={handleRetryClick} retrying={retrying} />
      )}
      <Routes>
        <Route path="/login" element={<Navigate to="/" replace />} />
        <Route
          path="/"
          element={
            <RequireAuth authenticated={authenticated}>
              <Dashboard />
            </RequireAuth>
          }
        />
        <Route
          path="/devices"
          element={
            <RequireAuth authenticated={authenticated}>
              <Devices />
            </RequireAuth>
          }
        />
        <Route
          path="/devices/:deviceId"
          element={
            <RequireAuth authenticated={authenticated}>
              <DeviceDetail />
            </RequireAuth>
          }
        />
        <Route
          path="/sim-applet"
          element={
            <RequireAuth authenticated={authenticated}>
              <SimApplet />
            </RequireAuth>
          }
        />
        <Route
          path="/analytics"
          element={
            <RequireAuth authenticated={authenticated}>
              <Analytics />
            </RequireAuth>
          }
        />
        {/* Legacy routes folded into the new structure: keep old links working. */}
        <Route path="/onboarding" element={<Navigate to="/devices" replace state={{ tab: 'onboarding' }} />} />
        <Route path="/security" element={<Navigate to="/devices" replace state={{ tab: 'security' }} />} />
        <Route path="/network-kpis" element={<Navigate to="/analytics" replace />} />
        <Route
          path="/default-mapping"
          element={<Navigate to="/sim-applet" replace state={{ tab: 'default-mapping' }} />}
        />
      </Routes>
      {/* Outside the routes so the conversation survives moving between pages. */}
      <Chatbot />
    </AuthContext.Provider>
  );
}

export default App;
