function normalizePosition(pos) {
  const raw = String(pos || '').toUpperCase();
  if (raw === 'G' || raw === 'GK' || raw === 'GOALKEEPER') return 'G';
  if (raw === 'D' || raw === 'DEF' || raw === 'DEFENDER') return 'D';
  if (raw === 'M' || raw === 'MID' || raw === 'MIDFIELDER') return 'M';
  if (raw === 'F' || raw === 'FWD' || raw === 'FORWARD') return 'F';
  return 'OTHER';
}

const POSITION_GROUP_LABELS = {
  G: 'Kaleciler',
  D: 'Defanslar',
  M: 'Orta sahalar',
  F: 'Forvetler',
  OTHER: 'Oyuncular',
};

const fmtOne = (v) => Number(v).toFixed(1);
const fmtTwo = (v) => Number(v).toFixed(2);
const fmtPct = (v) => `%${Number(v).toFixed(1)}`;
const fmtInt = (v) => String(Math.round(Number(v)));

function per90(avgs, key) {
  const val = avgs?.[key];
  const mins = Number(avgs?.minutes || 0);
  if (val == null || mins <= 0) return null;
  return (Number(val) / mins) * 90;
}

const METRICS_BY_POS = {
  G: [
    { key: 'avg_rating', label: 'Ortalama reyting', get: (a) => a?.avg_rating, format: fmtOne, higherIsBetter: true },
    { key: 'save_pct', label: 'Kurtarış %', get: (a) => a?.save_pct, format: fmtPct, higherIsBetter: true },
    { key: 'saves_per_90', label: 'Kurtarış / 90 dk', get: (a) => a?.saves_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'clean_sheet_pct', label: 'Gol yememe %', get: (a) => a?.clean_sheet_pct, format: fmtPct, higherIsBetter: true },
    { key: 'goals_conceded_per_90', label: 'Yenen gol / 90 dk', get: (a) => a?.goals_conceded_per_90, format: fmtTwo, higherIsBetter: false },
    { key: 'pass_accuracy', label: 'Pas isabeti', get: (a) => a?.pass_accuracy, format: fmtPct, higherIsBetter: true },
  ],
  D: [
    { key: 'avg_rating', label: 'Ortalama reyting', get: (a) => a?.avg_rating, format: fmtOne, higherIsBetter: true },
    { key: 'tackles_p90', label: 'Top çalma / 90 dk', get: (a) => per90(a, 'tackles'), format: fmtTwo, higherIsBetter: true },
    { key: 'interceptions_p90', label: 'Pas arası / 90 dk', get: (a) => per90(a, 'interceptions'), format: fmtTwo, higherIsBetter: true },
    { key: 'pass_accuracy', label: 'Pas isabeti', get: (a) => a?.pass_accuracy, format: fmtPct, higherIsBetter: true },
    { key: 'ga_per_90', label: 'G+A / 90 dk', get: (a) => a?.ga_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'win_pct', label: 'Galibiyet %', get: (a) => a?.win_pct, format: fmtPct, higherIsBetter: true },
  ],
  M: [
    { key: 'avg_rating', label: 'Ortalama reyting', get: (a) => a?.avg_rating, format: fmtOne, higherIsBetter: true },
    { key: 'ga_per_90', label: 'G+A / 90 dk', get: (a) => a?.ga_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'key_passes_p90', label: 'Kilit pas / 90 dk', get: (a) => per90(a, 'key_passes'), format: fmtTwo, higherIsBetter: true },
    { key: 'pass_accuracy', label: 'Pas isabeti', get: (a) => a?.pass_accuracy, format: fmtPct, higherIsBetter: true },
    { key: 'tackles_p90', label: 'Top çalma / 90 dk', get: (a) => per90(a, 'tackles'), format: fmtTwo, higherIsBetter: true },
    { key: 'interceptions_p90', label: 'Pas arası / 90 dk', get: (a) => per90(a, 'interceptions'), format: fmtTwo, higherIsBetter: true },
  ],
  F: [
    { key: 'avg_rating', label: 'Ortalama reyting', get: (a) => a?.avg_rating, format: fmtOne, higherIsBetter: true },
    { key: 'goals_per_90', label: 'Gol / 90 dk', get: (a) => a?.goals_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'assists_per_90', label: 'Asist / 90 dk', get: (a) => a?.assists_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'xg_p90', label: 'xG / 90 dk', get: (a) => per90(a, 'expected_goals'), format: fmtTwo, higherIsBetter: true },
    { key: 'shots_ot_p90', label: 'İsabetli şut / 90 dk', get: (a) => per90(a, 'shots_ontarget'), format: fmtTwo, higherIsBetter: true },
    { key: 'key_passes_p90', label: 'Kilit pas / 90 dk', get: (a) => per90(a, 'key_passes'), format: fmtTwo, higherIsBetter: true },
  ],
  OTHER: [
    { key: 'avg_rating', label: 'Ortalama reyting', get: (a) => a?.avg_rating, format: fmtOne, higherIsBetter: true },
    { key: 'goals_per_90', label: 'Gol / 90 dk', get: (a) => a?.goals_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'assists_per_90', label: 'Asist / 90 dk', get: (a) => a?.assists_per_90, format: fmtTwo, higherIsBetter: true },
    { key: 'minutes', label: 'Toplam süre', get: (a) => a?.minutes, format: fmtInt, higherIsBetter: true },
  ],
};

function computePercentileRank(value, sortedValues, higherIsBetter) {
  const n = sortedValues.length;
  if (n <= 1) return 50;
  let below = 0;
  let equal = 0;
  for (let i = 0; i < n; i += 1) {
    const v = sortedValues[i];
    if (v < value) below += 1;
    else if (v === value) equal += 1;
  }
  const raw = ((below + 0.5 * Math.max(0, equal - 1)) / (n - 1)) * 100;
  const pct = higherIsBetter ? raw : 100 - raw;
  return Math.max(1, Math.min(99, Math.round(pct)));
}

/**
 * Compute position-relative percentile metrics for a player using compareData.
 * Returns { positionGroup, positionLabel, peerCount, minMinutes, items: [{ key, label, value, display, percentile }] } or null.
 */
export function computePlayerPercentiles(player, compareData, season) {
  if (!player || !compareData?.profiles || !compareData?.averages) return null;
  const averagesByPlayer = compareData.averages;

  const getSeasonStats = (pid) => {
    const map = averagesByPlayer[String(pid)];
    if (!map) return null;
    return map[season] || map.all || null;
  };

  const targetAvgs = getSeasonStats(player.id);
  if (!targetAvgs || Number(targetAvgs.minutes || 0) <= 0) return null;

  const posGroup = normalizePosition(player.position);
  const samePos = compareData.profiles
    .filter((p) => normalizePosition(p.position) === posGroup)
    .map((p) => ({ id: String(p.id), avgs: getSeasonStats(p.id) }))
    .filter((entry) => entry.avgs && Number(entry.avgs.minutes || 0) > 0);

  let minMinutes = 180;
  let peers = samePos.filter((e) => Number(e.avgs.minutes || 0) >= minMinutes);
  if (peers.length < 8) {
    minMinutes = 1;
    peers = samePos;
  }
  if (peers.length < 4) return null;

  // Ensure the target player is represented in the peer set if below threshold
  const targetIncluded = peers.some((e) => e.id === String(player.id));
  const pool = targetIncluded ? peers : [...peers, { id: String(player.id), avgs: targetAvgs }];

  const metricDefs = METRICS_BY_POS[posGroup] || METRICS_BY_POS.OTHER;
  const items = [];
  for (const def of metricDefs) {
    const val = def.get(targetAvgs);
    if (val == null || Number.isNaN(Number(val))) continue;
    const numericVal = Number(val);
    const peerVals = pool
      .map((e) => def.get(e.avgs))
      .filter((v) => v != null && !Number.isNaN(Number(v)))
      .map(Number)
      .sort((a, b) => a - b);
    if (peerVals.length < 4) continue;
    items.push({
      key: def.key,
      label: def.label,
      value: numericVal,
      display: def.format(numericVal),
      percentile: computePercentileRank(numericVal, peerVals, def.higherIsBetter),
    });
  }

  if (items.length === 0) return null;
  return {
    positionGroup: posGroup,
    positionLabel: POSITION_GROUP_LABELS[posGroup] || 'Oyuncular',
    peerCount: pool.length,
    minMinutes,
    items,
  };
}
