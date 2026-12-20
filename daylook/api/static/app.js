'use strict';
const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const categories = {
  coding: 'Coding',
  research: 'Research & learning',
  writing: 'Writing',
  planning: 'Planning',
  meeting: 'Meetings',
  communication: 'Communication',
  review: 'Review',
  entertainment: 'Entertainment',
  social: 'Social',
  break: 'Break',
  other: 'Other'
};

// Curated soft botanical pastel swatch family — each app/site gets a stable, recognizable pastel color!
const SWATCHES = {
  light: {
    mint:     { bg: '#e6f5ee', fill: 'rgba(67,168,128,0.13)', dot: '#47a680', ink: '#1f6149', ring: 'rgba(71,166,128,0.36)' },
    lavender: { bg: '#eeeafc', fill: 'rgba(134,118,214,0.13)', dot: '#8676d6', ink: '#4c3e8f', ring: 'rgba(134,118,214,0.36)' },
    coral:    { bg: '#fcece8', fill: 'rgba(212,121,100,0.13)', dot: '#d47964', ink: '#8f3f2c', ring: 'rgba(212,121,100,0.36)' },
    sky:      { bg: '#e7f2fa', fill: 'rgba(84,151,201,0.13)', dot: '#5697c9', ink: '#235980', ring: 'rgba(86,151,201,0.36)' },
    orchid:   { bg: '#f6ebf9', fill: 'rgba(173,115,196,0.13)', dot: '#ad73c4', ink: '#6e3b82', ring: 'rgba(173,115,196,0.36)' },
    honey:    { bg: '#fcf5de', fill: 'rgba(207,168,68,0.14)', dot: '#cfa844', ink: '#785a12', ring: 'rgba(207,168,68,0.36)' },
    seafoam:  { bg: '#e5f5f4', fill: 'rgba(72,163,163,0.13)', dot: '#48a3a3', ink: '#1e6363', ring: 'rgba(72,163,163,0.36)' },
    peach:    { bg: '#fbf0e5', fill: 'rgba(204,142,84,0.13)', dot: '#cc8e54', ink: '#804d1f', ring: 'rgba(204,142,84,0.36)' },
    rose:     { bg: '#fbeaf2', fill: 'rgba(204,114,151,0.13)', dot: '#cc7297', ink: '#873357', ring: 'rgba(204,114,151,0.36)' },
    sage:     { bg: '#eef3ef', fill: 'rgba(135,163,144,0.13)', dot: '#7f9e8a', ink: '#425c4b', ring: 'rgba(127,158,138,0.36)' },
    mist:     { bg: '#eff2f5', fill: 'rgba(128,145,158,0.12)', dot: '#8a9ba8', ink: '#455561', ring: 'rgba(138,155,168,0.36)' }
  },
  dusk: {
    mint:     { bg: 'rgba(92,191,150,0.17)',  fill: 'rgba(92,191,150,0.14)',  dot: '#7bd4af', ink: '#b3ebd3', ring: 'rgba(123,212,175,0.42)' },
    lavender: { bg: 'rgba(158,144,232,0.19)', fill: 'rgba(158,144,232,0.14)', dot: '#b6aaf2', ink: '#d8d2fa', ring: 'rgba(182,170,242,0.42)' },
    coral:    { bg: 'rgba(227,138,118,0.18)', fill: 'rgba(227,138,118,0.14)', dot: '#ebaa9b', ink: '#f7cfc6', ring: 'rgba(235,170,155,0.42)' },
    sky:      { bg: 'rgba(104,173,222,0.17)', fill: 'rgba(104,173,222,0.14)', dot: '#86c2eb', ink: '#bddff7', ring: 'rgba(134,194,235,0.42)' },
    orchid:   { bg: 'rgba(196,138,219,0.18)', fill: 'rgba(196,138,219,0.14)', dot: '#d5a4e8', ink: '#ebd0f5', ring: 'rgba(213,164,232,0.42)' },
    honey:    { bg: 'rgba(227,191,96,0.17)',  fill: 'rgba(227,191,96,0.14)',  dot: '#ebd083', ink: '#f7e5b0', ring: 'rgba(235,208,131,0.42)' },
    seafoam:  { bg: 'rgba(96,189,189,0.17)',  fill: 'rgba(96,189,189,0.14)',  dot: '#84d4d4', ink: '#bcebeb', ring: 'rgba(132,212,212,0.42)' },
    peach:    { bg: 'rgba(222,164,108,0.17)', fill: 'rgba(222,164,108,0.14)', dot: '#e5b88a', ink: '#f5d9bc', ring: 'rgba(229,184,138,0.42)' },
    rose:     { bg: 'rgba(224,132,170,0.18)', fill: 'rgba(224,132,170,0.14)', dot: '#eba4c1', ink: '#f7cbe0', ring: 'rgba(235,164,193,0.42)' },
    sage:     { bg: 'rgba(154,181,163,0.17)', fill: 'rgba(154,181,163,0.13)', dot: '#b1cbb9', ink: '#d3e3d8', ring: 'rgba(177,203,185,0.42)' },
    mist:     { bg: 'rgba(156,171,184,0.16)', fill: 'rgba(156,171,184,0.12)', dot: '#adbcc9', ink: '#d1dbe3', ring: 'rgba(173,188,201,0.42)' }
  }
};

// Pin signature pastel hues for the user's most-used apps & sites so every day looks harmonious!
const APP_HUE = {
  'Google Antigravity': 'mint',
  'X': 'lavender',
  'YouTube': 'coral',
  'Voice Record': 'sky',
  'Obsidian': 'orchid',
  'Outlook': 'honey',
  'Gmail': 'honey',
  'WhatsApp': 'seafoam',
  'Discord': 'lavender',
  'Google Search': 'sky',
  'Google Docs': 'sky',
  'Google Sheets': 'mint',
  'Google Slides': 'peach',
  'Google Drive': 'honey',
  'GitHub': 'sage',
  'Daylook': 'seafoam',
  'Instagram': 'rose',
  'Facebook': 'sky',
  'Reddit': 'peach',
  'Xcode': 'sky',
  'Terminal': 'sage',
  'Cursor': 'mint',
  'Claude': 'peach',
  'ChatGPT': 'mint',
  'Gemini': 'lavender',
  'Y Combinator': 'peach',
  'Finder': 'mist',
  'System Settings': 'mist',
  'Chrome browsing': 'mist',
  'Quick glances': 'mist',
};

const HUE_RING = ['mint', 'sky', 'lavender', 'peach', 'seafoam', 'orchid', 'coral', 'honey', 'rose', 'sage'];

function swatchFor(name) {
  const mode = document.documentElement.dataset.theme === 'dusk' ? SWATCHES.dusk : SWATCHES.light;
  if (APP_HUE[name]) return mode[APP_HUE[name]];
  let h = 0;
  for (let i = 0; i < name.length; i++) h = ((h << 5) - h + name.charCodeAt(i)) | 0;
  return mode[HUE_RING[Math.abs(h) % HUE_RING.length]];
}

const isoDate = (d = new Date()) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const duration = seconds => {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return m ? `${h}h ${m}m` : `${h}h`;
};
const monthFormat = new Intl.DateTimeFormat(undefined, {month: 'long', year: 'numeric'});
const dayFormat = new Intl.DateTimeFormat(undefined, {weekday: 'short', day: 'numeric'});

function timeRange(start, end) {
  const withSeconds = start.slice(17, 19) !== '00' || end.slice(17, 19) !== '00';
  const width = withSeconds ? 19 : 16;
  const endTime = end.slice(0, 10) !== start.slice(0, 10)
    ? (withSeconds ? '24:00:00' : '24:00')
    : end.slice(11, width);
  return `${start.slice(11, width)}–${endTime}`;
}

function shortClock(iso) { return (iso || '').slice(11, 16); }

// Soft daylight by default; optional gentle dusk toggle
function applyTheme(theme) {
  if (theme === 'dusk') document.documentElement.dataset.theme = 'dusk';
  else delete document.documentElement.dataset.theme;
  const btn = $('theme-toggle');
  if (btn) btn.textContent = theme === 'dusk' ? '☀' : '☾';
}
applyTheme(localStorage.getItem('daylook-theme') === 'dusk' ? 'dusk' : 'light');
$('theme-toggle')?.addEventListener('click', () => {
  const next = document.documentElement.dataset.theme === 'dusk' ? 'light' : 'dusk';
  localStorage.setItem('daylook-theme', next);
  applyTheme(next);
  renderDay();
});

// =========================================================================
// APP & WEBSITE IDENTIFICATION + SMART SUB-GROUP MAPPING
// =========================================================================
const BROWSERS = new Set([
  'google chrome', 'safari', 'arc', 'firefox', 'brave browser',
  'microsoft edge', 'dia', 'orion', 'zen', 'chromium', 'opera', 'vivaldi'
]);

const TRANSIENT_RE = /^(new tab|untitled|sign in(\s*[-–—·|].*)?|accounts?(\.google\.com)?|loading\.{0,3}|about:blank|extensions|downloads|settings|history|bookmarks|open)$/i;

function cleanTitle(raw) {
  let t = String(raw ?? '')
    .replace(/\s*[🔊🔉🔈🔇🕪-🕭]\uFE0F?\s*$/u, '')
    .replace(/^\(\d+\)\s+/, '')
    .replace(/\s+/g, ' ')
    .trim();
  const searchUrl = t.match(/(?:https?:\/\/)?(?:www\.)?google\.[a-z.]+\/search\?[^ ]*?[?&]?q=([^& ]+)/i);
  if (searchUrl) {
    try {
      const q = decodeURIComponent(searchUrl[1].replace(/\+/g, ' ')).trim();
      if (q) return `${q} - Google Search`;
    } catch { /* keep original */ }
  }
  return t;
}

const KNOWN_SITES = [
  [/\s*\/\s*X$/i, 'X'],
  [/\s*[-–—|·]\s*YouTube$/i, 'YouTube'],
  [/\s*[-–—|·]\s*Google Search$/i, 'Google Search'],
  [/\s*[-–—|·]\s*Wikipedia$/i, 'Wikipedia'],
  [/\s*[-–—|·]\s*GitHub$/i, 'GitHub'],
  [/\s*[-–—|·]\s*Google Docs$/i, 'Google Docs'],
  [/\s*[-–—|·]\s*Google Sheets$/i, 'Google Sheets'],
  [/\s*[-–—|·]\s*Google Slides$/i, 'Google Slides'],
  [/\s*[-–—|·]\s*Google Drive$/i, 'Google Drive'],
  [/\s*[-–—|·]\s*Gmail$/i, 'Gmail'],
  [/\s*[-–—|·]\s*Outlook$/i, 'Outlook'],
  [/\s*[-–—|·]\s*Y Combinator$/i, 'Y Combinator'],
  [/\s*[-–—|·•]\s*Instagram$/i, 'Instagram'],
  [/\s*[-–—|·]\s*Reddit$/i, 'Reddit'],
  [/\s*[-–—|·]\s*Notion$/i, 'Notion'],
  [/\s*[-–—|·]\s*Canvas$/i, 'Canvas'],
  [/\s*[-–—|·]\s*Stack Overflow$/i, 'Stack Overflow'],
  [/\s*[-–—|·]\s*ChatGPT$/i, 'ChatGPT'],
  [/\s*[-–—|·]\s*Claude$/i, 'Claude'],
  [/\s*[-–—|·]\s*Perplexity$/i, 'Perplexity'],
  [/\s*[-–—|·]\s*Figma$/i, 'Figma'],
  [/\s*[-–—|·]\s*Linear$/i, 'Linear'],
  [/\s*[-–—|·]\s*Spotify$/i, 'Spotify'],
  [/\s*[-–—|·]\s*Netflix$/i, 'Netflix'],
  [/\s*[-–—|·]\s*LinkedIn$/i, 'LinkedIn'],
  [/\s*[-–—|·]\s*Hugging Face$/i, 'Hugging Face'],
];

// Classify what *kind* of thing happened inside a specific App/Website (Layer 2 sub-groups!)
function subGroupFor(appSite, itemTitle, rawCategory) {
  const t = itemTitle || '';
  const tl = t.toLowerCase();

  if (appSite === 'X') {
    if (tl === 'home' || tl === 'x' || tl === 'following' || tl === 'for you') return 'Home feed';
    if (/\s+on x:/i.test(t)) return 'Posts & threads';
    if (/\(@[^)]+\)/.test(t)) return 'Profiles';
    if (/\bsearch\b/i.test(t)) return 'X Search';
    if (/\b(notifications?|messages?|bookmarks?|explore|lists?|grok)\b/i.test(t)) return 'Notifications & messages';
    return 'X browsing';
  }

  if (appSite === 'YouTube') {
    if (tl === 'youtube' || tl === 'home' || tl === 'subscriptions') return 'Home & feed';
    if (/\bshorts\b/i.test(t)) return 'Shorts';
    if (/\b(lecture|lec\d+|tutorial|course|explained|intro|data structures|algorithm|system|design|physics|math|circuit|ee\d{4}|cs\d{4}|power system|architecture|paper)\b/i.test(t)) {
      return 'Learning & lectures';
    }
    return 'Videos';
  }

  if (appSite === 'Google Search') {
    if (/\b(yen|hkd|usd|currency|price|cost|convert|¥|\$)\b/i.test(t)) return 'Prices & currency';
    if (/\b(yc|startup|ai|llm|python|swift|github|api|error|code|macos)\b/i.test(t)) return 'Tech & AI';
    return 'Web searches';
  }

  if (appSite === 'Voice Record') {
    if (/system overview|architecture|roadmap/i.test(t)) return 'Architecture & roadmap';
    if (/transcript|backend|sensevoice|cantonese/i.test(t)) return 'Transcription & backend';
    return 'Voice Record';
  }

  if (appSite === 'Obsidian') {
    const note = t.replace(/\s*[-–—]\s*[^-–—]+\s*[-–—]\s*Obsidian.*$/i, '').replace(/\s*[-–—]\s*Obsidian.*$/i, '').trim();
    if (!note || note.toLowerCase() === 'new tab') return 'New tab';
    return note.length > 26 ? note.slice(0, 25).trimEnd() + '…' : note;
  }

  if (appSite === 'Google Docs' || appSite === 'Google Sheets' || appSite === 'Google Slides' || appSite === 'GitHub') {
    const clean = t.length > 28 ? t.slice(0, 27).trimEnd() + '…' : t;
    return clean || appSite;
  }

  if (appSite === 'Outlook' || appSite === 'Gmail') {
    if (/inbox|mail/i.test(t)) return 'Inbox';
    if (/calendar/i.test(t)) return 'Calendar';
    return 'Messages';
  }

  // Fallback for other apps: group by concise document/tab name (or gentle activity label)
  if (t && t.toLowerCase() !== appSite.toLowerCase()) {
    const short = t.length > 28 ? t.slice(0, 27).trimEnd() + '…' : t;
    return short;
  }
  return categories[rawCategory] || 'Activity';
}

// Device formatting helpers
function deviceLabel(src) {
  if (!src || src === 'mac') return 'Mac';
  if (src === 'iphone') return 'iPhone';
  if (src === 'ipad') return 'iPad';
  if (src.startsWith('iphone-')) return `iPhone ${src.slice(7)}`;
  if (src.startsWith('ipad-')) return `iPad ${src.slice(5)}`;
  return src;
}
function deviceIcon(src) {
  if (!src || src === 'mac') return '💻';
  if (src.startsWith('ipad')) return '📲';
  return '📱';
}

function identifyAppSite(entry) {
  const source = entry.source || 'mac';
  const nativeApp = (entry.app_name || 'Manual entry').trim();
  const appLower = nativeApp.toLowerCase();
  const rawLabel = cleanTitle(entry.label || '').replace(/^[📱📲]\s*/, '').trim();

  // iPhone / iPad Screen Time entries stay cleanly attributed to their own device!
  if (source !== 'mac') {
    const appName = nativeApp || rawLabel || 'App';
    return {
      source,
      appSite: appName,
      itemTitle: rawLabel || appName,
      subGroup: deviceLabel(source),
      transient: false
    };
  }

  const title = rawLabel;
  const isBrowser = BROWSERS.has(appLower);

  if (entry.manual) {
    const appSite = nativeApp && nativeApp !== 'Manual entry' ? nativeApp : (title || 'Manual entry');
    return { source, appSite, itemTitle: title || appSite, subGroup: subGroupFor(appSite, title, entry.category), transient: false };
  }

  // Merge native Antigravity app + Chrome Google Antigravity tabs cleanly
  if (appLower === 'antigravity') {
    const item = title || 'Antigravity desktop';
    return { source, appSite: 'Google Antigravity', itemTitle: item, subGroup: 'Desktop app', transient: false };
  }

  if (!isBrowser) {
    const item = title && title.toLowerCase() !== appLower && !title.startsWith(`Activity in ${nativeApp}`)
      ? title : nativeApp;
    return { source, appSite: nativeApp, itemTitle: item, subGroup: subGroupFor(nativeApp, item, entry.category), transient: false };
  }

  // --- Browser tab → First-class Website / Web App ---
  if (!title || title.toLowerCase() === appLower || title.toLowerCase().startsWith(`activity in ${appLower}`)) {
    return { source, appSite: 'Chrome browsing', itemTitle: 'Unlabeled tab', subGroup: 'Unlabeled tab', transient: false };
  }

  if (TRANSIENT_RE.test(title)) {
    return { source, appSite: 'Quick glances', itemTitle: title, subGroup: 'Quick switches', transient: true };
  }

  // Direct X / YouTube / Instagram / WhatsApp / Outlook / Facebook bare or prefixed titles
  if (/^x$/i.test(title) || /\bon x:/i.test(title) || /\s*\/\s*x$/i.test(title)) {
    const item = title.replace(/\s*\/\s*x$/i, '').trim() || 'X';
    return { source, appSite: 'X', itemTitle: item, subGroup: subGroupFor('X', item, entry.category), transient: false };
  }
  if (/^youtube$/i.test(title)) {
    return { source, appSite: 'YouTube', itemTitle: 'Home', subGroup: 'Home & feed', transient: false };
  }
  if (/^google antigravity\b/i.test(title)) {
    return { source, appSite: 'Google Antigravity', itemTitle: title, subGroup: 'Web workspace', transient: false };
  }
  if (/^(voice record|voice transcription|cantonese transcript|sensevoice)/i.test(title)) {
    return { source, appSite: 'Voice Record', itemTitle: title, subGroup: subGroupFor('Voice Record', title, entry.category), transient: false };
  }
  if (/\boutlook\b/i.test(title)) {
    return { source, appSite: 'Outlook', itemTitle: title, subGroup: subGroupFor('Outlook', title, entry.category), transient: false };
  }
  if (/^whatsapp\b/i.test(title)) {
    return { source, appSite: 'WhatsApp', itemTitle: title, subGroup: 'Chats', transient: false };
  }
  if (/^instagram\b/i.test(title)) {
    return { source, appSite: 'Instagram', itemTitle: title, subGroup: 'Feed', transient: false };
  }
  if (/^facebook\b/i.test(title)) {
    return { source, appSite: 'Facebook', itemTitle: title, subGroup: 'Feed', transient: false };
  }
  if (/^daylook\b|your day, hour by hour/i.test(title)) {
    return { source, appSite: 'Daylook', itemTitle: 'Journal', subGroup: 'Journal', transient: false };
  }
  if (/^google one\b|\bgoogle one\b/i.test(title)) {
    return { source, appSite: 'Google One', itemTitle: title, subGroup: 'Account & plans', transient: false };
  }
  if (/^(google )?gemini\b/i.test(title)) {
    return { source, appSite: 'Gemini', itemTitle: title, subGroup: 'Chats', transient: false };
  }
  if (/^[a-z0-9_.-]+\/[a-z0-9_.-]+:/i.test(title)) {
    return { source, appSite: 'GitHub', itemTitle: title, subGroup: title.split(':')[0], transient: false };
  }

  // Known platform suffixes ("... - YouTube", "... - Google Search", "... - Google Docs", etc.)
  for (const [regex, siteName] of KNOWN_SITES) {
    if (regex.test(title)) {
      const item = title.replace(regex, '').trim() || siteName;
      return { source, appSite: siteName, itemTitle: item, subGroup: subGroupFor(siteName, item, entry.category), transient: false };
    }
  }

  // Course codes (EE2000, EE3001, SYE6601, CS2100...)
  const course = title.match(/\b((?:EE|CS|SYE|MATH|PHYS)\d{4})\b/i);
  if (course) {
    const code = course[1].toUpperCase();
    return { source, appSite: code, itemTitle: title, subGroup: 'Coursework', transient: false };
  }

  // Generic "Page Title - Site Name" or "Page Title | Site Name"
  const split = title.match(/^(.{3,}?)\s+(?:[-–—|·])\s+([^–—|·-]{2,26})$/);
  if (split) {
    const left = split[1].trim();
    const right = split[2].trim();
    if (!/^\d+$/.test(right) && right.split(' ').length <= 3) {
      return { source, appSite: right, itemTitle: left, subGroup: subGroupFor(right, left, entry.category), transient: false };
    }
  }

  // Standalone web page / PDF
  const shortSite = title.length > 30 ? title.slice(0, 29).trimEnd() + '…' : title;
  return { source, appSite: shortSite, itemTitle: title, subGroup: 'Page', transient: false };
}

function buildAppModel(entries, { query = '', appFilter = null, bundleBrief = true, segregateDevices = false } = {}) {
  const appMap = new Map();
  let total = 0;

  for (const entry of entries) {
    const info = identifyAppSite(entry);
    const bucketKey = segregateDevices && info.source !== 'mac' ? `${info.source}::${info.appSite}` : info.appSite;
    if (appFilter && bucketKey !== appFilter) continue;
    if (query) {
      const hay = `${info.appSite} ${deviceLabel(info.source)} ${info.itemTitle} ${info.subGroup} ${entry.label ?? ''} ${entry.app_name ?? ''} ${entry.detail ?? ''}`.toLowerCase();
      if (!hay.includes(query)) continue;
    }

    const sec = entry.duration_seconds || 0;
    total += sec;

    let bucket = appMap.get(bucketKey);
    if (!bucket) {
      bucket = {
        key: bucketKey,
        name: info.appSite,
        source: info.source,
        seconds: 0,
        transient: info.transient,
        subGroups: new Map(),
        items: new Map(),
        entries: []
      };
      appMap.set(bucketKey, bucket);
    }
    bucket.seconds += sec;
    bucket.entries.push({ ...entry, _info: info });

    // Layer 2: sub-groups (e.g. inside X: Home feed, Posts & threads, Profiles, X Search)
    let sg = bucket.subGroups.get(info.subGroup);
    if (!sg) {
      sg = { name: info.subGroup, seconds: 0, count: 0 };
      bucket.subGroups.set(info.subGroup, sg);
    }
    sg.seconds += sec;
    sg.count += 1;

    // Layer 3: clean merged item list (de-duplicates repeated visits to same tab/post)
    const itemKey = entry.manual ? `manual:${entry.id}` : `${info.source}::${info.subGroup}::${info.itemTitle.toLowerCase()}`;
    let it = bucket.items.get(itemKey);
    if (!it) {
      it = {
        label: info.itemTitle,
        subGroup: info.subGroup,
        source: info.source,
        seconds: 0,
        firstStart: entry.start,
        lastEnd: entry.end,
        latestId: entry.id,
        visits: 0
      };
      bucket.items.set(itemKey, it);
    }
    it.seconds += sec;
    it.visits += 1;
    it.latestId = entry.id;
    if (entry.start < it.firstStart) it.firstStart = entry.start;
    if (entry.end > it.lastEnd) it.lastEnd = entry.end;
  }

  const primary = [];
  const brief = [];
  for (const bucket of appMap.values()) {
    bucket.subGroupList = [...bucket.subGroups.values()].sort((a, b) => b.seconds - a.seconds || a.name.localeCompare(b.name));
    bucket.itemList = [...bucket.items.values()].sort((a, b) => b.seconds - a.seconds || a.firstStart.localeCompare(b.firstStart));
    const hasManual = bucket.entries.some(e => e.manual);
    if (bundleBrief && !query && !appFilter && !hasManual && (bucket.transient || (bucket.seconds < 20 && appMap.size > 4))) {
      brief.push(bucket);
    } else {
      primary.push(bucket);
    }
  }

  primary.sort((a, b) => b.seconds - a.seconds || a.name.localeCompare(b.name));

  if (brief.length >= 2) {
    let briefSec = 0;
    const subGroups = [];
    const itemList = [];
    const briefEntries = [];
    for (const b of brief) {
      briefSec += b.seconds;
      briefEntries.push(...b.entries);
      subGroups.push({ name: b.name, seconds: b.seconds, count: b.entries.length });
      for (const it of b.itemList) {
        itemList.push({
          ...it,
          label: it.label.toLowerCase() === b.name.toLowerCase() || b.name === 'Quick glances' ? it.label : `${b.name} · ${it.label}`,
          subGroup: b.name
        });
      }
    }
    subGroups.sort((a, b) => b.seconds - a.seconds);
    itemList.sort((a, b) => b.seconds - a.seconds);
    primary.push({
      key: '__quick_glances__',
      name: 'Quick glances',
      source: 'mac',
      seconds: briefSec,
      minor: true,
      subGroupList: subGroups,
      itemList,
      entries: briefEntries
    });
  } else if (brief.length === 1) {
    primary.push({ ...brief[0], minor: true });
  }

  return { apps: primary, total };
}

// =========================================================================
// STATE & DATA LOADING
// =========================================================================
let selectedDate = isoDate();
let day = null;
let capture = {};
let editId = null;
let originalTimes = null;
let requestId = 0;
let refreshing = false;
let historyDates = null;
let historySelectedDate = null;

let selectedDevice = 'all';      // 'all' | 'mac' | 'iphone' | 'ipad' | ...
let activeAppFilter = null;      // top-level App/Site key selected (e.g. 'X' or 'iphone::X')
let activeDeepSubGroup = null;   // sub-group selected inside the top App Deep-Dive card
let showAllOverviewApps = false;
let selectedBubble = null;       // { hour: number, key: string, subGroup: string | null }

async function api(path, method = 'GET', data) {
  const response = await fetch(path, {
    method,
    headers: data === undefined ? {} : {'Content-Type': 'application/json'},
    body: data === undefined ? undefined : JSON.stringify(data)
  });
  if (!response.ok) {
    let body;
    try { body = await response.json(); } catch { body = {}; }
    const detail = typeof body.detail === 'string' ? body.detail : 'The request could not be completed.';
    throw new Error(detail);
  }
  return response.json();
}

function notice(message) {
  $('notice').textContent = message;
  $('notice').hidden = !message;
}

function titleFor(date) {
  return date === isoDate() ? 'Today' : new Date(date + 'T12:00:00').toLocaleDateString(undefined, {month: 'long', day: 'numeric'});
}

async function loadDay(date = selectedDate) {
  const id = ++requestId;
  if (date !== selectedDate) {
    activeAppFilter = null;
    activeDeepSubGroup = null;
    selectedBubble = null;
    showAllOverviewApps = false;
  }
  selectedDate = date;
  $('date-picker').value = date;
  $('day-title').textContent = titleFor(date);
  $('breadcrumb-date').textContent = titleFor(date);
  $('date-caption').textContent = new Date(date + 'T12:00:00')
    .toLocaleDateString(undefined, {weekday: 'long', year: 'numeric', month: 'long', day: 'numeric'})
    .toUpperCase();
  $('export-button').href = `/journal/${date}/export`;
  $('today-button').classList.toggle('active', date === isoDate());
  try {
    const result = await api(`/journal/${date}/hours?device=${encodeURIComponent(selectedDevice)}`);
    if (id !== requestId) return;
    // If the user was filtering to a device that has no data on this date, fall back cleanly to 'all'
    if (selectedDevice !== 'all' && !(result.available_devices || []).includes(selectedDevice)) {
      selectedDevice = 'all';
      return loadDay(date);
    }
    day = result;
    renderDay();
    await loadHistory(id);
  } catch (error) {
    if (id === requestId) notice(`Could not open the journal: ${error.message}`);
  }
}

async function loadHistory(id) {
  const {dates} = await api('/journal/dates');
  if (id !== requestId) return;

  const previousDays = dates.filter(date => date !== isoDate());
  const dateList = previousDays.join(',');
  const history = $('history');
  if (historyDates !== dateList) {
    const openMonths = new Set([...history.querySelectorAll('details[open]')].map(el => el.dataset.month));
    const scrollTop = history.scrollTop;
    const months = new Map();
    for (const date of previousDays) {
      const month = date.slice(0, 7);
      if (!months.has(month)) months.set(month, []);
      months.get(month).push(date);
    }
    history.innerHTML = [...months].map(([month, days]) => `
      <details class="history-month" data-month="${escapeHTML(month)}" ${openMonths.has(month) ? 'open' : ''}>
        <summary>${escapeHTML(monthFormat.format(new Date(`${month}-01T12:00:00`)))}</summary>
        ${days.map(date => `<button class="history-day" data-date="${escapeHTML(date)}">${escapeHTML(dayFormat.format(new Date(`${date}T12:00:00`)))}</button>`).join('')}
      </details>`).join('') || '<p class="quiet history-empty">Your saved days appear here.</p>';
    history.scrollTop = scrollTop;
    historyDates = dateList;
    markHistoryDay(history);
  } else if (historySelectedDate !== selectedDate) {
    markHistoryDay(history);
  }
  $('today-button').setAttribute('aria-current', String(selectedDate === isoDate() ? 'date' : false));
}

function markHistoryDay(history) {
  for (const button of history.querySelectorAll('.history-day')) {
    const active = button.dataset.date === selectedDate;
    button.classList.toggle('active', active);
    if (active) {
      button.setAttribute('aria-current', 'date');
      if (historySelectedDate !== selectedDate) button.closest('details').open = true;
    } else {
      button.removeAttribute('aria-current');
    }
  }
  historySelectedDate = selectedDate;
}

// =========================================================================
// RENDERING
// =========================================================================
function renderActivityRows(items, activeSub, appSwatch) {
  const shown = activeSub ? items.filter(it => it.subGroup === activeSub) : items;
  if (!shown.length) return '<p class="quiet">No matching items.</p>';
  return `<div class="activity-list">${shown.map(it => {
    const sgSw = swatchFor(it.subGroup);
    const range = `${shortClock(it.firstStart)}–${shortClock(it.lastEnd)}`;
    return `<button class="activity-row" data-id="${it.latestId}" style="--b-dot:${appSwatch.dot}" title="Click to edit or delete">
      <span class="row-time">${range}</span>
      <span class="row-label">${escapeHTML(it.label)}</span>
      <span class="row-tag" style="--tag-bg:${sgSw.bg};--tag-ink:${sgSw.ink}">${escapeHTML(it.subGroup)}</span>
      <span class="row-dur">${duration(it.seconds)}</span>
    </button>`;
  }).join('')}</div>`;
}

function renderDeviceBar() {
  const bar = $('device-bar');
  const devices = day?.available_devices || [];
  if (devices.length <= 1) {
    bar.hidden = true;
    return;
  }
  bar.hidden = false;
  const totals = day.device_totals || {};
  const pills = [
    `<button class="device-pill ${selectedDevice === 'all' ? 'active' : ''}" data-device="all">
      <span>All devices</span>
      <span class="device-pill-time">${duration(day.combined_seconds ?? day.tracked_seconds)}</span>
    </button>`,
    ...devices.map(dev => `<button class="device-pill ${selectedDevice === dev ? 'active' : ''}" data-device="${escapeHTML(dev)}">
      <span>${deviceIcon(dev)} ${escapeHTML(deviceLabel(dev))}</span>
      <span class="device-pill-time">${duration(totals[dev] || 0)}</span>
    </button>`)
  ];
  bar.innerHTML = pills.join('');
}

function fmtShortTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(5, 16).replace('T', ' ');
  return d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}

function fmtShortDateTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(5, 16).replace('T', ' ');
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function renderSyncBanner() {
  const el = $('sync-banner');
  if (!el || !day) return;
  const info = day.sync_info || {};
  const devices = info.devices || [];
  const gaps = info.gaps || [];
  const notes = [];

  // Warn when viewing a day whose synced iPhone/iPad Biome stream stopped before end-of-day
  const showSources = selectedDevice === 'all'
    ? devices.filter(d => d.source !== 'mac')
    : devices.filter(d => d.source === selectedDevice);
  for (const dev of showSources) {
    if (!dev.latest_event) continue;
    const latestDay = dev.latest_event.slice(0, 10);
    const isTruncated = (latestDay === day.date && dev.latest_event.slice(11, 16) < '23:45')
      || (latestDay < day.date);
    if (isTruncated) {
      const syncNote = dev.last_apple_sync ? ` (Apple last synced ${fmtShortDateTime(dev.last_apple_sync)})` : '';
      notes.push(
        `<div class="sync-banner-row"><span>${deviceIcon(dev.source)} <strong>${escapeHTML(deviceLabel(dev.source))}</strong> data is only synced through <strong>${escapeHTML(fmtShortDateTime(dev.latest_event))}</strong>${escapeHTML(syncNote)}. Later hours will appear automatically once iOS syncs over iCloud.</span></div>`
      );
    }
  }

  // Warn about any unclosed iOS sessions / telemetry blackouts on this day, with 1-click recovery
  for (let i = 0; i < gaps.length; i++) {
    const g = gaps[i];
    if (selectedDevice !== 'all' && g.source !== selectedDevice) continue;
    const sameDay = (g.next_event || '').slice(0, 10) === day.date;
    const endLabel = sameDay ? fmtShortTime(g.next_event) : '12:00 AM';
    notes.push(
      `<div class="sync-banner-row"><span>⚠️ <strong>Incomplete ${escapeHTML(deviceLabel(g.source))} telemetry:</strong> ${escapeHTML(g.app_name || 'App')} opened at ${escapeHTML(fmtShortTime(g.start))} with no stop event (${escapeHTML(duration(g.gap_seconds))} gap until ${escapeHTML(endLabel)}) — not fabricated.</span><button class="pill-btn subtle sync-recover-btn" data-recover-gap="${i}">Count this session</button></div>`
    );
  }

  if (!notes.length) {
    el.hidden = true;
    el.innerHTML = '';
    return;
  }
  el.innerHTML = notes.map(n => n.startsWith('<div') ? n : `<div class="sync-banner-row">${n}</div>`).join('');
  el.hidden = false;
}

function renderOverviewApps(dayApps, total) {
  const section = $('breakdown');
  if (!total || !dayApps.length) {
    section.hidden = true;
    return;
  }
  section.hidden = false;

  const multiDevice = selectedDevice === 'all' && (day?.available_devices?.length || 0) > 1;
  const barTotal = dayApps.reduce((s, a) => s + a.seconds, 0) || total;
  const topForBar = dayApps.slice(0, 7);
  const restSec = dayApps.slice(7).reduce((s, a) => s + a.seconds, 0);
  $('app-bar').innerHTML = [
    ...topForBar.map(a => {
      const sw = swatchFor(a.name);
      const devNote = multiDevice ? ` (${deviceLabel(a.source)})` : '';
      return `<span style="width:${(a.seconds / barTotal) * 100}%;--seg-color:${sw.dot}" title="${escapeHTML(a.name)}${devNote}: ${duration(a.seconds)}"></span>`;
    }),
    restSec ? `<span style="width:${(restSec / barTotal) * 100}%;--seg-color:${swatchFor('Quick glances').dot}" title="Other apps: ${duration(restSec)}"></span>` : ''
  ].join('');

  const limit = showAllOverviewApps ? dayApps.length : 8;
  const visible = dayApps.slice(0, limit);
  const hiddenCount = dayApps.length - visible.length;

  $('app-chips').innerHTML = visible.map(a => {
    const sw = swatchFor(a.name);
    const active = activeAppFilter === a.key ? 'active' : '';
    const pct = Math.round((a.seconds / barTotal) * 100);
    const devBadge = multiDevice && a.source !== 'mac' ? `<span class="device-tag" title="${escapeHTML(deviceLabel(a.source))}">${deviceIcon(a.source)}</span>` : '';
    return `<button class="chip ${active}" data-overview-app="${escapeHTML(a.key)}"
      style="--chip-bg:${sw.bg};--chip-dot:${sw.dot};--chip-ink:${sw.ink}">
      <span class="chip-dot"></span>
      ${devBadge}
      <span class="chip-name">${escapeHTML(a.name)}</span>
      <span class="chip-time">${duration(a.seconds)}${pct >= 2 ? ` · ${pct}%` : ''}</span>
    </button>`;
  }).join('') + (hiddenCount > 0
    ? `<button class="chip more-chip" data-toggle-more="true">+ ${hiddenCount} more</button>`
    : (showAllOverviewApps && dayApps.length > 8
      ? `<button class="chip more-chip" data-toggle-more="true">Show fewer</button>` : ''));
}

function renderDeepDive(dayApps) {
  const el = $('app-deep-dive');
  if (!activeAppFilter) {
    el.hidden = true;
    return;
  }
  const app = dayApps.find(a => a.key === activeAppFilter);
  if (!app) {
    el.hidden = true;
    return;
  }
  el.hidden = false;
  const sw = swatchFor(app.name);
  el.style.setProperty('--dd-dot', sw.dot);
  el.style.setProperty('--dd-ring', sw.ring);

  const activeHours = new Set(app.entries.map(e => Number(e.start.slice(11, 13)))).size;
  const hasMultipleGroups = app.subGroupList.length > 1;
  const devTag = (day?.available_devices?.length || 0) > 1 ? ` · ${deviceIcon(app.source)} ${deviceLabel(app.source)}` : '';

  el.innerHTML = `
    <div class="dd-head">
      <span class="dd-title">
        <span class="dd-dot"></span>
        ${escapeHTML(app.name)}
        <span class="dd-meta">· ${duration(app.seconds)}${escapeHTML(devTag)} · ${activeHours} hour${activeHours === 1 ? '' : 's'} · ${app.itemList.length} item${app.itemList.length === 1 ? '' : 's'}</span>
      </span>
      <button class="pill-btn subtle" data-clear-deep="true">Close</button>
    </div>
    ${hasMultipleGroups ? `
      <p class="dd-section-label">Breakdown inside ${escapeHTML(app.name)}</p>
      <div class="dd-sub-bubbles">
        ${app.subGroupList.map(sg => {
          const sgSw = swatchFor(sg.name);
          const isSel = activeDeepSubGroup === sg.name ? 'active' : '';
          return `<button class="chip ${isSel}" data-deep-sub="${escapeHTML(sg.name)}"
            style="--chip-bg:${sgSw.bg};--chip-dot:${sgSw.dot};--chip-ink:${sgSw.ink}">
            <span class="chip-dot"></span>
            <span class="chip-name">${escapeHTML(sg.name)}</span>
            <span class="chip-time">${duration(sg.seconds)}</span>
          </button>`;
        }).join('')}
      </div>
    ` : ''}
    <p class="dd-section-label">What you did${activeDeepSubGroup ? ` · ${escapeHTML(activeDeepSubGroup)}` : ''}</p>
    ${renderActivityRows(app.itemList, activeDeepSubGroup, sw)}
  `;
}

function renderHourTray(hourNum, app, activeSub) {
  const sw = swatchFor(app.name);
  const showSubBar = app.subGroupList.length > 1;
  const devTag = (day?.available_devices?.length || 0) > 1 ? ` · ${deviceIcon(app.source)} ${deviceLabel(app.source)}` : '';
  return `<div class="subtopic-tray" style="--tray-bg:${sw.bg};--tray-line:${sw.ring};--b-dot:${sw.dot}">
    <div class="tray-head">
      <span class="tray-title">
        <span class="bubble-dot" style="background:${sw.dot}"></span>
        ${escapeHTML(app.name)}
        <span class="tray-meta">· ${duration(app.seconds)}${escapeHTML(devTag)} · ${app.itemList.length} item${app.itemList.length === 1 ? '' : 's'}</span>
      </span>
      <button class="tray-close" data-close-tray="true">Done</button>
    </div>
    ${showSubBar ? `<div class="sub-group-bar">
      ${app.subGroupList.map(sg => {
        const sgSw = swatchFor(sg.name);
        const isSel = activeSub === sg.name ? 'active' : '';
        return `<button class="chip ${isSel}" data-tray-sub="${escapeHTML(sg.name)}"
          style="--chip-bg:var(--surface-solid);--chip-dot:${sgSw.dot};--chip-ink:var(--ink)">
          <span class="chip-dot"></span>
          <span class="chip-name">${escapeHTML(sg.name)}</span>
          <span class="chip-time">${duration(sg.seconds)}</span>
        </button>`;
      }).join('')}
    </div>` : ''}
    ${renderActivityRows(app.itemList, activeSub, sw)}
  </div>`;
}

function renderHourCard(hour, { apps, total }, filtered) {
  const topApp = apps[0]?.name || 'Quick glances';
  const hp = swatchFor(topApp);
  const hourShownSec = filtered ? total : hour.tracked_seconds;
  const pct = Math.min(100, Math.round((hourShownSec / 3600) * 100));
  const openApp = selectedBubble && selectedBubble.hour === hour.hour
    ? apps.find(a => a.key === selectedBubble.key)
    : null;
  const activeSub = openApp ? selectedBubble.subGroup : null;
  const ahead = selectedDate === isoDate() && hour.hour >= new Date().getHours();
  const gap = filtered ? 0 : hour.untracked_seconds;
  const multiDevice = selectedDevice === 'all' && (day?.available_devices?.length || 0) > 1;
  const appSum = apps.reduce((s, a) => s + a.seconds, 0) || 1;

  return `<article class="hour-card" id="hour-${hour.hour}" style="--hour-color:${hp.dot}">
    <div class="hour-row">
      <div class="hour-rail">
        <span class="hour-time">${timeRange(hour.start, hour.end)}</span>
        <span class="hour-total">${hourShownSec ? `${duration(hourShownSec)} ${filtered ? 'matching' : 'recorded'}` : 'No activity'}</span>
        ${hourShownSec ? `<span class="hour-meter"><i style="width:${pct}%"></i></span>` : ''}
      </div>
      <div class="bubble-flow">
        ${apps.length ? apps.map(a => {
          const sw = swatchFor(a.name);
          const share = Math.max(12, Math.round((a.seconds / appSum) * 100));
          const isOpen = openApp && openApp.key === a.key ? 'active' : '';
          const minor = a.minor ? 'minor' : '';
          const countHint = a.itemList.length > 1 ? `<span class="bubble-count">(${a.itemList.length})</span>` : '';
          const devBadge = multiDevice && a.source !== 'mac' ? `<span class="device-tag" title="${escapeHTML(deviceLabel(a.source))}">${deviceIcon(a.source)}</span>` : '';
          return `<button class="topic-bubble ${isOpen} ${minor}" data-hour="${hour.hour}" data-topic="${escapeHTML(a.key)}"
            style="--b-bg:${sw.bg};--b-fill:${sw.fill};--b-dot:${sw.dot};--b-ink:${sw.ink};--b-ring:${sw.ring};--b-share:${share}%">
            <span class="bubble-dot"></span>
            ${devBadge}
            <span class="bubble-name">${escapeHTML(a.name)}</span>
            ${countHint}
            <span class="bubble-time">${duration(a.seconds)}</span>
          </button>`;
        }).join('') : '<span class="hour-empty-note">No recorded activity in this hour</span>'}
      </div>
    </div>
    ${openApp ? renderHourTray(hour.hour, openApp, activeSub) : ''}
    ${gap && apps.length && openApp ? `<p class="hour-foot">${duration(gap)} without recorded activity${ahead ? ' · includes time still ahead' : ''}${hour.overlap_seconds && multiDevice ? ` · ${duration(hour.overlap_seconds)} multi-device overlap` : ''}</p>` : ''}
  </article>`;
}

function renderDay() {
  if (!day || day.date !== selectedDate) return;
  renderDeviceBar();
  renderSyncBanner();

  const activeHours = day.hours.filter(h => h.tracked_seconds > 0).length;
  const multiDevice = selectedDevice === 'all' && (day.available_devices?.length || 0) > 1;
  $('total-time').textContent = duration(day.tracked_seconds);
  if (multiDevice) {
    const parts = day.available_devices.map(d => `${deviceIcon(d)} ${duration(day.device_totals?.[d] || 0)}`);
    const ov = day.overlap_seconds ? ` · ${duration(day.overlap_seconds)} overlap` : '';
    $('active-hours-note').textContent = `${parts.join(' · ')}${ov}`;
  } else {
    $('active-hours-note').textContent = activeHours
      ? `Across ${activeHours} active hour${activeHours === 1 ? '' : 's'} · counted once`
      : 'Observed activity, counted once';
  }

  // Full-day App & Website model (segregated by device in All mode so iPhone & Mac stay distinct!)
  const allEntries = day.hours.flatMap(h => h.entries);
  const fullDay = buildAppModel(allEntries, { bundleBrief: false, segregateDevices: multiDevice });
  const dayApps = fullDay.apps.filter(a => a.name !== 'Quick glances');

  const top = dayApps[0];
  if (top) {
    const devPrefix = multiDevice && top.source !== 'mac' ? `${deviceIcon(top.source)} ` : '';
    $('main-activity').textContent = `${devPrefix}${top.name}`;
    $('main-time').textContent = `${duration(top.seconds)} · ${Math.round((top.seconds / Math.max(1, day.tracked_seconds)) * 100)}% of your day`;
  } else {
    $('main-activity').textContent = '—';
    $('main-time').textContent = 'Waiting for your first activity';
  }

  $('app-count').textContent = dayApps.length;
  $('update-time').textContent = day.updated_at
    ? `Saved ${new Date(day.updated_at).toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'})}`
    : 'Updates automatically every 30s';

  renderOverviewApps(dayApps, day.tracked_seconds);
  renderDeepDive(fullDay.apps);

  const currentHour = selectedDate === isoDate() ? new Date().getHours() : -1;
  $('day-strip').innerHTML = day.hours.map(h => {
    const hModel = buildAppModel(h.entries, { bundleBrief: false, segregateDevices: multiDevice });
    const topName = hModel.apps[0]?.name || 'Quick glances';
    const fill = h.tracked_seconds ? Math.max(10, Math.min(100, h.tracked_seconds / 36)) : 0;
    const isNow = h.hour === currentHour ? 'current-hour' : '';
    const hint = h.tracked_seconds ? ` · top: ${topName}` : '';
    return `<button class="${isNow}" title="${String(h.hour).padStart(2, '0')}:00 · ${duration(h.tracked_seconds)}${escapeHTML(hint)}" aria-label="Go to hour ${h.hour}" data-hour="${h.hour}" style="--fill:${fill}%;--hour-color:${swatchFor(topName).dot}"></button>`;
  }).join('');

  const query = $('search').value.trim().toLowerCase();
  const filtered = Boolean(query || activeAppFilter);
  $('clear-filter').hidden = !filtered;

  const populated = day.hours.filter(h => h.entries.length);
  if (!populated.length && !$('show-empty').checked) {
    $('timeline').innerHTML = `<div class="empty"><h3>${selectedDate === isoDate() ? 'Your day starts here.' : 'No activity recorded on this day.'}</h3><p>${selectedDate === isoDate() ? 'Start recording and continue your work. Your apps and websites will appear here as soft horizontal bubbles, hour by hour.' : 'Unrecorded time stays empty. You can add an activity you remember.'}</p><button id="empty-action" class="pill-btn primary">${selectedDate === isoDate() ? (capture.running ? 'Update timeline' : 'Start recording') : '+ Add activity'}</button></div>`;
    return;
  }

  const first = populated[0]?.hour ?? 0;
  const last = populated.at(-1)?.hour ?? 23;
  const hours = day.hours.filter(h => $('show-empty').checked || (h.hour >= first && h.hour <= last));
  const cards = [];
  for (const hour of [...hours].reverse()) {
    const bundled = buildAppModel(hour.entries, { query, appFilter: activeAppFilter, bundleBrief: true, segregateDevices: multiDevice });
    if (filtered && !bundled.apps.length) continue;
    cards.push(renderHourCard(hour, bundled, filtered));
  }
  $('timeline').innerHTML = cards.join('') || '<div class="empty"><h3>No matching apps or tabs</h3><p>Try clearing your filter or searching for another app or site.</p></div>';
}

// =========================================================================
// LIVE STATUS & CONTROLS
// =========================================================================
async function refreshStatus() {
  try {
    const [status, health] = await Promise.all([api('/capture/status'), api('/health')]);
    capture = status;
    const state = status.health?.state;
    const paused = status.paused || status.auto_paused || status.screen_off || status.system_sleep
      || state === 'excluded' || state === 'no_window';
    let label = 'Not recording';
    if (status.stopping) label = 'Stopping…';
    else if (state === 'permission_required') label = 'Permission needed';
    else if (status.paused) label = 'Paused';
    else if (state === 'excluded' && status.running) label = 'Excluded app';
    else if (state === 'no_window' && status.running) label = 'Waiting for window';
    else if (status.screen_off || status.system_sleep) label = 'Screen off';
    else if (status.auto_paused) label = 'Idle · paused';
    else if (status.running) label = status.health?.running ? 'Recording' : 'Starting…';

    const dotClass = !status.running ? 'stopped' : paused ? 'paused' : 'recording';
    $('capture-status').innerHTML = `<i class="status-dot ${dotClass}"></i>${label}`;

    const curApp = status.running && !paused ? status.health?.current_app : '';
    const curTitle = status.running && !paused ? status.health?.current_title : '';
    const liveEl = $('live-app');
    if (curApp) {
      const { appSite, itemTitle } = identifyAppSite({ app_name: curApp, label: curTitle });
      liveEl.textContent = itemTitle && itemTitle !== appSite ? `${appSite} · ${itemTitle}` : appSite;
      liveEl.title = liveEl.textContent;
      liveEl.hidden = false;
    } else {
      liveEl.hidden = true;
    }

    $('record-button').textContent = status.running ? 'Stop' : 'Start recording';
    $('pause-button').hidden = !status.running || status.stopping || state === 'permission_required';
    $('pause-button').textContent = status.paused ? 'Resume' : 'Pause';
    $('timeline-note').textContent = health.processing.running
      ? 'Updating your journal…'
      : health.pending_events
        ? `${health.pending_events} sample${health.pending_events === 1 ? '' : 's'} waiting · updates automatically`
        : 'Apps and websites bundled within each clock hour';

    if (state === 'permission_required') notice('Enable Daylook in System Settings → Privacy & Security → Screen & System Audio Recording. Reopen Daylook if macOS asks.');
    else if (status.error) notice(status.error);
    else if (status.blind) notice('Screen capture appears blocked. Check Screen Recording permission in System Settings.');
    else if (status.running && !paused && status.health?.waiting_for_image) notice('Recording the focused app and window title. No recent screen image is available for text recognition.');
    else if (status.running && status.health?.missed_poll_seconds) notice(`Foreground sampling was interrupted for ${duration(status.health.missed_poll_seconds)} this session. That time is excluded.`);
    else if (health.processing.error) notice(`Journal update failed: ${health.processing.error}. Your pending recordings are retained.`);
    else if (!health.ocr.available || health.ocr.error) notice('Text recognition is unavailable. Tasks currently use app names and window titles. ' + (health.ocr.error || ''));
    else if ($('notice').dataset.captureNotice === 'true') notice('');

    $('notice').dataset.captureNotice = String(Boolean(
      state === 'permission_required' || status.error || status.blind ||
      (status.running && (status.health?.waiting_for_image || status.health?.missed_poll_seconds)) ||
      health.processing.error || !health.ocr.available || health.ocr.error
    ));
    return health;
  } catch (error) {
    notice('Daylook is not responding. Open the Mac app again to reconnect.');
  }
}

async function startRecording() {
  $('confirm-start').disabled = true;
  try {
    await api('/capture/start', 'POST', {});
    $('start-dialog').close();
    notice('');
    await refreshStatus();
  } catch (error) {
    notice(error.message);
    $('start-dialog').close();
  } finally {
    $('confirm-start').disabled = false;
  }
}

async function recordAction() {
  if (capture.running) {
    try {
      await api('/capture/stop', 'POST');
      await refreshStatus();
      await updateJournal();
    } catch (error) { notice(error.message); }
  } else {
    $('start-dialog').showModal();
  }
}

async function updateJournal() {
  if (refreshing) return;
  refreshing = true;
  $('refresh-button').disabled = true;
  $('refresh-button').textContent = 'Updating…';
  try {
    await api('/process', 'POST');
    await loadDay();
    await refreshStatus();
  } catch (error) {
    notice(`Update failed: ${error.message}`);
  } finally {
    refreshing = false;
    $('refresh-button').disabled = false;
    $('refresh-button').textContent = 'Update';
  }
}

async function openSettings() {
  try {
    const s = await api('/settings');
    $('auto-start').checked = s.auto_start_capture;
    $('login-start').checked = s.launch_at_login;
    $('idle-pause').value = String(s.idle_pause_minutes ?? 0);
    $('local-model').checked = s.local_model_enabled;
    $('excluded-apps').value = s.excluded_apps.join('\n');
    $('retention').value = s.screenshot_retention_days;
    $('settings-dialog').showModal();
    await Promise.all([refreshModel(), refreshScreenTime()]);
  } catch (error) { notice(error.message); }
}

async function refreshScreenTime() {
  try {
    const st = await api('/screentime/status');
    const el = $('screentime-status');
    if (st.available === false) {
      el.textContent = 'Full Disk Access needed: open System Settings → Privacy & Security → Full Disk Access and enable Daylook.app.';
    } else if (st.available === true && st.devices?.length) {
      const names = st.devices.map(d => {
        const through = d.latest_event ? ` through ${d.latest_event.slice(5, 16).replace('T', ' ')}` : '';
        const synced = d.last_apple_sync ? ` · Apple sync ${d.last_apple_sync.slice(5, 16).replace('T', ' ')}` : '';
        return `${deviceIcon(d.source)} ${deviceLabel(d.source)}${through}${synced}`;
      }).join(' | ');
      el.textContent = `Connected: ${names} (${st.days?.length || 0} days). Apple iCloud pushes recent hours periodically.`;
    } else if (st.available === true) {
      el.textContent = 'Full Disk Access is active, but no iPhone/iPad usage rows have synced from iCloud yet. Give Share Across Devices a few minutes and click Sync now.';
    } else {
      el.textContent = 'Click "Sync iPhone & iPad now" to check synced Screen Time data.';
    }
  } catch (error) { $('screentime-status').textContent = error.message; }
}

async function refreshModel() {
  try {
    const model = await api('/model/status');
    $('model-status').textContent = !model.available
      ? 'Ollama is not running. Install or open it to use the small model. Basic classification remains available.'
      : model.installed
        ? `Model installed. ${model.state === 'classifying' ? 'Classifying…' : 'Ready when enabled.'}${model.last_seconds ? ` Last inference: ${model.last_seconds}s.` : ''}${model.error ? ` Last error: ${model.error}` : ''}`
        : 'Ollama is ready. Download the model once to enable task suggestions.';
    $('download-model').disabled = !model.available || model.installed || model.state !== 'idle';
  } catch (error) { $('model-status').textContent = error.message; }
}

async function openEditor(id = null) {
  editId = id;
  try {
    let b = null;
    if (id !== null) {
      const stored = await api(`/journal/${selectedDate}`);
      b = stored.blocks.find(b => b.id === id);
      if (!b) throw new Error('This entry changed. Reload the day and try again.');
    }
    const form = $('edit-form');
    form.reset();
    form.elements.category.innerHTML = Object.entries(categories)
      .map(([value, label]) => `<option value="${value}">${label}</option>`).join('');
    for (const key of ['label', 'category', 'app_name', 'detail']) {
      form.elements[key].value = b?.[key] || (key === 'category' ? 'other' : '');
    }
    form.elements.start.value = b ? b.start.slice(11, 19) : '09:00';
    form.elements.end.value = b ? b.end.slice(11, 19) : '09:30';
    originalTimes = {start: form.elements.start.value, end: form.elements.end.value};
    $('edit-heading').textContent = b ? 'Edit activity' : 'Add activity';
    $('delete-entry').hidden = !b;
    $('edit-error').textContent = '';
    $('edit-dialog').showModal();
    form.elements.label.focus();
  } catch (error) { notice(error.message); }
}

// =========================================================================
// EVENTS
// =========================================================================
$('edit-form').addEventListener('submit', async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  if (editId !== null) {
    if (data.start === originalTimes.start) delete data.start;
    if (data.end === originalTimes.end) delete data.end;
  }
  if (['00:00', '00:00:00'].includes(data.end)) data.end = '24:00';
  const submit = e.target.querySelector('[type=submit]');
  submit.disabled = true;
  try {
    await api(`/journal/${selectedDate}/blocks${editId === null ? '' : '/' + editId}`, editId === null ? 'POST' : 'PATCH', data);
    $('edit-dialog').close();
    await loadDay();
  } catch (error) {
    $('edit-error').textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

$('delete-entry').addEventListener('click', async () => {
  if (!confirm('Delete this activity from your journal?')) return;
  try {
    await api(`/journal/${selectedDate}/blocks/${editId}`, 'DELETE');
    $('edit-dialog').close();
    await loadDay();
  } catch (error) { $('edit-error').textContent = error.message; }
});

$('save-settings').addEventListener('click', async () => {
  $('save-settings').disabled = true;
  try {
    const result = await api('/settings', 'POST', {
      auto_start_capture: $('auto-start').checked,
      launch_at_login: $('login-start').checked,
      idle_pause_minutes: Number($('idle-pause').value),
      local_model_enabled: $('local-model').checked,
      excluded_apps: $('excluded-apps').value.split('\n').map(v => v.trim()).filter(Boolean),
      screenshot_retention_days: Number($('retention').value)
    });
    $('settings-dialog').close();
    notice(result.launch_at_login && result.login_item_applied === false
      ? 'Settings saved. Automatic login requires the packaged Mac app in Applications.'
      : 'Settings saved.');
  } catch (error) {
    $('model-status').textContent = error.message;
  } finally {
    $('save-settings').disabled = false;
  }
});

$('download-model').addEventListener('click', async () => {
  $('download-model').disabled = true;
  $('model-status').textContent = 'Downloading the local model. This can take several minutes. Recording can continue.';
  try {
    await api('/model/download', 'POST');
    await refreshModel();
  } catch (error) {
    $('model-status').textContent = `Download failed: ${error.message}`;
    $('download-model').disabled = false;
  }
});

$('device-bar').addEventListener('click', e => {
  const pill = e.target.closest('[data-device]');
  if (!pill) return;
  selectedDevice = pill.dataset.device;
  activeAppFilter = null;
  activeDeepSubGroup = null;
  selectedBubble = null;
  loadDay();
});

$('sync-banner').addEventListener('click', async e => {
  const btn = e.target.closest('[data-recover-gap]');
  if (!btn || !day) return;
  const g = (day.sync_info?.gaps || [])[Number(btn.dataset.recoverGap)];
  if (!g) return;
  btn.disabled = true;
  btn.textContent = 'Saving…';
  try {
    const startClock = (g.start || '').slice(11, 19) || '00:00:00';
    const endClock = (g.next_event || '').slice(0, 10) === day.date
      ? (g.next_event || '').slice(11, 19)
      : '24:00';
    const icon = deviceIcon(g.source);
    const appName = g.app_name || 'App';
    await api(`/journal/${day.date}/blocks`, 'POST', {
      start: startClock,
      end: endClock,
      label: `${icon} ${appName}`,
      app_name: appName,
      category: 'other',
      source: g.source,
      detail: `Confirmed unclosed ${deviceLabel(g.source)} session (${g.bundle_id || appName}).`,
    });
    await loadDay();
    notice(`Added ${appName} (${duration(g.gap_seconds)}) to ${deviceLabel(g.source)}.`);
  } catch (error) {
    notice(error.message);
    btn.disabled = false;
    btn.textContent = 'Count this session';
  }
});

$('sync-screentime').addEventListener('click', async () => {
  const btn = $('sync-screentime');
  btn.disabled = true;
  btn.textContent = 'Syncing…';
  try {
    await api('/screentime/sync', 'POST');
    await refreshScreenTime();
    await loadDay();
  } catch (error) {
    $('screentime-status').textContent = `Sync failed: ${error.message}`;
  } finally {
    btn.disabled = false;
    btn.textContent = 'Sync iPhone & iPad now';
  }
});

$('breakdown').addEventListener('click', e => {
  if (e.target.closest('[data-toggle-more]')) {
    showAllOverviewApps = !showAllOverviewApps;
    renderDay();
    return;
  }
  const btn = e.target.closest('[data-overview-app]');
  if (!btn) return;
  const name = btn.dataset.overviewApp;
  activeAppFilter = activeAppFilter === name ? null : name;
  activeDeepSubGroup = null;
  selectedBubble = null;
  renderDay();
});

$('app-deep-dive').addEventListener('click', e => {
  if (e.target.closest('[data-clear-deep]')) {
    activeAppFilter = null;
    activeDeepSubGroup = null;
    renderDay();
    return;
  }
  const subBtn = e.target.closest('[data-deep-sub]');
  if (subBtn) {
    const name = subBtn.dataset.deepSub;
    activeDeepSubGroup = activeDeepSubGroup === name ? null : name;
    renderDay();
    return;
  }
  const row = e.target.closest('[data-id]');
  if (row) openEditor(Number(row.dataset.id));
});

$('clear-filter').addEventListener('click', () => {
  $('search').value = '';
  activeAppFilter = null;
  activeDeepSubGroup = null;
  selectedBubble = null;
  renderDay();
});

$('timeline').addEventListener('click', e => {
  if (e.target.closest('[data-close-tray]')) {
    selectedBubble = null;
    renderDay();
    return;
  }
  const traySub = e.target.closest('[data-tray-sub]');
  if (traySub && selectedBubble) {
    const name = traySub.dataset.traySub;
    selectedBubble.subGroup = selectedBubble.subGroup === name ? null : name;
    renderDay();
    return;
  }
  const row = e.target.closest('[data-id]');
  if (row) {
    openEditor(Number(row.dataset.id));
    return;
  }
  const topicBtn = e.target.closest('.topic-bubble');
  if (topicBtn) {
    const hour = Number(topicBtn.dataset.hour);
    const key = topicBtn.dataset.topic;
    if (selectedBubble && selectedBubble.hour === hour && selectedBubble.key === key) {
      selectedBubble = null;
    } else {
      selectedBubble = { hour, key, subGroup: null };
    }
    renderDay();
    return;
  }
  if (e.target.id === 'empty-action') {
    selectedDate !== isoDate() ? openEditor() : capture.running ? updateJournal() : recordAction();
  }
});

$('day-strip').addEventListener('click', e => {
  const button = e.target.closest('[data-hour]');
  if (!button || day?.date !== selectedDate) return;
  const id = `hour-${button.dataset.hour}`;
  if (!$(id)) {
    $('search').value = '';
    activeAppFilter = null;
    activeDeepSubGroup = null;
    $('show-empty').checked = true;
    renderDay();
  }
  $(id)?.scrollIntoView({behavior: 'smooth', block: 'center'});
});

const mobileArchive = $('mobile-archive');
const archive = $('history');
const sidebar = archive.parentElement;
const narrowLayout = window.matchMedia('(max-width:780px)');
function placeArchive() {
  if (narrowLayout.matches) mobileArchive.append(archive);
  else sidebar.insertBefore(archive, sidebar.querySelector('.sidebar-bottom'));
}
narrowLayout.addEventListener('change', placeArchive);
placeArchive();

archive.addEventListener('click', e => {
  const button = e.target.closest('[data-date]');
  if (!button) return;
  if (narrowLayout.matches) {
    mobileArchive.open = false;
    mobileArchive.querySelector('summary').focus();
  }
  loadDay(button.dataset.date);
});

$('today-button').addEventListener('click', () => loadDay(isoDate()));
$('date-picker').addEventListener('change', e => { if (e.target.value) loadDay(e.target.value); });
for (const [id, delta] of [['previous-day', -1], ['next-day', 1]]) {
  $(id).addEventListener('click', () => {
    const d = new Date(selectedDate + 'T12:00:00');
    d.setDate(d.getDate() + delta);
    loadDay(isoDate(d));
  });
}

$('search').addEventListener('input', renderDay);
$('show-empty').addEventListener('change', renderDay);
$('record-button').addEventListener('click', recordAction);
$('confirm-start').addEventListener('click', startRecording);
$('pause-button').addEventListener('click', async () => {
  try {
    await api('/capture/' + (capture.paused ? 'resume' : 'pause'), 'POST');
    await refreshStatus();
  } catch (error) { notice(error.message); }
});
$('refresh-button').addEventListener('click', updateJournal);
$('settings-button').addEventListener('click', openSettings);
$('add-button').addEventListener('click', () => openEditor());
$('close-edit').addEventListener('click', () => $('edit-dialog').close());

const mobileSettings = document.createElement('button');
mobileSettings.className = 'pill-btn';
mobileSettings.textContent = 'Settings';
mobileSettings.addEventListener('click', openSettings);
document.querySelector('footer').append(mobileSettings);

document.addEventListener('keydown', e => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (document.querySelector('dialog[open]')) return;
  const tag = document.activeElement?.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
  if (e.key === '/') { e.preventDefault(); $('search').focus(); }
  else if (e.key === 'Escape') {
    if (selectedBubble) { selectedBubble = null; renderDay(); }
    else if (activeAppFilter) { activeAppFilter = null; activeDeepSubGroup = null; renderDay(); }
  }
  else if (e.key === 't' || e.key === 'T') { loadDay(isoDate()); }
  else if (e.key === 'r' || e.key === 'R') { updateJournal(); }
  else if (e.key === 'ArrowLeft') { $('previous-day').click(); }
  else if (e.key === 'ArrowRight') { $('next-day').click(); }
});

async function poll() {
  await refreshStatus();
  if (!document.querySelector('dialog[open]') && !document.hidden) await loadDay();
}
loadDay();
refreshStatus();
setInterval(poll, 10000);
if (new URLSearchParams(location.search).has('settings')) openSettings();
