/**
 * Thin client for the FastAPI backend (backend/app). In development Vite proxies `/api` to
 * http://127.0.0.1:8000; set VITE_API_BASE_URL to point a production build elsewhere.
 */
import type { AppletAction, DeviceStatus, SecurityStatus } from '../data/devices';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? '';

export const DATASET_EXPORT_URL = `${API_BASE}/api/devices/export.csv`;

// Set once at startup by the dataset loader: true when the dashboard's data came from the
// backend, false when it fell back to the bundled read-only CSV snapshot.
let apiAvailable = false;

export function setApiAvailable(value: boolean): void {
  apiAvailable = value;
}

/** Whether changes made in the UI are saved to the database. */
export function isApiAvailable(): boolean {
  return apiAvailable;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// ---- Session ------------------------------------------------------------------------------
// The bearer token lives in sessionStorage: it survives a page refresh but is dropped when the
// tab closes. The server also expires it (8 hours by default).

export type UserRole = 'admin' | 'operator' | 'viewer';

export interface AuthUser {
  id: number;
  username: string;
  fullName: string;
  role: UserRole;
}

/**
 * Demo mode (`npm run dev:demo`, `npm run build:demo`): runs the frontend with no backend.
 * There's no sign-in, data comes from the bundled CSV snapshot, and changes stay on screen
 * only. Set by VITE_DEMO_MODE in .env.demo.
 */
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true';

// Operator role so the edit buttons work; with no backend they change the screen only.
export const DEMO_USER: AuthUser = { id: 0, username: 'demo', fullName: 'Demo User', role: 'operator' };

interface StoredSession {
  token: string;
  user: AuthUser;
  expiresAt: string;
}

const SESSION_KEY = 'iotDashboardSession';

function readSession(): StoredSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw) as StoredSession;
    if (!session.token || Date.parse(session.expiresAt) <= Date.now()) {
      sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    return session;
  } catch {
    return null;
  }
}

let session: StoredSession | null = readSession();

export function getCurrentUser(): AuthUser | null {
  if (DEMO_MODE) return DEMO_USER;
  return session?.user ?? null;
}

export function canEdit(user: AuthUser | null = getCurrentUser()): boolean {
  return user?.role === 'admin' || user?.role === 'operator';
}

export function clearSession(): void {
  session = null;
  try {
    sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage blocked — the in-memory session is already gone */
  }
}

let onUnauthorized: ((message: string) => void) | null = null;

/** App registers this to return to the login page when the server rejects the session. */
export function setUnauthorizedHandler(handler: ((message: string) => void) | null): void {
  onUnauthorized = handler;
}

export function authHeaders(): Record<string, string> {
  return session ? { Authorization: `Bearer ${session.token}` } : {};
}

/** Call after any API response: a 401 means the session is gone, so sign out everywhere. */
export function handleUnauthorized(res: Response, message = 'Your session has expired. Please sign in again.'): void {
  if (res.status !== 401 || !session) return;
  clearSession();
  onUnauthorized?.(message);
}

export async function login(username: string, password: string): Promise<AuthUser> {
  const result = await request<{ accessToken: string; expiresAt: string; user: AuthUser }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
  session = { token: result.accessToken, user: result.user, expiresAt: result.expiresAt };
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    /* storage blocked — stays signed in for this page load only */
  }
  return result.user;
}

// ---- Requests -----------------------------------------------------------------------------

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...authHeaders(), ...init?.headers },
    });
  } catch {
    throw new ApiError(0, 'Could not reach the server. Is the backend running?');
  }
  handleUnauthorized(res);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === 'string') detail = body.detail;
      else if (Array.isArray(body?.detail) && body.detail[0]?.msg) detail = body.detail[0].msg;
    } catch {
      // The backend always answers errors in JSON. A non-JSON 5xx comes from the dev proxy
      // when nothing is listening behind it.
      if (res.status >= 500) throw new ApiError(0, 'Could not reach the server. Is the backend running?');
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

/** Subset of the backend's DeviceOut the UI needs back after a write. */
export interface ApiDevice {
  deviceId: string;
  status: DeviceStatus;
  security: SecurityStatus;
  applet: string;
  appletAction: AppletAction;
}

export interface DeviceHistoryEntry {
  id: number;
  deviceId: string;
  field: string;
  oldValue: string | null;
  newValue: string;
  changedAt: string;
  changedBy: string;
  note: string | null;
}

export interface BulkAppletUpgradeResult {
  updated: number;
  targetVersion: string;
  deviceIds: string[];
}

const enc = encodeURIComponent;

export function updateDevice(
  deviceId: string,
  changes: { status?: DeviceStatus; security?: SecurityStatus; note?: string }
): Promise<ApiDevice> {
  return request(`/api/devices/${enc(deviceId)}`, { method: 'PATCH', body: JSON.stringify(changes) });
}

export function upgradeApplet(deviceId: string, targetVersion: string): Promise<ApiDevice> {
  return request(`/api/devices/${enc(deviceId)}/applet-upgrade`, {
    method: 'POST',
    body: JSON.stringify({ targetVersion }),
  });
}

export function bulkUpgradeApplet(count: number, targetVersion: string): Promise<BulkAppletUpgradeResult> {
  return request('/api/devices/applet-upgrade/bulk', {
    method: 'POST',
    body: JSON.stringify({ count, targetVersion }),
  });
}

export function getDeviceHistory(deviceId: string): Promise<DeviceHistoryEntry[]> {
  return request(`/api/devices/${enc(deviceId)}/history`);
}
