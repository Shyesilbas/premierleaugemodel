import React, { useEffect, useMemo, useState } from 'react';
import { ArrowRight, ChevronRight, Search, X } from 'lucide-react';
import { useCompetition } from '../../context/competitionState';
import { getTeam } from '../../data/teams';
import { getMatchDetails } from '../../services/matchService';
import { formatSeasonLabel, parseKickoff } from '../../utils/dateFormatters';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import CompetitionBadge from '../team-profile/CompetitionBadge';
import { COMPETITIONS, competitionOf } from '../team-profile/teamProfileUtils';
import PlayerAvatar from '../PlayerAvatar';
import { Button } from '../common/Button';
import { Card } from '../common/Card';
import { Input } from '../common/Input';
import ModalDialog from '../common/ModalDialog';
import { Select } from '../common/Select';
import Skeleton from '../common/Skeleton';

const PAGE_SIZE = 20;

function foldText(s) {
  return String(s || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ı/g, 'i')
    .replace(/İ/g, 'i')
    .toLowerCase()
    .trim();
}

function ratingTone(rating) {
  if (rating == null) return 'text-text-tertiary';
  if (rating >= 7.5) return 'text-status-success-text font-semibold';
  if (rating < 5.5) return 'text-status-error-text font-semibold';
  return 'text-text-primary font-medium';
}

function sidesOf(match) {
  if (competitionOf(match).order > 0) {
    const home = getTeam(match.home_id, match.home_name);
    const away = getTeam(match.away_id, match.away_name);
    return { home, away, homeScore: match.home_score, awayScore: match.away_score };
  }
  const opponent = getTeam(match.opponent_id, match.opponent_name);
  const team = getTeam(match.team_id, match.team_name);
  const home = match.is_home ? team : opponent;
  const away = match.is_home ? opponent : team;
  return {
    home,
    away,
    homeScore: match.is_home ? match.team_score : match.opp_score,
    awayScore: match.is_home ? match.opp_score : match.team_score,
  };
}

function toMatchModalData(match) {
  if (competitionOf(match).order > 0) {
    return {
      match_id: match.match_id,
      status: match.team_score !== null && match.team_score !== undefined ? 'COMPLETED' : 'UNPLAYED',
      gameweek: match.gameweek,
      kickoff_label: match.kickoff,
      home_id: match.home_id,
      home_name: match.home_name,
      home_score: match.home_score,
      away_id: match.away_id,
      away_name: match.away_name,
      away_score: match.away_score,
      ground_name: match.ground_name || '',
      stage: match.stage,
      group: match.group,
    };
  }
  const opponent = getTeam(match.opponent_id, match.opponent_name);
  const team = getTeam(match.team_id, match.team_name);
  const home = match.is_home ? team : opponent;
  const away = match.is_home ? opponent : team;
  return {
    match_id: match.match_id,
    status: match.team_score !== null && match.team_score !== undefined ? 'COMPLETED' : 'UNPLAYED',
    gameweek: match.gameweek,
    kickoff_label: match.kickoff,
    home_id: home.id,
    home_name: home.name,
    home_score: match.is_home ? match.team_score : match.opp_score,
    away_id: away.id,
    away_name: away.name,
    away_score: match.is_home ? match.opp_score : match.team_score,
    ground_name: competitionOf(match).name,
  };
}

function findPlayerInDetails(details, player) {
  if (!details?.player_stats || !player) return null;
  const all = [...(details.player_stats.home || []), ...(details.player_stats.away || [])];
  if (player.id != null) {
    const byId = all.find((p) => String(p.id) === String(player.id));
    if (byId) return byId;
  }
  const targetName = foldText(player.name);
  if (!targetName) return null;
  return all.find((p) => foldText(p.name) === targetName) || null;
}

function StatBlock({ title, rows }) {
  const visible = rows.filter(Boolean);
  if (visible.length === 0) return null;
  return (
    <div className="min-w-0">
      <h4 className="mb-1.5 text-xs font-semibold text-text-tertiary">{title}</h4>
      <dl className="divide-y divide-border-light border-t border-border-light text-xs">
        {visible.map(([label, value, tone]) => (
          <div key={label} className="flex items-center justify-between gap-2 py-1.5">
            <dt className="truncate text-text-secondary">{label}</dt>
            <dd className={`shrink-0 font-semibold tabular-nums ${tone || 'text-text-primary'}`}>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function PlayerMatchPerformanceModal({ match, player, competitionKey, onClose, onGoToMatch }) {
  const [detailState, setDetailState] = useState({ matchId: null, data: null });

  const matchId = match?.match_id ?? null;
  useEffect(() => {
    if (!matchId) return undefined;
    let cancelled = false;
    getMatchDetails(matchId)
      .then((data) => {
        if (!cancelled) setDetailState({ matchId, data });
      })
      .catch(() => {
        if (!cancelled) setDetailState({ matchId, data: null });
      });
    return () => {
      cancelled = true;
    };
  }, [matchId]);

  if (!match) return null;

  const loadingDetails = detailState.matchId !== matchId;
  const detailStats = !loadingDetails ? findPlayerInDetails(detailState.data, player) : null;

  const { home, away, homeScore, awayScore } = sidesOf(match);
  const kickoff = parseKickoff(match.kickoff);
  const comp = competitionOf(match, competitionKey);
  const isGK = ['G', 'GK', 'GOALKEEPER'].includes(String(player?.position || '').toUpperCase());

  const rating = detailStats?.rating ?? match.rating ?? null;
  const minutes = Number(detailStats?.minutes ?? match.minutes_played ?? 0);
  const goals = Number(detailStats?.goals ?? match.goals ?? 0);
  const assists = Number(detailStats?.assists ?? match.assists ?? 0);
  const saves = Number(detailStats?.saves ?? 0);
  const shots = Number(detailStats?.shots ?? 0);
  const shotsOt = Number(detailStats?.shots_ontarget ?? 0);
  const xg = detailStats?.expected_goals ?? match.expected_goals ?? null;
  const xa = detailStats?.expected_assists ?? match.expected_assists ?? null;
  const passes = detailStats?.passes;
  const accPasses = detailStats?.accurate_passes;
  const passPct = passes > 0 && accPasses != null ? Math.round((accPasses / passes) * 100) : null;

  const attackRows = [
    !isGK && ['Gol', goals, goals > 0 ? 'text-status-success-text' : null],
    !isGK && ['Asist', assists, assists > 0 ? 'text-accent-teal' : null],
    xg != null && ['Beklenen gol (xG)', Number(xg).toFixed(2)],
    xa != null && ['Beklenen asist (xA)', Number(xa).toFixed(2)],
    detailStats && !isGK && ['Şut (isabetli)', shots > 0 ? `${shots} (${shotsOt})` : '0'],
    detailStats?.key_passes != null && ['Kilit pas', detailStats.key_passes],
    detailStats && Number(detailStats.penalties_won) > 0 && ['Kazanılan penaltı', detailStats.penalties_won],
    detailStats && Number(detailStats.penalties_missed) > 0 && ['Kaçan penaltı', detailStats.penalties_missed, 'text-status-error-text'],
    detailStats && Number(detailStats.offsides) > 0 && ['Ofsayt', detailStats.offsides],
    detailStats?.attack_rating != null && ['Hücum notu', Number(detailStats.attack_rating).toFixed(1)],
  ];

  const passingRows = [
    passes != null && ['İsabetli pas', passPct != null ? `${accPasses}/${passes} (%${passPct})` : passes],
    detailStats?.touches != null && ['Topla buluşma', detailStats.touches],
    detailStats?.duels_won != null && ['İkili mücadele', `${detailStats.duels_won} / ${(detailStats.duels_won || 0) + (detailStats.duels_lost || 0)}`],
  ];

  const defenseRows = [
    isGK && ['Kurtarış', saves, saves > 0 ? 'text-status-success-text' : null],
    isGK && ['Yenen gol', detailStats?.opp_score ?? match.opp_score ?? 0],
    detailStats?.tackles != null && ['Top çalma', detailStats.tackles],
    detailStats?.interceptions != null && ['Pas arası', detailStats.interceptions],
    detailStats?.clearances != null && ['Uzaklaştırma', detailStats.clearances],
    detailStats?.ball_recoveries != null && ['Top kazanımı', detailStats.ball_recoveries],
    detailStats && Number(detailStats.penalties_conceded) > 0 && ['Yaptırılan penaltı', detailStats.penalties_conceded, 'text-status-error-text'],
    detailStats?.defense_rating != null && ['Savunma notu', Number(detailStats.defense_rating).toFixed(1)],
  ];

  const disciplineRows = [
    detailStats && ['Yapılan faul', detailStats.fouls_committed ?? 0],
    detailStats && ['Kazanılan faul', detailStats.fouls_won ?? 0],
    detailStats && ['Sarı kart', detailStats.yellow_cards ?? 0, detailStats.yellow_cards > 0 ? 'text-status-warning-text' : null],
    detailStats && ['Kırmızı kart', detailStats.red_cards ?? 0, detailStats.red_cards > 0 ? 'text-status-error-text' : null],
  ];

  const blocks = [
    { key: 'attack', title: 'Hücum', rows: attackRows },
    { key: 'passing', title: 'Pas ve oyun içi', rows: passingRows },
    { key: 'defense', title: isGK ? 'Kalecilik' : 'Savunma', rows: defenseRows },
    { key: 'discipline', title: 'Disiplin', rows: disciplineRows },
  ].filter((b) => b.rows.some(Boolean));

  return (
    <ModalDialog
      open={Boolean(match)}
      onClose={onClose}
      ariaLabel={`${player?.name || 'Oyuncu'} maç istatistikleri`}
      maxWidthClass="max-w-xl"
    >
      {/* Header with player photo + match scoreline */}
      <div className="flex items-start justify-between gap-3 border-b border-border-light px-5 py-4">
        <div className="flex min-w-0 items-center gap-3.5">
          <PlayerAvatar player={player} size="md" shape="circle" className="h-12 w-12 shrink-0" />
          <div className="min-w-0 space-y-1">
            <h3 className="truncate text-base font-semibold leading-tight text-text-primary">
              {player?.name || 'Oyuncu'}
              {player?.shirt ? <span className="ml-1.5 text-xs font-normal tabular-nums text-text-tertiary">#{player.shirt}</span> : null}
            </h3>
            <div className="flex flex-wrap items-center gap-1.5 text-xs font-medium text-text-primary">
              <img src={home.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
              <span className="truncate">{home.short || home.name}</span>
              <span className="font-semibold tabular-nums">{homeScore} - {awayScore}</span>
              <span className="truncate">{away.short || away.name}</span>
              <img src={away.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
            </div>
            <p className="text-xs tabular-nums text-text-tertiary">
              {kickoff.date} · {comp.order > 0 ? match.round_label : `${Math.round(Number(match.gameweek) || 1)}. hafta`}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Kapat"
          className="cursor-pointer rounded p-1 text-text-tertiary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
        >
          <X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
        </button>
      </div>

      {/* Headline 4-col summary */}
      <div className="grid grid-cols-4 divide-x divide-border-light border-b border-border-light py-3 text-center">
        <div className="px-2">
          <span className="block text-xs text-text-tertiary">Reyting</span>
          <span className={`mt-0.5 block text-lg tabular-nums ${ratingTone(rating)}`}>
            {rating != null ? Number(rating).toFixed(1) : '-'}
          </span>
        </div>
        <div className="px-2">
          <span className="block text-xs text-text-tertiary">{match.started ? 'İlk 11' : 'Yedek'}</span>
          <span className="mt-0.5 block text-lg font-semibold tabular-nums text-text-primary">{minutes}&apos;</span>
        </div>
        {isGK ? (
          <>
            <div className="px-2">
              <span className="block text-xs text-text-tertiary">Kurtarış</span>
              <span className="mt-0.5 block text-lg font-semibold tabular-nums text-text-primary">
                {loadingDetails ? '-' : saves}
              </span>
            </div>
            <div className="px-2">
              <span className="block text-xs text-text-tertiary">Yenen</span>
              <span className="mt-0.5 block text-lg font-semibold tabular-nums text-text-primary">
                {match.opp_score ?? 0}
              </span>
            </div>
          </>
        ) : (
          <>
            <div className="px-2">
              <span className="block text-xs text-text-tertiary">Gol</span>
              <span className="mt-0.5 block text-lg font-semibold tabular-nums text-text-primary">{goals}</span>
            </div>
            <div className="px-2">
              <span className="block text-xs text-text-tertiary">Asist</span>
              <span className="mt-0.5 block text-lg font-semibold tabular-nums text-text-primary">{assists}</span>
            </div>
          </>
        )}
      </div>

      {/* Detailed categorized stats */}
      <div className="px-5 py-4">
        {loadingDetails ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2" role="status" aria-label="Maç istatistikleri yükleniyor">
            <Skeleton className="h-28 w-full" />
            <Skeleton className="h-28 w-full" />
          </div>
        ) : blocks.length > 0 ? (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            {blocks.map((block) => (
              <StatBlock key={block.key} title={block.title} rows={block.rows} />
            ))}
          </div>
        ) : (
          <p className="py-3 text-center text-sm text-text-tertiary">
            Bu maç için ek oyuncu istatistiği bulunamadı.
          </p>
        )}
      </div>

      {/* Footer */}
      <div className="flex items-center justify-end gap-2 border-t border-border-light px-5 py-3">
        <Button variant="secondary" size="sm" onClick={onClose}>
          Kapat
        </Button>
        <Button
          variant="primary"
          size="sm"
          rightIcon={<ArrowRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />}
          onClick={() => {
            const modalData = toMatchModalData(match);
            onClose();
            onGoToMatch?.(modalData);
          }}
        >
          Maç detayına git
        </Button>
      </div>
    </ModalDialog>
  );
}

export default function PlayerMatchHistory({
  player = null,
  matches = [],
  playedMatchCount = 0,
  loading,
  season,
  onSelectMatch,
  onOpenMatchPerformance,
  hasEuropean = false,
  europeanStats = null,
  selectedCompetition = 'all',
  onCompetitionChange,
}) {
  const { competitionKey } = useCompetition();
  const [opponentQuery, setOpponentQuery] = useState('');
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [internalSelectedMatch, setInternalSelectedMatch] = useState(null);

  const openPerformance = (match) => {
    if (onOpenMatchPerformance) {
      onOpenMatchPerformance(match);
    } else {
      setInternalSelectedMatch(match);
    }
  };

  const hasXg = useMemo(
    () => matches.some((m) => m.expected_goals != null),
    [matches],
  );

  const localFiltered = useMemo(() => {
    const q = foldText(opponentQuery);
    if (!q) return matches;
    return matches.filter((m) => {
      const opp = foldText(m.opponent_name || `${m.home_name || ''} ${m.away_name || ''}`);
      return opp.includes(q);
    });
  }, [matches, opponentQuery]);

  const orderedDescending = useMemo(() => [...localFiltered].reverse(), [localFiltered]);
  const visibleMatches = orderedDescending.slice(0, visibleCount);
  const colSpan = hasXg ? 8 : 7;

  return (
    <>
      <Card padding="none" className="overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-border-light px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-text-primary">Maç günlüğü</h2>
            <p className="text-xs tabular-nums text-text-tertiary">
              {playedMatchCount} oynanmış maç · {season === 'all' ? 'Tüm sezonlar' : formatSeasonLabel(season)}
              {localFiltered.length !== matches.length && ` · ${localFiltered.length} eşleşme`}
              {europeanStats && ` · Avrupa ${europeanStats.appearances} maç (${europeanStats.goals}G/${europeanStats.assists}A)`}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="w-44">
              <Input
                value={opponentQuery}
                onChange={(e) => {
                  setOpponentQuery(e.target.value);
                  setVisibleCount(PAGE_SIZE);
                }}
                placeholder="Rakip ara..."
                aria-label="Rakip takıma göre filtrele"
                leftIcon={<Search className="h-3.5 w-3.5" aria-hidden="true" />}
              />
            </div>

            {hasEuropean && (
              <div className="w-40">
                <Select
                  id="competition-filter-select"
                  aria-label="Turnuva filtresi"
                  value={selectedCompetition}
                  onChange={(event) => {
                    onCompetitionChange?.(event.target.value);
                    setVisibleCount(PAGE_SIZE);
                  }}
                  options={[
                    { value: 'all', label: 'Tüm turnuvalar' },
                    ...Object.entries(COMPETITIONS)
                      .filter(([key, competition]) => competition.order > 0 || key === competitionKey)
                      .map(([key, competition]) => ({ value: key, label: competition.name })),
                  ]}
                />
              </div>
            )}
          </div>
        </div>

        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-11 w-full" />
            ))}
          </div>
        ) : !playedMatchCount ? (
          <div className="py-12 text-center text-xs font-medium text-text-secondary">
            Seçilen sezonda oyuncunun süre aldığı maç bulunamadı.
          </div>
        ) : visibleMatches.length === 0 ? (
          <div className="py-10 text-center text-xs font-medium text-text-secondary">
            Aramanızla eşleşen karşılaşma kaydı bulunmuyor.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-border-light bg-background-secondary text-xs text-text-tertiary">
                    <th scope="col" className="py-2.5 pl-4 pr-3 font-medium whitespace-nowrap">Tarih / Tur</th>
                    <th scope="col" className="py-2.5 px-3 font-medium">Karşılaşma</th>
                    <th scope="col" className="py-2.5 px-3 font-medium whitespace-nowrap">Süre</th>
                    <th scope="col" className="py-2.5 px-3 font-medium text-right">Gol</th>
                    <th scope="col" className="py-2.5 px-3 font-medium text-right">Asist</th>
                    {hasXg && <th scope="col" className="py-2.5 px-3 font-medium text-right">xG</th>}
                    <th scope="col" className="py-2.5 px-3 font-medium text-right">Reyting</th>
                    <th scope="col" className="py-2.5 pl-2 pr-4 w-8" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-light">
                  {visibleMatches.map((match, idx) => {
                    const prevMatch = idx > 0 ? visibleMatches[idx - 1] : null;
                    const teamChanged = Boolean(
                      prevMatch && prevMatch.team_id && match.team_id && String(prevMatch.team_id) !== String(match.team_id),
                    );
                    const { home, away, homeScore, awayScore } = sidesOf(match);
                    const competition = competitionOf(match, competitionKey);
                    const played = match.team_score !== null && match.team_score !== undefined;
                    const kickoff = parseKickoff(match.kickoff);

                    return (
                      <React.Fragment key={`${match.match_id}-${idx}`}>
                        {teamChanged && (
                          <tr className="bg-background-secondary">
                            <td colSpan={colSpan} className="px-4 py-1.5 text-xs font-medium text-text-secondary">
                              Kulüp değişimi: {match.team_name} → {prevMatch.team_name}
                            </td>
                          </tr>
                        )}
                        <tr
                          onClick={() => openPerformance(match)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              openPerformance(match);
                            }
                          }}
                          tabIndex={0}
                          className="group cursor-pointer transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:bg-background-tertiary"
                        >
                          <td className="py-2.5 pl-4 pr-3 whitespace-nowrap">
                            <span className="block text-xs font-medium text-text-primary tabular-nums">
                              {kickoff.date}
                            </span>
                            <div className="mt-0.5 flex items-center gap-1.5 text-xs text-text-tertiary tabular-nums">
                              {season === 'all' && <span>{formatSeasonLabel(match.season)}</span>}
                              {hasEuropean && <CompetitionBadge competition={competition} />}
                              <span>{competition.order > 0 ? match.round_label : `H${Math.round(Number(match.gameweek) || 1)}`}</span>
                              <span>·</span>
                              <span>{match.is_home ? 'İç' : 'Dep'}</span>
                            </div>
                          </td>

                          <td className="py-2.5 px-3 min-w-60">
                            <div className="flex items-center gap-2 text-xs">
                              <div className="flex min-w-0 flex-1 items-center justify-end gap-1.5 text-right">
                                <span className={`truncate ${match.is_home ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>
                                  {home.short || home.name}
                                </span>
                                <img src={home.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                              </div>
                              <span className="min-w-11 shrink-0 text-center font-semibold text-text-primary tabular-nums">
                                {played ? `${homeScore}-${awayScore}` : kickoff.time || 'vs'}
                              </span>
                              <div className="flex min-w-0 flex-1 items-center gap-1.5">
                                <img src={away.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                                <span className={`truncate ${!match.is_home ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>
                                  {away.short || away.name}
                                </span>
                              </div>
                            </div>
                          </td>

                          <td className="py-2.5 px-3 whitespace-nowrap text-xs tabular-nums">
                            <span className="font-semibold text-text-primary">{match.minutes_played || 0}&apos;</span>
                            <span className="ml-1.5 text-text-tertiary">{match.started ? 'İlk 11' : 'Yedek'}</span>
                          </td>

                          <td className={`py-2.5 px-3 text-right tabular-nums ${Number(match.goals) > 0 ? 'font-semibold text-text-primary' : 'text-text-tertiary'}`}>
                            {match.goals || 0}
                          </td>

                          <td className={`py-2.5 px-3 text-right tabular-nums ${Number(match.assists) > 0 ? 'font-semibold text-text-primary' : 'text-text-tertiary'}`}>
                            {match.assists || 0}
                          </td>

                          {hasXg && (
                            <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                              {match.expected_goals != null ? Number(match.expected_goals).toFixed(2) : '—'}
                            </td>
                          )}

                          <td className={`py-2.5 px-3 text-right text-sm tabular-nums ${ratingTone(match.rating)}`}>
                            {match.rating != null ? match.rating.toFixed(1) : '—'}
                          </td>

                          <td className="py-2.5 pl-2 pr-4 text-right">
                            <ChevronRight className="h-4 w-4 text-text-muted transition-transform group-hover:translate-x-0.5" strokeWidth={1.5} aria-hidden="true" />
                          </td>
                        </tr>
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {visibleMatches.length < orderedDescending.length && (
              <div className="flex items-center justify-between border-t border-border-light bg-background-secondary px-4 py-3 text-xs text-text-secondary">
                <span className="tabular-nums">
                  {visibleMatches.length} / {orderedDescending.length} maç gösteriliyor
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setVisibleCount((prev) => prev + PAGE_SIZE)}
                >
                  Daha fazla göster
                </Button>
              </div>
            )}
          </>
        )}
      </Card>

      {!onOpenMatchPerformance && (
        <PlayerMatchPerformanceModal
          match={internalSelectedMatch}
          player={player}
          competitionKey={competitionKey}
          onClose={() => setInternalSelectedMatch(null)}
          onGoToMatch={onSelectMatch}
        />
      )}
    </>
  );
}
