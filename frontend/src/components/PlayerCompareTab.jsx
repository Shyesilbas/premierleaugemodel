import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeftRight, ArrowUpRight, Search, UserRound, X } from 'lucide-react';
import { useCompetition } from '../context/competitionState';
import { getTeam } from '../data/teams';
import { getPlayersCompareData } from '../services/playerService';
import { formatSeasonLabel } from '../utils/dateFormatters';
import { handleTeamBadgeError } from '../utils/imageFallbacks';
import { computePlayerPercentiles } from '../utils/playerPercentiles';
import { updateUrlRoute } from '../utils/router';
import PlayerAvatar from './PlayerAvatar';
import { Button } from './common/Button';
import { Card } from './common/Card';
import EmptyState from './common/EmptyState';
import InlineError from './common/InlineError';
import { PageHeader } from './common/PageHeader';
import { Select } from './common/Select';
import Skeleton from './common/Skeleton';
import { Tabs } from './common/Tabs';

const POSITION_LABELS = {
  G: 'Kaleci',
  GK: 'Kaleci',
  D: 'Defans',
  DEF: 'Defans',
  M: 'Orta Saha',
  MID: 'Orta Saha',
  F: 'Forvet',
  FWD: 'Forvet',
};

// Position group (G, D, M, F) a metric's `positions` list is matched against.
const positionGroup = (player) => {
  const pos = String(player?.position || '').toUpperCase();
  if (['G', 'GK', 'GOALKEEPER'].includes(pos)) return 'G';
  if (pos.startsWith('D')) return 'D';
  if (pos.startsWith('F') || pos === 'ST' || pos === 'CF') return 'F';
  return pos ? 'M' : null;
};

const isGoalkeeper = (player) => ['G', 'GK', 'GOALKEEPER'].includes(String(player?.position || '').toUpperCase());

function foldText(s) {
  return String(s || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ı/g, 'i')
    .replace(/İ/g, 'i')
    .toLowerCase()
    .trim();
}

const fmtInt = (v) => String(Math.round(v));
const fmtOne = (v) => Number(v).toFixed(1);
const fmtTwo = (v) => Number(v).toFixed(2);
const fmtPct = (v) => `%${Number(v).toFixed(1)}`;
const fmtMins = (v) => `${Math.round(v)} dk`;
const fmtMoney = (v) => (v >= 1000 ? `€${(v / 1000).toFixed(2)}B` : `€${Number(v).toFixed(1)}M`);

const ALL_METRICS = [
  { key: 'avg_rating', label: 'Ortalama puan', category: 'impact', gk: true, higherIsBetter: true, leadCounted: true, format: fmtOne },
  { key: 'saves', label: 'Kurtarış', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'saves_per_90', label: 'Kurtarış / 90 dk', mobileLabel: 'Kurt. / 90', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'save_pct', label: 'Kurtarış yüzdesi', mobileLabel: 'Kurtarış %', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'clean_sheets', label: 'Gol yemeden (CS)', mobileLabel: 'Clean sheet', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'clean_sheet_pct', label: 'Gol yememe %', mobileLabel: 'CS %', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'goals_conceded', label: 'Yenen gol', category: 'goalkeeper', gk: true, higherIsBetter: false, leadCounted: true, format: fmtInt },
  { key: 'goals_conceded_per_90', label: 'Yenen gol / 90 dk', mobileLabel: 'Yenen / 90', category: 'goalkeeper', gk: true, higherIsBetter: false, leadCounted: true, format: fmtTwo },
  { key: 'pass_accuracy', label: 'Pas isabeti', mobileLabel: 'Pas %', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'long_ball_accuracy', label: 'Uzun pas isabeti', mobileLabel: 'Uzun pas %', category: 'goalkeeper', gk: true, higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'goals', label: 'Gol', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'assists', label: 'Asist', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'goals_plus_assists', label: 'Gol + asist', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'goals_per_90', label: 'Gol / 90 dk', mobileLabel: 'Gol / 90', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'assists_per_90', label: 'Asist / 90 dk', mobileLabel: 'Asist / 90', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'ga_per_90', label: 'G+A / 90 dk', mobileLabel: 'G+A / 90', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'expected_goals', label: 'Beklenen gol (xG)', mobileLabel: 'xG', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'expected_assists', label: 'Beklenen asist (xA)', mobileLabel: 'xA', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'shots', label: 'Toplam şut', category: 'attack', higherIsBetter: true, leadCounted: false, format: fmtInt },
  { key: 'shots_ontarget', label: 'İsabetli şut', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'key_passes', label: 'Kilit pas', category: 'attack', higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'tackles', label: 'Top çalma', category: 'defense', higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'interceptions', label: 'Pas arası', category: 'defense', higherIsBetter: true, leadCounted: true, format: fmtInt },
  // Opta player stats (PL matches from 5 Dec 2026): per-90 rates and success rates, shown only for the
  // positions they describe (`positions`, either player's group) and only when the player has Opta minutes.
  { key: 'opta_chances_created_per_90', label: 'Pozisyon yaratma / 90 dk', mobileLabel: 'Poz. yaratma / 90', category: 'attack', positions: ['D', 'M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_big_chances_created', label: 'Büyük şans yaratma', mobileLabel: 'Büyük şans', category: 'attack', positions: ['M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'opta_dribbles_per_90', label: 'Başarılı çalım / 90 dk', mobileLabel: 'Çalım / 90', category: 'attack', positions: ['M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_dribble_success_pct', label: 'Çalım başarısı', mobileLabel: 'Çalım %', category: 'attack', positions: ['M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_box_touches_per_90', label: 'Ceza sahasında top / 90 dk', mobileLabel: 'Ceza sah. / 90', category: 'attack', positions: ['M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_big_chances_missed', label: 'Kaçan büyük şans', mobileLabel: 'Kaçan şans', category: 'attack', positions: ['F'], higherIsBetter: false, leadCounted: true, format: fmtInt },
  { key: 'opta_pass_accuracy', label: 'Pas isabeti', mobileLabel: 'Pas %', category: 'passing', positions: ['D', 'M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_passes_per_90', label: 'Pas / 90 dk', mobileLabel: 'Pas / 90', category: 'passing', positions: ['D', 'M'], higherIsBetter: true, leadCounted: true, format: fmtOne },
  { key: 'opta_final_third_passes_per_90', label: 'Son üçte bir pas / 90 dk', mobileLabel: 'Son 1/3 / 90', category: 'passing', positions: ['D', 'M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_progressive_carries_per_90', label: 'Topla ilerletme / 90 dk', mobileLabel: 'İlerletme / 90', category: 'passing', positions: ['D', 'M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_long_ball_accuracy', label: 'Uzun top isabeti', mobileLabel: 'Uzun top %', category: 'passing', positions: ['D', 'M'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_cross_accuracy', label: 'Orta isabeti', mobileLabel: 'Orta %', category: 'passing', positions: ['D', 'M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_touches_per_90', label: 'Topla buluşma / 90 dk', mobileLabel: 'Temas / 90', category: 'passing', positions: ['D', 'M', 'F'], informational: true, higherIsBetter: true, leadCounted: false, format: fmtOne },
  { key: 'opta_possession_lost_per_90', label: 'Top kaybı / 90 dk', mobileLabel: 'Top kaybı / 90', category: 'passing', positions: ['D', 'M', 'F'], higherIsBetter: false, leadCounted: true, format: fmtTwo },
  { key: 'opta_tackles_won_per_90', label: 'Kazanılan top kapma / 90 dk', mobileLabel: 'Top kapma / 90', category: 'defense', positions: ['D', 'M'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_tackle_success_pct', label: 'Top kapma başarısı', mobileLabel: 'Top kapma %', category: 'defense', positions: ['D', 'M'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_interceptions_per_90', label: 'Pas arası / 90 dk', mobileLabel: 'Pas arası / 90', category: 'defense', positions: ['D', 'M'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_recoveries_per_90', label: 'Top kazanma / 90 dk', mobileLabel: 'Top kazanma / 90', category: 'defense', positions: ['D', 'M'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_clearances_per_90', label: 'Uzaklaştırma / 90 dk', mobileLabel: 'Uzaklaştırma / 90', category: 'defense', positions: ['D'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_blocks_per_90', label: 'Şut bloğu / 90 dk', mobileLabel: 'Blok / 90', category: 'defense', positions: ['D'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_dribbled_past_per_90', label: 'Geçilme / 90 dk', mobileLabel: 'Geçilme / 90', category: 'defense', positions: ['D', 'M'], higherIsBetter: false, leadCounted: true, format: fmtTwo },
  { key: 'opta_duel_win_pct', label: 'İkili mücadele başarısı', mobileLabel: 'İkili %', category: 'defense', positions: ['D', 'M', 'F'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_aerial_win_pct', label: 'Hava topu başarısı', mobileLabel: 'Hava topu %', category: 'defense', positions: ['D', 'F'], higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'opta_errors', label: 'Şut veya gole yol açan hata', mobileLabel: 'Hata', category: 'defense', gk: true, positions: ['G', 'D', 'M'], higherIsBetter: false, leadCounted: true, format: fmtInt },
  { key: 'opta_saves_in_box_per_90', label: 'Ceza içi kurtarış / 90 dk', mobileLabel: 'Ceza içi / 90', category: 'goalkeeper', gk: true, positions: ['G'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_big_chance_saves', label: 'Büyük şans kurtarışı', mobileLabel: 'B. şans kurt.', category: 'goalkeeper', gk: true, positions: ['G'], higherIsBetter: true, leadCounted: true, format: fmtInt },
  { key: 'opta_high_claims_per_90', label: 'Yüksek top / 90 dk', mobileLabel: 'Yüksek top / 90', category: 'goalkeeper', gk: true, positions: ['G'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'opta_sweeper_actions_per_90', label: 'Kaleden çıkış / 90 dk', mobileLabel: 'Çıkış / 90', category: 'goalkeeper', gk: true, positions: ['G'], higherIsBetter: true, leadCounted: true, format: fmtTwo },
  { key: 'win_pct', label: 'Galibiyet %', category: 'impact', gk: true, higherIsBetter: true, leadCounted: true, format: fmtPct },
  { key: 'yellow_cards', label: 'Sarı kart', category: 'defense', gk: true, higherIsBetter: false, leadCounted: true, format: fmtInt },
  { key: 'red_cards', label: 'Kırmızı kart', category: 'defense', higherIsBetter: false, leadCounted: true, format: fmtInt },
  { key: 'appearances', label: 'Oynadığı maç', category: 'impact', gk: true, informational: true, higherIsBetter: true, leadCounted: false, format: fmtInt },
  { key: 'starts', label: 'İlk 11', category: 'impact', gk: true, informational: true, higherIsBetter: true, leadCounted: false, format: fmtInt },
  { key: 'minutes', label: 'Toplam süre', category: 'impact', gk: true, informational: true, higherIsBetter: true, leadCounted: false, format: fmtMins },
  { key: 'minutes_per_match', label: 'Dk / maç', category: 'impact', informational: true, higherIsBetter: true, leadCounted: false, format: fmtOne },
  { key: 'market_value_eur', label: 'Piyasa değeri', category: 'impact', gk: true, informational: true, higherIsBetter: true, leadCounted: false, format: fmtMoney },
];

const OUTFIELD_CATEGORIES = [
  { id: 'all', label: 'Tümü' },
  { id: 'attack', label: 'Hücum' },
  { id: 'passing', label: 'Pas ve top' },
  { id: 'impact', label: 'Puan ve katılım' },
  { id: 'defense', label: 'Savunma ve disiplin' },
];

const GK_CATEGORIES = [
  { id: 'all', label: 'Kaleci özeti' },
  { id: 'goalkeeper', label: 'Kalecilik ve pas' },
  { id: 'impact', label: 'Puan ve katılım' },
];

// Section order of the comparison table; `pass_accuracy` sits with the goalkeeping metrics for a keeper and with
// passing for an outfield player.
const SECTION_ORDER = [
  { id: 'impact', label: 'Puan ve katılım' },
  { id: 'attack', label: 'Hücum' },
  { id: 'passing', label: 'Pas ve top' },
  { id: 'defense', label: 'Savunma ve disiplin' },
  { id: 'goalkeeper', label: 'Kalecilik ve pas' },
];

const metricCategory = (metric, gkMode) => (!gkMode && metric.key === 'pass_accuracy' ? 'passing' : metric.category);

// Two columns of equal height for the comparison table. A section that crosses the middle continues at the top of
// the right column under its title marked "devam", so each column can name the players in its own header.
function splitSections(sections) {
  const total = sections.reduce((n, s) => n + s.metrics.length + 1, 0);
  const half = Math.ceil(total / 2);
  const left = [];
  const right = [];
  let used = 0;
  for (const section of sections) {
    const room = half - used;
    if (room >= section.metrics.length + 1 || (left.length === 0 && room > 1)) {
      let take = Math.min(section.metrics.length, room - 1);
      if (section.metrics.length - take < 3) take = section.metrics.length; // no one- or two-row tail
      left.push({ ...section, metrics: section.metrics.slice(0, take) });
      used += take + 1;
      if (take < section.metrics.length) {
        right.push({ ...section, label: `${section.label} (devam)`, metrics: section.metrics.slice(take) });
      }
    } else if (room > 3 && section.metrics.length - (room - 1) >= 3) {
      // Split a long section rather than leave the left column short.
      const take = room - 1;
      left.push({ ...section, metrics: section.metrics.slice(0, take) });
      used = half;
      if (take < section.metrics.length) {
        right.push({ ...section, label: `${section.label} (devam)`, metrics: section.metrics.slice(take) });
      }
    } else {
      used = half;
      right.push(section);
    }
  }
  return [left, right];
}

function pickLeader(metric, a, b) {
  if (metric.informational || a == null || b == null || a === b) return null;
  const firstWins = metric.higherIsBetter ? a > b : a < b;
  return firstWins ? 1 : 2;
}

function PlayerCompareCard({
  slot,
  player,
  avgs,
  season,
  averagesMap,
  profiles,
  excludeId,
  onPick,
  onOpenProfile,
  leads,
  isLeadingOverall,
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const wrapRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onOutside = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const onEsc = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    document.addEventListener('keydown', onEsc);
    return () => {
      document.removeEventListener('mousedown', onOutside);
      document.removeEventListener('keydown', onEsc);
    };
  }, [open]);

  const candidates = useMemo(() => {
    const q = foldText(query);
    const terms = q.split(/\s+/).filter(Boolean);
    const matches = [];
    for (const p of profiles) {
      if (String(p.id) === String(excludeId)) continue;
      if (terms.length > 0) {
        const haystack = foldText(`${p.name} ${p.teamName || ''}`);
        if (!terms.every((t) => haystack.includes(t))) continue;
      }
      matches.push(p);
    }

    matches.sort((a, b) => {
      const aActive = averagesMap[String(a.id)]?.[season] ? 0 : 1;
      const bActive = averagesMap[String(b.id)]?.[season] ? 0 : 1;
      if (aActive !== bActive) return aActive - bActive;
      if (q) {
        const aStarts = foldText(a.name).startsWith(q) ? 0 : 1;
        const bStarts = foldText(b.name).startsWith(q) ? 0 : 1;
        if (aStarts !== bStarts) return aStarts - bStarts;
      }
      const aGa = averagesMap[String(a.id)]?.[season]?.goals_plus_assists ?? 0;
      const bGa = averagesMap[String(b.id)]?.[season]?.goals_plus_assists ?? 0;
      if (aGa !== bGa) return bGa - aGa;
      return String(a.name || '').localeCompare(String(b.name || ''));
    });
    return matches.slice(0, 60);
  }, [profiles, excludeId, query, season, averagesMap]);

  const openPicker = () => {
    setOpen(true);
    setQuery('');
    window.setTimeout(() => inputRef.current?.focus(), 20);
  };

  const teamId = avgs?.teams?.length ? avgs.teams[avgs.teams.length - 1] : player?.teamId;
  const teamName = avgs?.team_names?.length ? avgs.team_names[avgs.team_names.length - 1] : player?.teamName;
  const team = teamId ? getTeam(teamId, teamName || 'Kulüp') : null;
  const posLabel = POSITION_LABELS[player?.position] || player?.position || '';
  const gk = isGoalkeeper(player);

  const summaryText = !avgs
    ? 'Seçili sezonda maç yok'
    : gk
      ? [
          `${avgs.appearances} maç`,
          avgs.clean_sheets != null ? `${avgs.clean_sheets} CS` : null,
          avgs.saves != null ? `${avgs.saves} kurtarış` : null,
        ].filter(Boolean).join(' · ')
      : `${avgs.appearances} maç · ${avgs.goals} gol · ${avgs.assists} asist`;

  return (
    <Card ref={wrapRef} padding="sm" className="relative">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-3">
          {player ? (
            <PlayerAvatar player={player} size="md" shape="circle" className="h-11 w-11 shrink-0" />
          ) : (
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-border bg-background-tertiary">
              <UserRound className="h-5 w-5 text-text-muted" strokeWidth={1.5} aria-hidden="true" />
            </div>
          )}

          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-text-primary">{player?.name || slot}</p>
            <div className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-text-secondary">
              {team && (
                <span className="inline-flex items-center gap-1">
                  <img src={team.badge} alt="" className="h-3.5 w-3.5 shrink-0 object-contain" onError={handleTeamBadgeError} />
                  <span className="truncate">{team.short || team.name}</span>
                </span>
              )}
              {posLabel && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>{posLabel}</span>
                </>
              )}
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs tabular-nums">
              <span className="text-text-tertiary">{summaryText}</span>
              {player && avgs && (
                <>
                  <span aria-hidden="true" className="text-text-tertiary">·</span>
                  <span className={isLeadingOverall ? 'font-medium text-accent-teal-800' : 'text-text-tertiary'}>
                    {leads} metrikte önde
                  </span>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="flex shrink-0 items-center justify-end gap-1.5">
          {player && onOpenProfile && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => onOpenProfile(player.id)}
              title={`${player.name} profilini aç`}
              aria-label={`${player.name} profilini aç`}
              leftIcon={<ArrowUpRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />}
            />
          )}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => (open ? setOpen(false) : openPicker())}
            aria-expanded={open}
            leftIcon={<Search className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />}
          >
            Oyuncu değiştir
          </Button>
        </div>
      </div>

      {open && (
        <div className="absolute left-0 right-0 top-full z-header mt-1.5 overflow-hidden rounded border border-border bg-background-primary shadow-md">
          <div className="flex items-center gap-2 border-b border-border px-3 py-2">
            <Search className="h-4 w-4 shrink-0 text-text-muted" strokeWidth={1.5} aria-hidden="true" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Oyuncu veya kulüp ara..."
              className="flex-1 bg-transparent text-xs text-text-primary placeholder:text-text-muted outline-none sm:text-sm"
            />
            {query && (
              <button
                type="button"
                onClick={() => {
                  setQuery('');
                  inputRef.current?.focus();
                }}
                className="cursor-pointer p-0.5 text-text-muted hover:text-text-primary"
                aria-label="Aramayı temizle"
              >
                <X className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              </button>
            )}
          </div>
          <ul className="max-h-64 space-y-0.5 overflow-y-auto p-1.5">
            {candidates.length === 0 ? (
              <li className="py-6 text-center text-xs text-text-secondary">Eşleşen oyuncu yok.</li>
            ) : (
              candidates.map((candidate) => {
                const cAvg = averagesMap[String(candidate.id)]?.[season];
                const cTeamId = cAvg?.teams?.length ? cAvg.teams[cAvg.teams.length - 1] : candidate.teamId;
                const cTeam = cTeamId ? getTeam(cTeamId, candidate.teamName || '') : null;
                const cPos = POSITION_LABELS[candidate.position] || candidate.position;
                const cIsGk = isGoalkeeper(candidate);
                const subParts = [
                  cPos,
                  cAvg ? (cIsGk ? `${cAvg.clean_sheets ?? 0} CS` : `${cAvg.goals}G ${cAvg.assists}A`) : null,
                  cAvg?.avg_rating != null ? `${cAvg.avg_rating.toFixed(1)} puan` : null,
                ].filter(Boolean);

                return (
                  <li key={candidate.id}>
                    <button
                      type="button"
                      onClick={() => {
                        onPick(candidate.id);
                        setOpen(false);
                      }}
                      className="flex w-full cursor-pointer items-center justify-between gap-2.5 rounded-sm px-2.5 py-1.5 text-left text-sm transition-colors hover:bg-background-tertiary"
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        <PlayerAvatar player={candidate} size="sm" shape="circle" className="h-7 w-7" />
                        <div className="min-w-0">
                          <p className="truncate font-medium text-text-primary">{candidate.name}</p>
                          {subParts.length > 0 && (
                            <p className="truncate text-xs tabular-nums text-text-secondary">
                              {subParts.join(' · ')}
                            </p>
                          )}
                        </div>
                      </div>
                      {cTeam && (
                        <span className="inline-flex shrink-0 items-center gap-1.5 text-xs text-text-secondary">
                          <img src={cTeam.badge} alt="" className="h-4 w-4 object-contain" onError={handleTeamBadgeError} />
                          <span className="hidden sm:inline">{cTeam.short || cTeam.name}</span>
                        </span>
                      )}
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </div>
      )}
    </Card>
  );
}

function CompareRow({ metric, s1, s2, lead }) {
  const v1 = s1?.[metric.key] ?? null;
  const v2 = s2?.[metric.key] ?? null;
  const showBars =
    !metric.informational &&
    v1 != null &&
    v2 != null &&
    v1 >= 0 &&
    v2 >= 0 &&
    Math.max(v1, v2) > 0;
  const max = showBars ? Math.max(v1, v2) : 1;

  const valClass = (side, val) => {
    if (val == null) return 'text-text-muted';
    if (lead === side) return 'font-semibold text-accent-teal-800';
    if (metric.informational) return 'font-medium text-text-primary';
    return 'font-medium text-text-secondary';
  };

  return (
    <div className="grid grid-cols-compare-row sm:grid-cols-compare-row-wide items-center gap-2 px-3 py-2 transition-colors hover:bg-background-secondary">
      <div className="flex min-w-0 items-center justify-end gap-2">
        {showBars && v1 != null && (
          <div className="hidden h-1.5 w-16 overflow-hidden rounded-full bg-background-tertiary sm:flex sm:justify-end">
            <div
              className={`h-full rounded-full ${lead === 1 ? 'bg-accent-teal' : 'bg-border'}`}
              style={{ width: `${v1 > 0 ? Math.max(6, Math.min(100, Math.round((v1 / max) * 100))) : 0}%` }}
            />
          </div>
        )}
        <span className={`text-right text-sm tabular-nums ${valClass(1, v1)}`}>
          {v1 == null ? '-' : metric.format(v1)}
        </span>
      </div>

      <div
        className="text-center"
        title={!metric.higherIsBetter && !metric.informational ? 'Düşük değer daha olumludur' : undefined}
      >
        <span className="inline-block text-xs font-medium text-text-tertiary">
          <span className={metric.mobileLabel ? 'hidden sm:inline' : undefined}>{metric.label}</span>
          {metric.mobileLabel && <span className="sm:hidden">{metric.mobileLabel}</span>}
        </span>
      </div>

      <div className="flex min-w-0 items-center justify-start gap-2">
        <span className={`text-left text-sm tabular-nums ${valClass(2, v2)}`}>
          {v2 == null ? '-' : metric.format(v2)}
        </span>
        {showBars && v2 != null && (
          <div className="hidden h-1.5 w-16 overflow-hidden rounded-full bg-background-tertiary sm:flex">
            <div
              className={`h-full rounded-full ${lead === 2 ? 'bg-accent-teal' : 'bg-border'}`}
              style={{ width: `${v2 > 0 ? Math.max(6, Math.min(100, Math.round((v2 / max) * 100))) : 0}%` }}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function CompareHeader({ name1, name2 }) {
  return (
    <div className="grid grid-cols-compare-row sm:grid-cols-compare-row-wide items-center gap-2 border-b border-border-light px-3 py-2 text-xs font-medium">
      <span className="truncate text-right text-text-primary">{name1}</span>
      <span aria-hidden="true" />
      <span className="truncate text-left text-text-primary">{name2}</span>
    </div>
  );
}

function CompareSection({ section, stats1, stats2 }) {
  return (
    <section aria-label={section.label}>
      <h3 className="px-3 pb-1 pt-3 text-xs font-medium text-text-tertiary">{section.label}</h3>
      <div className="divide-y divide-border-light">
        {section.metrics.map((metric) => (
          <CompareRow
            key={metric.key}
            metric={metric}
            s1={stats1}
            s2={stats2}
            lead={pickLeader(metric, stats1?.[metric.key], stats2?.[metric.key])}
          />
        ))}
      </div>
    </section>
  );
}

export default function PlayerCompareTab({
  selectedSeason,
  setSelectedSeason,
  initialP1Id = null,
  initialP2Id = null,
  onSelectPlayerProfile,
}) {
  const { activeCompetition, competitionKey } = useCompetition();
  const [payloadState, setPayloadState] = useState({ competition: '', data: null, error: null });
  const [reloadSeq, setReloadSeq] = useState(0);
  const [category, setCategory] = useState('all');
  const [pickedIds, setPickedIds] = useState({
    competition: competitionKey,
    p1: initialP1Id ? String(initialP1Id) : null,
    p2: initialP2Id ? String(initialP2Id) : null,
  });

  useEffect(() => {
    let active = true;
    getPlayersCompareData(competitionKey)
      .then((data) => {
        if (active) setPayloadState({ competition: competitionKey, data, error: null });
      })
      .catch((err) => {
        if (active) {
          setPayloadState({
            competition: competitionKey,
            data: null,
            error: err?.message || 'Oyuncu karşılaştırma verileri yüklenemedi.',
          });
        }
      });
    return () => {
      active = false;
    };
  }, [competitionKey, reloadSeq]);

  const loading = payloadState.competition !== competitionKey && !payloadState.error;
  const loadError = payloadState.competition === competitionKey ? payloadState.error : null;
  const data = payloadState.competition === competitionKey ? payloadState.data : null;

  const seasonsList = useMemo(
    () => (data?.seasons?.length ? data.seasons : [activeCompetition.default_season, 'all']),
    [data, activeCompetition.default_season],
  );

  const activeSeason = useMemo(() => {
    if (selectedSeason && seasonsList.includes(selectedSeason)) return selectedSeason;
    return seasonsList[0] || activeCompetition.default_season;
  }, [selectedSeason, seasonsList, activeCompetition.default_season]);

  const resolvedIds = useMemo(() => {
    const profiles = data?.profiles || [];
    if (profiles.length === 0) return { p1: null, p2: null };

    const validIds = new Set(profiles.map((p) => String(p.id)));
    const byComp = pickedIds.competition === competitionKey;
    const p1 = byComp && pickedIds.p1 && validIds.has(String(pickedIds.p1))
      ? String(pickedIds.p1)
      : (initialP1Id && validIds.has(String(initialP1Id)) ? String(initialP1Id) : String(profiles[0].id));

    let p2 = byComp && pickedIds.p2 && validIds.has(String(pickedIds.p2)) && String(pickedIds.p2) !== p1
      ? String(pickedIds.p2)
      : (initialP2Id && validIds.has(String(initialP2Id)) && String(initialP2Id) !== p1
        ? String(initialP2Id)
        : null);

    if (!p2) {
      const p1Obj = profiles.find((p) => String(p.id) === p1);
      const p1IsGk = isGoalkeeper(p1Obj);
      const p1Team = p1Obj?.teamId;
      const sameRole = p1IsGk
        ? profiles.find((p) => String(p.id) !== p1 && isGoalkeeper(p) && (!p1Team || p.teamId !== p1Team))
        : profiles.find((p) => String(p.id) !== p1 && !isGoalkeeper(p) && (!p1Team || p.teamId !== p1Team));
      const fallback = sameRole || profiles.find((p) => String(p.id) !== p1);
      p2 = fallback ? String(fallback.id) : p1;
    }

    return { p1, p2 };
  }, [data?.profiles, pickedIds, competitionKey, initialP1Id, initialP2Id]);

  useEffect(() => {
    if (resolvedIds.p1 || resolvedIds.p2) {
      updateUrlRoute(
        { tab: 'player-compare', compareP1: resolvedIds.p1, compareP2: resolvedIds.p2 },
        true,
      );
    }
  }, [resolvedIds.p1, resolvedIds.p2]);

  const profileById = useMemo(() => {
    const map = new Map();
    (data?.profiles || []).forEach((p) => map.set(String(p.id), p));
    return map;
  }, [data?.profiles]);

  const player1 = resolvedIds.p1 ? profileById.get(resolvedIds.p1) : undefined;
  const player2 = resolvedIds.p2 ? profileById.get(resolvedIds.p2) : undefined;
  const stats1 = resolvedIds.p1 ? (data?.averages?.[resolvedIds.p1]?.[activeSeason] || null) : null;
  const stats2 = resolvedIds.p2 ? (data?.averages?.[resolvedIds.p2]?.[activeSeason] || null) : null;

  const gkMode = Boolean(isGoalkeeper(player1) || isGoalkeeper(player2));
  const categories = gkMode ? GK_CATEGORIES : OUTFIELD_CATEGORIES;
  const activeCategory = categories.some((c) => c.id === category) ? category : 'all';

  const applicableMetrics = useMemo(() => {
    return ALL_METRICS.filter((metric) => {
      if (gkMode && !metric.gk) return false;
      if (!gkMode && metric.category === 'goalkeeper' && metric.key !== 'pass_accuracy') return false;
      if (metric.positions && !metric.positions.includes(positionGroup(player1)) && !metric.positions.includes(positionGroup(player2))) return false;
      const v1 = stats1?.[metric.key];
      const v2 = stats2?.[metric.key];
      if (v1 == null && v2 == null) return false;
      return true;
    });
  }, [gkMode, stats1, stats2, player1, player2]);

  const { leads1, leads2 } = useMemo(() => {
    let l1 = 0;
    let l2 = 0;
    for (const metric of applicableMetrics) {
      if (!metric.leadCounted) continue;
      const win = pickLeader(metric, stats1?.[metric.key], stats2?.[metric.key]);
      if (win === 1) l1 += 1;
      if (win === 2) l2 += 1;
    }
    return { leads1: l1, leads2: l2 };
  }, [applicableMetrics, stats1, stats2]);

  const visibleMetrics = useMemo(() => {
    if (activeCategory === 'all') return applicableMetrics;
    return applicableMetrics.filter((metric) => metricCategory(metric, gkMode) === activeCategory);
  }, [applicableMetrics, activeCategory, gkMode]);

  const [leftSections, rightSections] = useMemo(() => {
    const order = gkMode
      ? [...SECTION_ORDER.filter((s) => s.id === 'goalkeeper'), ...SECTION_ORDER.filter((s) => s.id !== 'goalkeeper')]
      : SECTION_ORDER;
    const sections = order.map((section) => ({
      ...section,
      metrics: visibleMetrics.filter((metric) => metricCategory(metric, gkMode) === section.id),
    })).filter((section) => section.metrics.length > 0);
    return sections.length > 1 ? splitSections(sections) : [sections, []];
  }, [visibleMetrics, gkMode]);

  // Opta rates rest on few matches early on: say how many per player whenever one is on screen.
  const optaNote = visibleMetrics.some((m) => m.key.startsWith('opta_'))
    ? [player1, player2]
      .map((p, i) => (p ? `${p.name}: ${[stats1, stats2][i]?.opta_matches || 0} maç` : null))
      .filter(Boolean)
      .join(', ')
    : null;


  const pct1 = useMemo(() => computePlayerPercentiles(player1, data, activeSeason), [player1, data, activeSeason]);
  const pct2 = useMemo(() => computePlayerPercentiles(player2, data, activeSeason), [player2, data, activeSeason]);

  const handleSwap = () => {
    if (!resolvedIds.p1 || !resolvedIds.p2) return;
    setPickedIds({ competition: competitionKey, p1: resolvedIds.p2, p2: resolvedIds.p1 });
  };

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Oyuncu karşılaştırma yükleniyor">
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
        <Skeleton className="h-80 w-full" />
      </div>
    );
  }

  if (loadError) {
    return <InlineError message={loadError} onRetry={() => setReloadSeq((s) => s + 1)} />;
  }

  if (!data?.profiles?.length) {
    return (
      <EmptyState
        icon={UserRound}
        title="Karşılaştırma verisi yok"
        description={`${activeCompetition.name} için henüz oyuncu karşılaştırma verisi bulunmuyor.`}
      />
    );
  }

  return (
    <div className="space-y-4 animate-fade-in">
      <PageHeader
        title="Oyuncu karşılaştırma"
        actions={(
          <>
            <div className="w-36">
              <Select
                aria-label="Sezon seçin"
                value={activeSeason}
                onChange={(e) => setSelectedSeason?.(e.target.value)}
                options={seasonsList.map((s) => ({
                  value: s,
                  label: s === 'all' ? 'Tüm sezonlar' : formatSeasonLabel(s),
                }))}
              />
            </div>
            <Button
              variant="secondary"
              size="md"
              leftIcon={<ArrowLeftRight className="h-4 w-4" strokeWidth={1.5} />}
              onClick={handleSwap}
              title="Oyuncuların yerini değiştir"
            >
              Yer değiştir
            </Button>
          </>
        )}
      />

      {/* Compact Dual Player Selector Row */}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        <PlayerCompareCard
          slot="1. Oyuncu"
          player={player1}
          avgs={stats1}
          season={activeSeason}
          averagesMap={data.averages}
          profiles={data.profiles}
          excludeId={resolvedIds.p2}
          onPick={(id) => setPickedIds({ competition: competitionKey, p1: String(id), p2: resolvedIds.p2 })}
          onOpenProfile={onSelectPlayerProfile}
          leads={leads1}
          isLeadingOverall={leads1 > leads2}
        />

        <PlayerCompareCard
          slot="2. Oyuncu"
          player={player2}
          avgs={stats2}
          season={activeSeason}
          averagesMap={data.averages}
          profiles={data.profiles}
          excludeId={resolvedIds.p1}
          onPick={(id) => setPickedIds({ competition: competitionKey, p1: resolvedIds.p1, p2: String(id) })}
          onOpenProfile={onSelectPlayerProfile}
          leads={leads2}
          isLeadingOverall={leads2 > leads1}
        />
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Tabs
          variant="segmented"
          items={categories}
          activeKey={activeCategory}
          onChange={setCategory}
          ariaLabel="İstatistik kategorileri"
          className="min-w-0"
        />
        {gkMode && (
          <span className="inline-flex items-center gap-1.5 text-sm text-text-tertiary">
            <span className="h-1.5 w-1.5 rounded-full bg-accent-teal" aria-hidden="true" />
            Kaleci karşılaştırması
          </span>
        )}
      </div>

      {/* 2-Column Compact Comparison Table (fits on one screen on desktop) */}
      <Card padding="none" className="overflow-hidden">
        {visibleMetrics.length === 0 ? (
          <div className="py-10 text-center text-sm text-text-secondary">
            Seçili kategoride veya sezonda her iki oyuncu için ortak istatistik bulunamadı.
          </div>
        ) : (
          <div className="grid grid-cols-1 divide-y divide-border-light xl:grid-cols-2 xl:divide-x xl:divide-y-0">
            {[leftSections, rightSections].filter((column) => column.length > 0).map((column, idx) => (
              <div key={idx} className="pb-2">
                <CompareHeader name1={player1?.name} name2={player2?.name} />
                {column.map((section) => (
                  <CompareSection key={`${section.id}-${section.label}`} section={section} stats1={stats1} stats2={stats2} />
                ))}
              </div>
            ))}
          </div>
        )}
        {optaNote && (
          <p className="border-t border-border-light px-4 py-2 text-xs text-text-tertiary">
            Detaylı maç verisi (pas, savunma, çalım, kalecilik) 5 Aralık 2026 sonrası maçlardan, 90 dakikaya oranlanır. Örneklem: <span className="tabular-nums">{optaNote}</span>
          </p>
        )}
      </Card>

      {/* Position-relative Percentile Summary */}
      {(pct1 || pct2) && (
        <Card padding="md" className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-sm font-semibold text-text-primary">Mevki içi yüzdelik dilim</h2>
            <span className="text-xs text-text-tertiary">Her oyuncu kendi mevkisindeki lig oyuncuları içinde sıralanır</span>
          </div>
          <div className="grid grid-cols-1 gap-6 border-t border-border-light pt-3.5 lg:grid-cols-2">
            {[
              { player: player1, pct: pct1 },
              { player: player2, pct: pct2 },
            ].map(({ player, pct }, idx) => (
              <div key={player?.id || idx} className="space-y-2.5">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-xs font-semibold text-text-primary">{player?.name || '—'}</span>
                  {pct && (
                    <span className="shrink-0 text-xs tabular-nums text-text-tertiary">
                      {pct.positionLabel} ({pct.peerCount})
                    </span>
                  )}
                </div>
                {pct ? (
                  <div className="space-y-2">
                    {pct.items.map((item) => (
                      <div key={item.key} className="space-y-1">
                        <div className="flex items-baseline justify-between gap-2 text-xs">
                          <span className="truncate text-text-secondary">{item.label}</span>
                          <span className="flex shrink-0 items-baseline gap-2 tabular-nums">
                            <span className="font-medium text-text-primary">{item.display}</span>
                            <span className={`min-w-8 text-right font-semibold ${
                              item.percentile >= 75
                                ? 'text-status-success-text'
                                : item.percentile < 35
                                  ? 'text-status-error-text'
                                  : 'text-text-primary'
                            }`}>
                              %{item.percentile}
                            </span>
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-background-tertiary">
                          <div
                            className={`h-full rounded-full ${
                              item.percentile >= 75
                                ? 'bg-status-success'
                                : item.percentile < 35
                                  ? 'bg-status-error'
                                  : 'bg-accent-teal'
                            }`}
                            style={{ width: `${item.percentile}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-text-tertiary">Bu sezon için yüzdelik hesaplamasına yeterli süre yok.</p>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
