import React, { useEffect, useMemo, useState } from 'react';
import { ArrowLeftRight, Calendar, Shield, Star, UserCircle, X } from 'lucide-react';
import { useCompetition } from '../context/competitionState';
import { seasonsFor } from '../data/seasons';
import { getTeam } from '../data/teams';
import { getGroupedFixtures, getStandings } from '../services/competitionService';
import { getPlayersCompareData } from '../services/playerService';
import { formatSeasonLabel, formatShortDay, parseKickoff } from '../utils/dateFormatters';
import { useFavorites } from '../utils/favorites';
import { handleTeamBadgeError } from '../utils/imageFallbacks';
import PlayerAvatar from './PlayerAvatar';
import TeamForm from './TeamForm';
import { Button } from './common/Button';
import { Card } from './common/Card';
import EmptyState from './common/EmptyState';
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

function fmtPerMatch(total, appearances) {
  if (total == null || !appearances || Number(appearances) <= 0) return null;
  return (Number(total) / Number(appearances)).toFixed(1);
}

function isGoalkeeperPos(pos) {
  return ['G', 'GK', 'GOALKEEPER'].includes(String(pos || '').toUpperCase());
}

function isDefenderPos(pos) {
  return ['D', 'DEF', 'DEFENDER'].includes(String(pos || '').toUpperCase());
}

function ratingTone(value) {
  if (value == null) return 'text-text-tertiary';
  if (value >= 7.5) return 'text-status-success-text font-semibold';
  if (value < 5.5) return 'text-status-error-text font-semibold';
  return 'text-text-primary font-medium';
}

export default function FavoritesTab({
  selectedSeason,
  setSelectedSeason,
  onSelectTeam,
  onSelectPlayer,
  onSelectMatch,
  onComparePlayer,
  onNavigateTab,
}) {
  const { competitionKey, activeCompetition } = useCompetition();
  const { teams: favTeamIds, players: favPlayerIds, toggleFavoriteTeam, toggleFavoritePlayer } = useFavorites();
  const [subTab, setSubTab] = useState(() => (favTeamIds.length === 0 && favPlayerIds.length > 0 ? 'players' : 'teams'));

  const [standingsState, setStandingsState] = useState({ key: '', rows: [] });
  const [fixturesState, setFixturesState] = useState({ key: '', gameweeks: [] });
  const [compareState, setCompareState] = useState({ key: '', data: null });

  const seasonParam = selectedSeason || activeCompetition?.default_season || '2026_27';
  const seasonChoices = seasonsFor(competitionKey);
  const activeSeason = seasonChoices.includes(seasonParam) ? seasonParam : (seasonChoices[0] || '2026_27');
  const teamDataKey = `${activeSeason}:${competitionKey}`;

  useEffect(() => {
    if (favTeamIds.length === 0) return undefined;
    let cancelled = false;
    Promise.all([
      getStandings(activeSeason, competitionKey).catch(() => ({ standings: [] })),
      getGroupedFixtures(activeSeason, competitionKey).catch(() => ({ gameweeks: [] })),
    ]).then(([st, fx]) => {
      if (cancelled) return;
      setStandingsState({ key: teamDataKey, rows: st?.standings || [] });
      setFixturesState({ key: teamDataKey, gameweeks: fx?.gameweeks || [] });
    });
    return () => {
      cancelled = true;
    };
  }, [activeSeason, competitionKey, teamDataKey, favTeamIds.length]);

  useEffect(() => {
    if (favPlayerIds.length === 0) return undefined;
    let cancelled = false;
    getPlayersCompareData(competitionKey)
      .then((data) => {
        if (!cancelled) setCompareState({ key: competitionKey, data });
      })
      .catch(() => {
        if (!cancelled) setCompareState({ key: competitionKey, data: null });
      });
    return () => {
      cancelled = true;
    };
  }, [competitionKey, favPlayerIds.length]);

  const loadingTeams = favTeamIds.length > 0 && standingsState.key !== teamDataKey;
  const loadingPlayers = favPlayerIds.length > 0 && compareState.key !== competitionKey;

  const standingsByTeam = useMemo(() => {
    const map = new Map();
    if (standingsState.key !== teamDataKey) return map;
    standingsState.rows.forEach((row, idx) => {
      map.set(String(row.id), { ...row, rank: row.rank ?? idx + 1 });
    });
    return map;
  }, [standingsState, teamDataKey]);

  const nextMatchByTeam = useMemo(() => {
    const map = new Map();
    if (fixturesState.key !== teamDataKey) return map;
    for (const gw of fixturesState.gameweeks) {
      for (const day of gw.days || []) {
        for (const m of day.matches || []) {
          if (m.status === 'COMPLETED') continue;
          const hKey = String(m.home_id);
          const aKey = String(m.away_id);
          if (!map.has(hKey)) map.set(hKey, m);
          if (!map.has(aKey)) map.set(aKey, m);
        }
      }
    }
    return map;
  }, [fixturesState, teamDataKey]);

  const followedTeamItems = useMemo(() => {
    return favTeamIds.map((id) => {
      const standing = standingsByTeam.get(String(id)) || null;
      const meta = getTeam(Number(id), standing?.name);
      const nextMatch = nextMatchByTeam.get(String(id)) || null;
      return { id: Number(id), meta, standing, nextMatch };
    });
  }, [favTeamIds, standingsByTeam, nextMatchByTeam]);

  const compareData = compareState.key === competitionKey ? compareState.data : null;
  const profilesById = useMemo(
    () => new Map((compareData?.profiles || []).map((p) => [String(p.id), p])),
    [compareData],
  );
  const averagesMap = compareData?.averages || {};
  const followedPlayerItems = favPlayerIds.map((id) => {
    const profile = profilesById.get(String(id)) || null;
    const statsMap = averagesMap[String(id)] || {};
    const stats = statsMap[activeSeason] || statsMap.all || null;
    return { id: String(id), profile, stats };
  });
  const followedOutfield = followedPlayerItems.filter((item) => !isGoalkeeperPos(item.profile?.position));
  const followedGoalkeepers = followedPlayerItems.filter((item) => isGoalkeeperPos(item.profile?.position));
  const hasOutfieldTackles = followedOutfield.some((item) => item.stats?.tackles != null);

  return (
    <div className="space-y-5 pb-12">
      <h1 className="visually-hidden">Takip listesi</h1>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <Tabs
            ariaLabel="Takip listesi kategorileri"
            activeKey={subTab}
            onChange={setSubTab}
            items={[
              { id: 'teams', label: 'Takımlar', icon: Shield, count: favTeamIds.length },
              { id: 'players', label: 'Futbolcular', icon: UserCircle, count: favPlayerIds.length },
            ]}
          />
        </div>

        <Select
          aria-label="Sezon seç"
          value={activeSeason}
          onChange={(e) => setSelectedSeason?.(e.target.value)}
          containerClassName="w-36"
          options={seasonChoices.map((s) => ({
            value: s,
            label: s === 'all' ? 'Tüm sezonlar' : formatSeasonLabel(s, '/'),
          }))}
        />
      </div>

      {subTab === 'teams' ? (
        favTeamIds.length === 0 ? (
          <EmptyState
            icon={Star}
            title="Takip edilen takım yok"
            description="Bir takım profilindeki Takip et düğmesine tıklayarak kulüpleri buraya ekleyebilirsin."
            action={
              <Button variant="secondary" size="sm" onClick={() => onNavigateTab?.('teams')}>
                Takım profillerine git
              </Button>
            }
          />
        ) : loadingTeams ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {favTeamIds.map((id) => (
              <Skeleton key={id} className="h-32 w-full" />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {followedTeamItems.map(({ id, meta, standing, nextMatch }) => {
              const isHome = nextMatch && String(nextMatch.home_id) === String(id);
              const opponent = nextMatch
                ? getTeam(isHome ? nextMatch.away_id : nextMatch.home_id, isHome ? nextMatch.away_name : nextMatch.home_name)
                : null;
              const kickoffDay = nextMatch ? formatShortDay(nextMatch.kickoff_label) : '';
              const kickoffTime = nextMatch ? parseKickoff(nextMatch.kickoff_label).time : '';

              return (
                <Card key={id} padding="none" className="overflow-hidden">
                  <div className="flex items-center justify-between gap-3 px-4 py-3.5">
                    <button
                      type="button"
                      onClick={() => onSelectTeam?.(id)}
                      className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 rounded text-left transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                    >
                      <img
                        src={meta.badge}
                        alt=""
                        className="h-9 w-9 shrink-0 object-contain"
                        onError={handleTeamBadgeError}
                      />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-current">{meta.name}</p>
                        <p className="mt-0.5 text-xs tabular-nums text-text-tertiary">
                          {standing ? (
                            <>
                              <span className="font-semibold text-accent-teal">{standing.rank}. sıra</span>
                              <span className="mx-1.5 text-text-muted">·</span>
                              <span className="font-medium text-text-primary">{standing.points} puan</span>
                              <span className="mx-1.5 text-text-muted">·</span>
                              <span>{standing.won}G {standing.drawn}B {standing.lost}M</span>
                            </>
                          ) : (
                            <span>{activeCompetition.shortName} · Bu sezonda puan tablosu yok</span>
                          )}
                        </p>
                      </div>
                    </button>

                    <button
                      type="button"
                      onClick={() => toggleFavoriteTeam(id)}
                      title="Takip listesinden çıkar"
                      aria-label={`${meta.name} takımını takip listesinden çıkar`}
                      className="inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded text-text-tertiary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                    >
                      <X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-light px-4 py-2.5 text-xs">
                    {standing?.form?.length > 0 ? (
                      <div className="flex items-center gap-2">
                        <span className="text-text-tertiary">Form</span>
                        <TeamForm results={standing.form} />
                      </div>
                    ) : (
                      <span className="text-text-muted">Form verisi yok</span>
                    )}

                    {nextMatch && opponent && (
                      <button
                        type="button"
                        onClick={() => onSelectMatch?.(nextMatch)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm text-text-secondary transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                      >
                        <Calendar className="h-3.5 w-3.5 text-text-muted" strokeWidth={1.5} aria-hidden="true" />
                        <span className="font-medium text-text-primary">
                          {isHome ? 'vs' : '@'} {opponent.short || opponent.name}
                        </span>
                        {(kickoffDay || kickoffTime) && (
                          <span className="tabular-nums text-text-tertiary">
                            {[kickoffDay, kickoffTime].filter(Boolean).join(' ')}
                          </span>
                        )}
                      </button>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )
      ) : favPlayerIds.length === 0 ? (
        <EmptyState
          icon={Star}
          title="Takip edilen futbolcu yok"
          description="Bir oyuncu profilindeki Takip et düğmesine tıklayarak oyuncuları buraya ekleyebilirsin."
          action={
            <Button variant="secondary" size="sm" onClick={() => onNavigateTab?.('players')}>
              Oyuncu profillerine git
            </Button>
          }
        />
      ) : loadingPlayers ? (
        <Card padding="md" className="space-y-2.5">
          {favPlayerIds.map((id) => (
            <Skeleton key={id} className="h-12 w-full" />
          ))}
        </Card>
      ) : (
        <div className="space-y-4">
          {followedOutfield.length > 0 && (
            <Card padding="none" className="overflow-hidden">
              {followedGoalkeepers.length > 0 && (
                <div className="border-b border-border-light px-4 py-2.5 text-xs font-semibold text-text-tertiary">
                  Saha oyuncuları ({followedOutfield.length})
                </div>
              )}
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-border-light bg-background-secondary text-xs font-medium text-text-tertiary">
                      <th scope="col" className="py-2.5 pl-4 pr-3">Futbolcu</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Maç</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Dk</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Gol</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Asist</th>
                      <th scope="col" className="py-2.5 px-3 text-right whitespace-nowrap" title="Maç başına toplam şut (isabetli şut)">
                        Şut (İsab.) / maç
                      </th>
                      {hasOutfieldTackles && (
                        <th scope="col" className="py-2.5 px-3 text-right whitespace-nowrap" title="Maç başına müdahale (top çalma)">
                          Müdahale / maç
                        </th>
                      )}
                      <th scope="col" className="py-2.5 px-3 text-right">Reyting</th>
                      <th scope="col" className="py-2.5 pl-2 pr-4 text-right w-24">İşlem</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-light">
                    {followedOutfield.map(({ id, profile, stats }) => {
                      const isDef = isDefenderPos(profile?.position);
                      const team = profile?.teamId ? getTeam(profile.teamId, profile.teamName) : null;
                      const shotsPm = fmtPerMatch(stats?.shots, stats?.appearances);
                      const shotsOtPm = fmtPerMatch(stats?.shots_ontarget, stats?.appearances);
                      const tacklesPm = fmtPerMatch(stats?.tackles, stats?.appearances);

                      return (
                        <tr key={id} className="transition-colors hover:bg-background-tertiary">
                          <td className="py-2.5 pl-4 pr-3">
                            <button
                              type="button"
                              onClick={() => onSelectPlayer?.(id, profile ? { name: profile.name, teamName: profile.teamName } : null)}
                              className="flex min-w-0 cursor-pointer items-center gap-3 rounded text-left transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                            >
                              <PlayerAvatar
                                player={profile || { id, name: `Oyuncu #${id}` }}
                                size="sm"
                                shape="circle"
                                className="h-8 w-8 shrink-0"
                              />
                              <div className="min-w-0">
                                <p className="truncate font-medium text-current">
                                  {profile?.name || `Oyuncu #${id}`}
                                </p>
                                <p className="mt-0.5 flex items-center gap-1.5 text-xs text-text-tertiary">
                                  {team?.badge && (
                                    <img src={team.badge} alt="" className="h-3.5 w-3.5 shrink-0 object-contain" onError={handleTeamBadgeError} />
                                  )}
                                  <span className="truncate">
                                    {[profile?.teamName, POSITION_LABELS[profile?.position] || profile?.position].filter(Boolean).join(' · ') || activeCompetition.shortName}
                                  </span>
                                </p>
                              </div>
                            </button>
                          </td>

                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.appearances ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.minutes != null ? `${Math.round(stats.minutes)}'` : '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums font-medium text-text-primary">
                            {stats?.goals ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.assists ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums whitespace-nowrap text-text-secondary">
                            {shotsPm != null ? (
                              <>
                                <span className={!isDef ? 'font-medium text-text-primary' : ''}>{shotsPm}</span>
                                {shotsOtPm != null && <span className="text-text-tertiary"> ({shotsOtPm})</span>}
                              </>
                            ) : '—'}
                          </td>
                          {hasOutfieldTackles && (
                            <td className={`py-2.5 px-3 text-right tabular-nums ${isDef && tacklesPm != null ? 'font-medium text-text-primary' : 'text-text-secondary'}`}>
                              {tacklesPm ?? '—'}
                            </td>
                          )}
                          <td className={`py-2.5 px-3 text-right tabular-nums ${ratingTone(stats?.avg_rating)}`}>
                            {stats?.avg_rating != null ? Number(stats.avg_rating).toFixed(1) : '—'}
                          </td>
                          <td className="py-2.5 pl-2 pr-4 text-right">
                            <div className="inline-flex items-center justify-end gap-1">
                              {onComparePlayer && profile && (
                                <button
                                  type="button"
                                  onClick={() => onComparePlayer(id)}
                                  title="Karşılaştır"
                                  aria-label={`${profile.name} oyuncusunu karşılaştır`}
                                  className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded text-text-tertiary transition-colors hover:bg-background-primary hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                                >
                                  <ArrowLeftRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => toggleFavoritePlayer(id)}
                                title="Takip listesinden çıkar"
                                aria-label={`${profile?.name || id} oyuncusunu takip listesinden çıkar`}
                                className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded text-text-tertiary transition-colors hover:bg-background-primary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                              >
                                <X className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {followedGoalkeepers.length > 0 && (
            <Card padding="none" className="overflow-hidden">
              {followedOutfield.length > 0 && (
                <div className="border-b border-border-light px-4 py-2.5 text-xs font-semibold text-text-tertiary">
                  Kaleciler ({followedGoalkeepers.length})
                </div>
              )}
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-border-light bg-background-secondary text-xs font-medium text-text-tertiary">
                      <th scope="col" className="py-2.5 pl-4 pr-3">Kaleci</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Maç</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Dk</th>
                      <th scope="col" className="py-2.5 px-3 text-right whitespace-nowrap">Clean sheet</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Kurtarış</th>
                      <th scope="col" className="py-2.5 px-3 text-right whitespace-nowrap">Kurtarış %</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Yenen</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Reyting</th>
                      <th scope="col" className="py-2.5 pl-2 pr-4 text-right w-24">İşlem</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-light">
                    {followedGoalkeepers.map(({ id, profile, stats }) => {
                      const team = profile?.teamId ? getTeam(profile.teamId, profile.teamName) : null;

                      return (
                        <tr key={id} className="transition-colors hover:bg-background-tertiary">
                          <td className="py-2.5 pl-4 pr-3">
                            <button
                              type="button"
                              onClick={() => onSelectPlayer?.(id, profile ? { name: profile.name, teamName: profile.teamName } : null)}
                              className="flex min-w-0 cursor-pointer items-center gap-3 rounded text-left transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                            >
                              <PlayerAvatar
                                player={profile || { id, name: `Oyuncu #${id}` }}
                                size="sm"
                                shape="circle"
                                className="h-8 w-8 shrink-0"
                              />
                              <div className="min-w-0">
                                <p className="truncate font-medium text-current">
                                  {profile?.name || `Oyuncu #${id}`}
                                </p>
                                <p className="mt-0.5 flex items-center gap-1.5 text-xs text-text-tertiary">
                                  {team?.badge && (
                                    <img src={team.badge} alt="" className="h-3.5 w-3.5 shrink-0 object-contain" onError={handleTeamBadgeError} />
                                  )}
                                  <span className="truncate">
                                    {[profile?.teamName, 'Kaleci'].filter(Boolean).join(' · ')}
                                  </span>
                                </p>
                              </div>
                            </button>
                          </td>

                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.appearances ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.minutes != null ? `${Math.round(stats.minutes)}'` : '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums font-medium text-text-primary">
                            {stats?.clean_sheets ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.saves ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.save_pct != null ? `%${Number(stats.save_pct).toFixed(0)}` : '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                            {stats?.goals_conceded ?? '—'}
                          </td>
                          <td className={`py-2.5 px-3 text-right tabular-nums ${ratingTone(stats?.avg_rating)}`}>
                            {stats?.avg_rating != null ? Number(stats.avg_rating).toFixed(1) : '—'}
                          </td>
                          <td className="py-2.5 pl-2 pr-4 text-right">
                            <div className="inline-flex items-center justify-end gap-1">
                              {onComparePlayer && profile && (
                                <button
                                  type="button"
                                  onClick={() => onComparePlayer(id)}
                                  title="Karşılaştır"
                                  aria-label={`${profile.name} oyuncusunu karşılaştır`}
                                  className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded text-text-tertiary transition-colors hover:bg-background-primary hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                                >
                                  <ArrowLeftRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => toggleFavoritePlayer(id)}
                                title="Takip listesinden çıkar"
                                aria-label={`${profile?.name || id} oyuncusunu takip listesinden çıkar`}
                                className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded text-text-tertiary transition-colors hover:bg-background-primary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                              >
                                <X className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
