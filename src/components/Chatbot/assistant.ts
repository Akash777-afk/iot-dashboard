/**
 * Dashboard Assistant: answers questions from the device data already loaded in the browser
 * (src/data/devices.ts). It matches keywords rather than using an AI model, so it works offline
 * and in demo mode, and every number it gives comes straight from the live dataset.
 *
 * To plug in a real language model later, replace `answer()` with a call to a backend endpoint
 * and keep the same `BotReply` shape so the chat UI doesn't change.
 */
import {
  CUSTOMERS,
  DEVICE_TYPES,
  LOCATIONS,
  getAppletUpdateCount,
  getCustomerDisplayName,
  getDeviceById,
  getDeviceStatusCounts,
  getDeviceTypeCounts,
  getIssueBreakdown,
  getIssueCategoryCounts,
  getSecurityBlacklistedCount,
  getTotalRecords,
  queryAllDevices,
  queryDevices,
  type CustomerName,
  type DeviceStatus,
  type DeviceTypeName,
  type IssueCategory,
  type LocationName,
} from '../../data/devices';

export interface BotAction {
  label: string;
  to: string;
  state?: Record<string, unknown>;
}

export interface BotReply {
  text: string;
  items?: string[];
  /** Render items as a numbered ranking instead of bullets. */
  ordered?: boolean;
  actions?: BotAction[];
}

export const SUGGESTED_QUESTIONS = [
  'How many devices are critical?',
  'Which city has the most critical devices?',
  'Top 5 cell towers with issues',
  'How many devices need an applet update?',
];

// Same number formatting as the rest of the dashboard.
const fmt = (n: number) => n.toLocaleString();
const pct = (part: number, whole: number) => (whole ? `${((part / whole) * 100).toFixed(1)}%` : '0%');

// ---- Recognising things mentioned in the question ------------------------------------------

const STATUS_WORDS: Array<[DeviceStatus, RegExp]> = [
  ['Out of Reach', /out of reach|unreachable|offline/],
  ['Update Available', /update available/],
  ['Degraded', /degraded/],
  ['Active', /\bactive\b/],
];

const CATEGORY_WORDS: Array<[IssueCategory, RegExp]> = [
  ['Critical', /critical/],
  ['Devices at Risk', /at risk|at-risk|\brisk/],
  ['Healthy Devices', /healthy/],
];

const DEVICE_TYPE_WORDS: Array<[DeviceTypeName, RegExp]> = [
  ['Smart Meter', /smart meter|meters?\b/],
  ['Connected Cars', /connected cars?/],
  ['Connected Vehicles', /connected vehicles?/],
  ['POS / Soundbox', /soundbox/],
  ['POS / Payment Connectivity', /payment/],
  ['Vehicle Tracking', /vehicle tracking|tracking/],
];

function findCity(q: string): LocationName | null {
  if (/bangalore/.test(q)) return 'Bengaluru';
  if (/bombay/.test(q)) return 'Mumbai';
  if (/madras/.test(q)) return 'Chennai';
  return LOCATIONS.find((c) => q.includes(c.toLowerCase())) ?? null;
}

function findCustomer(q: string): CustomerName | null {
  for (const name of CUSTOMERS) {
    const aliases = [name, getCustomerDisplayName(name)].map((a) => a.toLowerCase());
    const first = name.split(' ')[0].toLowerCase();
    if (first.length >= 4) aliases.push(first); // "paytm", "torrent", "hyundai", "adani"…
    if (aliases.some((a) => q.includes(a))) return name;
  }
  return null;
}

function findStatus(q: string): DeviceStatus | null {
  return STATUS_WORDS.find(([, re]) => re.test(q))?.[0] ?? null;
}

function findCategory(q: string): IssueCategory | null {
  return CATEGORY_WORDS.find(([, re]) => re.test(q))?.[0] ?? null;
}

function findDeviceType(q: string): DeviceTypeName | null {
  return DEVICE_TYPE_WORDS.find(([, re]) => re.test(q))?.[0] ?? null;
}

const HEALTH_LABEL: Record<IssueCategory, string> = {
  Critical: 'Critical',
  'Devices at Risk': 'At risk',
  'Healthy Devices': 'Healthy',
};

const DEVICE_ID = /\b([a-z]{2,3}-\d{3,7})\b/i;

// ---- Answers ------------------------------------------------------------------------------

function help(): BotReply {
  return {
    text: 'I answer questions using the device data loaded in this dashboard. You can ask me about:',
    items: [
      'Totals: "How many devices are there?"',
      'Health: "How many devices are critical in Chennai?"',
      'Rankings: "Which customer has the most devices at risk?"',
      'Cell towers: "Top 5 cell towers with issues"',
      'Status and security: "How many devices are out of reach?", "blacklisted devices"',
      'Applets: "How many devices need an applet update?"',
      'A single device: type its ID, like SM-177806',
      'Pages: "Open SIM Applet"',
    ],
  };
}

function deviceDetails(id: string): BotReply {
  const record = getDeviceById(id.toUpperCase());
  if (!record) {
    return { text: `I couldn't find a device with the ID ${id.toUpperCase()}. Check the ID and try again.` };
  }
  return {
    text: `${record.deviceId} is a ${record.deviceType} for ${getCustomerDisplayName(record.customer)} in ${record.location}.`,
    items: [
      `Status: ${record.status}`,
      `Security: ${record.security}`,
      `Health: ${HEALTH_LABEL[record.issueCategory]}${record.problem && record.problem !== 'No Issue' ? ` (${record.problem})` : ''}`,
      `SIM applet: ${record.applet}${record.appletAction === 'Update' ? ', update required' : ', up to date'}`,
      `Signal: SINR ${record.sinr ?? '—'} dB, RSRP ${record.rsrp ?? '—'} dBm`,
      `Last reported: ${record.lastReported || '—'}`,
    ],
    actions: [{ label: 'Open device details', to: `/devices/${record.deviceId}`, state: { from: 'dashboard' } }],
  };
}

function overview(): BotReply {
  const total = getTotalRecords();
  const cats = getIssueCategoryCounts();
  return {
    text: `There are ${fmt(total)} devices in total.`,
    items: [
      `Healthy: ${fmt(cats['Healthy Devices'])} (${pct(cats['Healthy Devices'], total)})`,
      `At risk: ${fmt(cats['Devices at Risk'])} (${pct(cats['Devices at Risk'], total)})`,
      `Critical: ${fmt(cats.Critical)} (${pct(cats.Critical, total)})`,
    ],
    actions: [{ label: 'View all devices', to: '/devices' }],
  };
}

function ranking(by: 'city' | 'customer', category: IssueCategory | null): BotReply {
  const breakdown = getIssueBreakdown(category ? [category] : null);
  const source: Record<string, number> = by === 'city' ? breakdown.byLocation : breakdown.byCustomer;
  const sorted = Object.entries(source)
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1]);
  if (sorted.length === 0) return { text: 'No devices match that.' };
  const label = (name: string) => (by === 'customer' ? getCustomerDisplayName(name) : name);
  const what = category ? `${category.toLowerCase().replace('devices at risk', 'at-risk')} devices` : 'devices';
  const [topName, topCount] = sorted[0];
  return {
    text: `${label(topName)} has the most ${what}: ${fmt(topCount)}. Full ranking:`,
    items: sorted.slice(0, 7).map(([name, n]) => `${label(name)}: ${fmt(n)}`),
    ordered: true,
    actions: [{ label: 'Open Analytics', to: '/analytics' }],
  };
}

function topCells(category: IssueCategory | null, city: LocationName | null): BotReply {
  const categories: IssueCategory[] = category && category !== 'Healthy Devices' ? [category] : ['Critical', 'Devices at Risk'];
  const tally = new Map<string, { count: number; city: string; problem: string }>();
  for (const cat of categories) {
    const { rows } = queryAllDevices({ issueCategory: cat, location: city });
    for (const r of rows) {
      if (!r.bts) continue;
      const entry = tally.get(r.bts) ?? { count: 0, city: r.location.split(',').pop()?.trim() ?? '', problem: r.problem };
      entry.count++;
      tally.set(r.bts, entry);
    }
  }
  const top = [...tally.entries()].sort((a, b) => b[1].count - a[1].count).slice(0, 5);
  if (top.length === 0) return { text: 'No cell towers have devices with issues for that selection.' };
  const scope = `${categories.length === 1 ? categories[0].toLowerCase() : 'critical or at-risk'} devices${city ? ` in ${city}` : ''}`;
  return {
    text: `The cell towers (BTS) with the most ${scope}:`,
    items: top.map(([bts, e]) => `${bts} (${e.city}): ${fmt(e.count)} devices, ${e.problem}`),
    ordered: true,
    actions: [{ label: 'Open Analytics', to: '/analytics' }],
  };
}

function filteredCount(q: string): BotReply | null {
  const city = findCity(q);
  const customer = findCustomer(q);
  const status = findStatus(q);
  const category = findCategory(q);
  const deviceType = findDeviceType(q);
  const blacklisted = /blacklist/.test(q);
  if (!city && !customer && !status && !category && !deviceType && !blacklisted) return null;

  const { total } = queryDevices({
    location: city,
    customer,
    status,
    issueCategory: category,
    deviceType,
    security: blacklisted ? 'Blacklisted' : null,
    page: 1,
    pageSize: 1,
  });

  const parts = [
    category && category.toLowerCase().replace('devices at risk', 'at-risk').replace('healthy devices', 'healthy'),
    status && `"${status}"`,
    blacklisted && 'blacklisted',
    deviceType ? `${deviceType} devices` : 'devices',
  ].filter(Boolean);
  const where = [customer && `for ${getCustomerDisplayName(customer)}`, city && `in ${city}`].filter(Boolean).join(' ');
  const reply: BotReply = {
    text: `There ${total === 1 ? 'is' : 'are'} ${fmt(total)} ${parts.join(' ')}${where ? ` ${where}` : ''}.`,
  };

  // A little context: share of the whole fleet, and a health split for a plain city/customer question.
  const all = getTotalRecords();
  if (total > 0 && total < all) reply.text += ` That's ${pct(total, all)} of all devices.`;
  if (!category && !status && !blacklisted && (city || customer)) {
    const split = (['Critical', 'Devices at Risk', 'Healthy Devices'] as IssueCategory[]).map((cat) => {
      const n = queryDevices({ location: city, customer, deviceType, issueCategory: cat, page: 1, pageSize: 1 }).total;
      return `${cat === 'Devices at Risk' ? 'At risk' : cat === 'Healthy Devices' ? 'Healthy' : cat}: ${fmt(n)}`;
    });
    reply.items = split;
  }
  // The Devices list can filter by everything here except health category, so only offer the
  // link when it will show exactly the devices just counted.
  if (!category && total > 0) {
    reply.actions = [
      {
        label: 'Show these devices',
        to: '/devices',
        state: {
          statusFilter: status ?? undefined,
          securityFilter: blacklisted ? 'Blacklisted' : undefined,
          customerFilter: customer ?? undefined,
          deviceTypeFilter: deviceType ?? undefined,
          locationFilter: city ?? undefined,
        },
      },
    ];
  }
  return reply;
}

function navigation(q: string): BotReply | null {
  if (!/\b(open|go to|goto|show me the|take me to|navigate)\b/.test(q)) return null;
  const pages: Array<[RegExp, BotAction]> = [
    [/sim|applet/, { label: 'Open SIM Applet', to: '/sim-applet' }],
    [/analytic|kpi/, { label: 'Open Analytics', to: '/analytics' }],
    [/security/, { label: 'Open Security', to: '/devices', state: { tab: 'security' } }],
    [/device/, { label: 'Open Devices', to: '/devices' }],
    [/dashboard|home/, { label: 'Open Dashboard', to: '/' }],
  ];
  const match = pages.find(([re]) => re.test(q));
  return match ? { text: 'Sure, here you go.', actions: [match[1]] } : null;
}

export function answer(question: string): BotReply {
  const q = question.trim().toLowerCase();
  if (!q) return help();

  const id = DEVICE_ID.exec(q);
  if (id) return deviceDetails(id[1]);

  if (/^(hi|hello|hey|hii+|good (morning|afternoon|evening))\b/.test(q) && q.split(/\s+/).length <= 4) {
    return { text: 'Hello! Ask me anything about your devices, or tap one of the suggestions below.' };
  }
  if (/\b(help|what can you|how do i use|what do you)\b/.test(q)) return help();
  if (/\b(thank|thanks|thx)\b/.test(q)) return { text: "You're welcome! Anything else?" };

  const nav = navigation(q);
  if (nav) return nav;

  const category = findCategory(q);
  const city = findCity(q);

  if (/\b(bts|cell|cells|tower|towers|site|sites)\b/.test(q)) return topCells(category, city);

  if (/\b(which|most|top|highest|worst|rank|ranking|compare)\b/.test(q)) {
    if (/\b(customer|customers|client|clients)\b/.test(q)) return ranking('customer', category);
    if (/\b(city|cities|circle|circles|location|locations|region|where)\b/.test(q)) return ranking('city', category);
  }

  if (/applet|firmware update|need(s)? (an )?update|upgrade/.test(q)) {
    const n = getAppletUpdateCount();
    return {
      text: `${fmt(n)} devices need a SIM applet update (${pct(n, getTotalRecords())} of all devices).`,
      actions: [{ label: 'Open SIM Applet', to: '/sim-applet', state: { scrollTo: 'devices-requiring-update' } }],
    };
  }

  if (/blacklist/.test(q) && !city && !findCustomer(q) && !findStatus(q) && !category) {
    const n = getSecurityBlacklistedCount();
    return {
      text: `${fmt(n)} devices are blacklisted (${pct(n, getTotalRecords())} of all devices).`,
      actions: [{ label: 'Open Security', to: '/devices', state: { tab: 'security' } }],
    };
  }

  if (/\b(status|statuses)\b/.test(q) && !findStatus(q)) {
    const counts = getDeviceStatusCounts();
    return {
      text: 'Devices by status:',
      items: Object.entries(counts)
        .sort((a, b) => b[1] - a[1])
        .map(([s, n]) => `${s}: ${fmt(n)}`),
    };
  }

  if (/\b(type|types|kind|kinds)\b/.test(q) && !findDeviceType(q)) {
    const counts = getDeviceTypeCounts();
    return {
      text: 'Devices by type:',
      items: (DEVICE_TYPES as readonly DeviceTypeName[])
        .filter((t) => counts[t] > 0)
        .sort((a, b) => counts[b] - counts[a])
        .map((t) => `${t}: ${fmt(counts[t])}`),
    };
  }

  const counted = filteredCount(q);
  if (counted) return counted;

  if (/\b(how many|total|count|overview|summary|fleet|all devices)\b/.test(q)) return overview();

  return {
    text: "I'm not sure how to answer that yet. I understand questions about device counts, health, cities, customers, cell towers, status, security and applet updates. Try one of these:",
    items: SUGGESTED_QUESTIONS,
  };
}
