import {
  loadMasterRecords,
  type MasterRecord,
  type DeviceTypeName,
  type CustomerName,
  type DeviceStatus,
  type SecurityStatus,
  type IssueCategory,
  type TicketSeverity,
  type AppletAction,
} from './devices';
import { DATASET_EXPORT_URL, DEMO_MODE, authHeaders, handleUnauthorized, setApiAvailable } from '../api/client';

// A deterministic stratified sample (Customer x City x Issue Category x Device Status) of the
// real 1,000,000-row master dataset, reduced to exactly 100,114 rows — see
// scripts/create-reduced-dataset.cjs and docs/dataset-reduction-validation.md for how it was
// built and validated. Every row is a real, unmodified record from the source file; nothing
// here is fabricated or padded.
//
// The live copy of that data now lives in PostgreSQL behind the FastAPI backend, which serves
// it back in this exact CSV format (backend/app/routers/devices.py → export.csv). The static
// file is kept only as a read-only fallback for when the backend isn't running.
const STATIC_SNAPSHOT_URL = `${import.meta.env.BASE_URL}master-dataset-100114.csv`;

export type DatasetSource = 'database' | 'snapshot';

/** The server rejected the session — the user has to sign in again; don't fall back. */
export class SessionExpiredError extends Error {}

async function fetchText(url: string, headers?: Record<string, string>): Promise<string> {
  const res = await fetch(url, { cache: 'no-store', headers });
  if (res.status === 401) {
    handleUnauthorized(res);
    throw new SessionExpiredError('Session expired');
  }
  if (!res.ok) throw new Error(`Failed to fetch ${url}: ${res.status}`);
  // A proxy/dev server with no backend can answer 200 with index.html — reject anything non-CSV.
  const type = res.headers.get('content-type') ?? '';
  if (!type.includes('csv') && !type.includes('text/plain')) {
    throw new Error(`Unexpected content type from ${url}: ${type || 'none'}`);
  }
  return res.text();
}

/**
 * Loads the dataset from the backend (the database is the source of truth), falling back to
 * the bundled snapshot if the API can't be reached. Returns which one was used.
 */
export async function loadRealDataset(): Promise<DatasetSource> {
  if (DEMO_MODE) {
    // No backend in demo mode — go straight to the bundled snapshot.
    parseAndLoad(await fetchText(STATIC_SNAPSHOT_URL));
    setApiAvailable(false);
    return 'snapshot';
  }

  let text: string;
  let source: DatasetSource;
  try {
    text = await fetchText(DATASET_EXPORT_URL, authHeaders());
    source = 'database';
  } catch (err) {
    if (err instanceof SessionExpiredError) throw err;
    console.warn('Backend unavailable — falling back to the read-only CSV snapshot.', err);
    text = await fetchText(STATIC_SNAPSHOT_URL);
    source = 'snapshot';
  }
  parseAndLoad(text);
  setApiAvailable(source === 'database');
  return source;
}

/**
 * Parses the compact CSV produced by scripts/import-master-dataset.ts (then reduced by
 * scripts/create-reduced-dataset.cjs) and loads it as the live dataset. Every field maps 1:1
 * onto a real Excel column with no re-derivation — see that script's column list. A plain
 * split(',') is safe because the preprocessing step splits "Locality, City" into two columns
 * up front, so no field in this file ever contains a comma.
 */
function parseAndLoad(text: string): void {

  const lines = text.split('\n');
  const records: MasterRecord[] = new Array(lines.length);
  let count = 0;

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i];
    if (!line) continue;
    const f = line.split(',');

    records[count++] = {
      meter: f[0],
      deviceId: f[1],
      deviceType: f[0] as DeviceTypeName,
      customer: f[2] as CustomerName,
      location: `${f[3]}, ${f[4]}`,
      firmware: f[5],
      applet: f[6],
      status: f[7] as DeviceStatus,
      security: f[8] as SecurityStatus,
      issueCategory: f[9] as IssueCategory,
      bts: f[10],
      problem: f[11],
      severity: f[12] as TicketSeverity,
      affectedMeters: f[13] ? Number(f[13]) : null,
      sinr: f[14] ? Number(f[14]) : null,
      rsrp: f[15] ? Number(f[15]) : null,
      rssi: f[16] ? Number(f[16]) : null,
      rsrq: f[17] ? Number(f[17]) : null,
      transport: f[18],
      ticketStatus: '',
      appletAction: f[20] as AppletAction,
      lastReported: f[21] ?? '',
    };
  }
  records.length = count;

  loadMasterRecords(records);
}
