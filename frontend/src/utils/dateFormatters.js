export function formatSeasonLabel(season, separator = '-') {
  return season == null ? '' : String(season).replace('_', separator);
}

export function parseKickoff(label) {
  if (!label) return { date: '-', time: '' };
  const parts = String(label).split(',');
  if (parts.length < 2) return { date: parts[0].trim(), time: '' };
  return { date: parts[0].trim(), time: parts[1].trim().replace(/\s+(BST|GMT)/gi, '') };
}

const KICKOFF_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// 'Sat 17 Oct 2026, 15:00 BST' -> sortable number (local clock, good enough to order matches); 0 when unknown.
export function kickoffSortKey(label) {
  const match = /(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})(?:,\s*(\d{1,2}):(\d{2}))?/.exec(label || '');
  const month = match ? KICKOFF_MONTHS.indexOf(match[2]) : -1;
  if (month === -1) return 0;
  return new Date(Number(match[3]), month, Number(match[1]), Number(match[4] || 0), Number(match[5] || 0)).getTime();
}

const EN_MONTHS = { Jan: 0, Feb: 1, Mar: 2, Apr: 3, May: 4, Jun: 5, Jul: 6, Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11 };

/** Feed day labels such as "Thu 10 Dec 2026" become "10 Aralık 2026 Perşembe"; anything else is returned as is. */
export function formatDayLabel(label) {
  const match = /^(?:[A-Za-z]{3}\s+)?(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})$/.exec(String(label || '').trim());
  if (!match || EN_MONTHS[match[2]] === undefined) return label || '';
  const date = new Date(Number(match[3]), EN_MONTHS[match[2]], Number(match[1]));
  return date.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric', weekday: 'long' });
}

/** ISO dates ("2026-12-01") become short Turkish dates ("1 Ara 2026"). */
export function formatIsoDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value || ''));
  if (!match) return value || '';
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return date.toLocaleDateString('tr-TR', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** Feed kickoff labels ("Tue 10 Feb 2027, 20:00 GMT") become a short Turkish day ("10 Şub"); anything else is dropped. */
export function formatShortDay(label) {
  const match = /(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})/.exec(String(label || ''));
  if (!match || EN_MONTHS[match[2]] === undefined) return '';
  const date = new Date(Number(match[3]), EN_MONTHS[match[2]], Number(match[1]));
  return date.toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' });
}

/**
 * Feed kickoff labels ("Sat 5 Dec 2026, 12:30 GMT", UK clock) in Turkey time:
 * { day: "5 Aralık 2026 Cumartesi", time: "15:30" }. Labels without a clock keep only the day; unknown labels give nulls.
 */
export function formatKickoffTurkey(label) {
  const match = /(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})(?:,\s*(\d{1,2}):(\d{2})\s*(GMT|BST)?)?/i.exec(String(label || ''));
  if (!match || EN_MONTHS[match[2]] === undefined) return { day: null, time: null };
  const [, d, mon, y, hh, mm, zone] = match;
  if (hh == null) return { day: formatDayLabel(`${d} ${mon} ${y}`), time: null };
  const offsetHours = String(zone || '').toUpperCase() === 'BST' ? 1 : 0;
  const instant = new Date(Date.UTC(Number(y), EN_MONTHS[mon], Number(d), Number(hh) - offsetHours, Number(mm)));
  const tz = { timeZone: 'Europe/Istanbul' };
  return {
    day: instant.toLocaleDateString('tr-TR', { ...tz, day: 'numeric', month: 'long', year: 'numeric', weekday: 'long' }),
    time: instant.toLocaleTimeString('tr-TR', { ...tz, hour: '2-digit', minute: '2-digit' }),
  };
}
