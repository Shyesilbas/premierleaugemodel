import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight,
  Clock,
  CornerDownLeft,
  Moon,
  Search,
  SearchX,
  Shield,
  Sun,
  Trophy,
  X,
} from 'lucide-react';
import { useCompetition } from '../../context/competitionState';
import { useTheme } from '../../context/themeState';
import { getTeam } from '../../data/teams';
import { getTeams } from '../../services/competitionService';
import { getPlayersCompareData } from '../../services/playerService';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import { clearRecentHistory, getRecentHistory } from '../../utils/recentHistory';
import PlayerAvatar from '../PlayerAvatar';
import EmptyState from './EmptyState';

function foldText(s) {
  return String(s || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ı/g, 'i')
    .replace(/İ/g, 'i')
    .toLowerCase()
    .trim();
}

export default function CommandPalette({
  isOpen,
  onClose,
  onSelectPlayer,
  onSelectTeam,
  onSelectMatch,
  onNavigateTab,
}) {
  const { activeCompetition, competitionKey, competitionsList, selectCompetition, hasAudit } = useCompetition();
  const { theme, toggleTheme } = useTheme();
  const [directory, setDirectory] = useState({ competition: '', players: [], teams: [] });

  useEffect(() => {
    if (!isOpen) return undefined;
    if (directory.competition === competitionKey && directory.players.length > 0) return undefined;
    let active = true;
    const season = activeCompetition?.default_season || '2026_27';
    Promise.all([
      getPlayersCompareData(competitionKey).catch(() => ({ profiles: [], averages: {} })),
      getTeams(season, competitionKey).catch(() => ({ teams: [] })),
    ]).then(([comparePayload, teamsPayload]) => {
      if (!active) return;
      const averages = comparePayload?.averages || {};
      const enrichedPlayers = (comparePayload?.profiles || []).map((p) => {
        const curStats = averages[String(p.id)]?.[season];
        const isCurrentSeason = Boolean(curStats && Number(curStats.appearances || 0) > 0);
        const curTeams = curStats?.teams || [];
        const curTeamNames = curStats?.team_names || [];
        const currentTeamId = isCurrentSeason
          ? (curTeams.length > 0 ? curTeams[curTeams.length - 1] : p.teamId)
          : null;
        const currentTeamName = isCurrentSeason
          ? (curTeamNames.length > 0 ? curTeamNames[curTeamNames.length - 1] : p.teamName)
          : null;
        return {
          ...p,
          isCurrentSeason,
          teamId: currentTeamId,
          teamName: currentTeamName,
        };
      });
      setDirectory({
        competition: competitionKey,
        players: enrichedPlayers,
        teams: (teamsPayload?.teams || []).map((t) => getTeam(t.id, t.name)),
      });
    });
    return () => {
      active = false;
    };
  }, [isOpen, competitionKey, activeCompetition?.default_season, directory.competition, directory.players.length]);

  if (!isOpen) return null;

  const players = directory.competition === competitionKey ? directory.players : [];
  const teams = directory.competition === competitionKey ? directory.teams : [];

  return (
    <CommandPaletteDialog
      competitionName={activeCompetition?.name || 'Premier League'}
      competitionKey={competitionKey}
      competitionsList={competitionsList}
      hasAudit={hasAudit}
      theme={theme}
      players={players}
      teams={teams}
      onClose={onClose}
      onSelectPlayer={onSelectPlayer}
      onSelectTeam={onSelectTeam}
      onSelectMatch={onSelectMatch}
      onNavigateTab={onNavigateTab}
      onSelectCompetition={selectCompetition}
      onToggleTheme={toggleTheme}
    />
  );
}

function CommandPaletteDialog({
  competitionName,
  competitionKey,
  competitionsList,
  hasAudit,
  theme,
  players,
  teams,
  onClose,
  onSelectPlayer,
  onSelectTeam,
  onSelectMatch,
  onNavigateTab,
  onSelectCompetition,
  onToggleTheme,
}) {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [recent, setRecent] = useState(() => getRecentHistory());
  const dialogRef = useRef(null);
  const inputRef = useRef(null);
  const listRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    if (!dialog.open) {
      dialog.setAttribute('closedby', 'any');
      dialog.showModal();
    }
    const timer = window.setTimeout(() => inputRef.current?.focus(), 20);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return undefined;

    const isOutside = (e) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };

    let pressedOutside = false;
    const onDown = (e) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e) => {
      if (pressedOutside && isOutside(e)) onClose();
      pressedOutside = false;
    };
    dialog.addEventListener('pointerdown', onDown);
    dialog.addEventListener('pointerup', onUp);
    return () => {
      dialog.removeEventListener('pointerdown', onDown);
      dialog.removeEventListener('pointerup', onUp);
    };
  }, [onClose]);

  const q = foldText(query);

  const quickActions = useMemo(() => {
    const actions = [
      { id: 'tab-fixtures', label: 'Fikstür ve puan durumu', keywords: 'fikstur maclar puan durumu', kind: 'tab', tab: 'fixtures' },
      { id: 'tab-teams', label: 'Takım profilleri', keywords: 'takimlar kadro kulup', kind: 'tab', tab: 'teams' },
      { id: 'tab-players', label: 'Oyuncu profilleri', keywords: 'oyuncular futbolcu', kind: 'tab', tab: 'players' },
      { id: 'tab-compare', label: 'Oyuncu karşılaştırma', keywords: 'karsilastir compare', kind: 'tab', tab: 'player-compare' },
      { id: 'tab-favorites', label: 'Takip listesi', keywords: 'favori takip yildiz watchlist', kind: 'tab', tab: 'favorites' },
      { id: 'tab-stats', label: 'İstatistikler', keywords: 'istatistik gol kralligi asist kart', kind: 'tab', tab: 'stats' },
      { id: 'tab-referees', label: 'Hakemler', keywords: 'hakem kart faul', kind: 'tab', tab: 'referees' },
      ...(hasAudit
        ? [{ id: 'tab-audit', label: 'Model denetimi', keywords: 'model audit kalibrasyon tahmin', kind: 'tab', tab: 'audit' }]
        : []),
      ...competitionsList
        .filter((c) => c.key !== competitionKey)
        .map((c) => ({
          id: `comp-${c.key}`,
          label: `${c.name} turnuvasına geç`,
          keywords: `${c.name} ${c.shortName} lig turnuva`,
          kind: 'competition',
          competitionKey: c.key,
        })),
      {
        id: 'toggle-theme',
        label: theme === 'dark' ? 'Aydınlık temaya geç' : 'Karanlık temaya geç',
        keywords: 'tema dark light karanlik aydinlik',
        kind: 'theme',
      },
    ];
    if (!q) return actions.slice(0, 4);
    return actions.filter((a) => foldText(`${a.label} ${a.keywords}`).includes(q)).slice(0, 5);
  }, [q, hasAudit, competitionsList, competitionKey, theme]);

  const visibleRecent = useMemo(() => (!q ? recent.slice(0, 5) : []), [q, recent]);

  const matchedTeams = useMemo(() => {
    if (!q) return teams.slice(0, 4);
    return teams
      .filter((t) => foldText(t.name).includes(q) || foldText(t.short).includes(q) || foldText(t.abbr).includes(q))
      .slice(0, 5);
  }, [teams, q]);

  const matchedPlayers = useMemo(() => {
    if (!q) return players.filter((p) => p.isCurrentSeason).slice(0, 5);
    const terms = q.split(/\s+/).filter(Boolean);
    return players
      .filter((p) => {
        // Match team name ONLY for players active in the current season so past-season players
        // never appear when searching a club name.
        const hay = p.isCurrentSeason
          ? foldText(`${p.name} ${p.teamName || ''}`)
          : foldText(p.name);
        return terms.every((term) => hay.includes(term));
      })
      .sort((a, b) => {
        if (a.isCurrentSeason !== b.isCurrentSeason) return a.isCurrentSeason ? -1 : 1;
        const aStarts = foldText(a.name).startsWith(q) ? 0 : 1;
        const bStarts = foldText(b.name).startsWith(q) ? 0 : 1;
        return aStarts - bStarts;
      })
      .slice(0, 8);
  }, [players, q]);

  const items = useMemo(() => {
    const combined = [];
    visibleRecent.forEach((entry) => combined.push({ type: 'recent', entry }));
    matchedTeams.forEach((team) => combined.push({ type: 'team', team }));
    matchedPlayers.forEach((player) => combined.push({ type: 'player', player }));
    quickActions.forEach((action) => combined.push({ type: 'action', action }));
    return combined;
  }, [visibleRecent, matchedTeams, matchedPlayers, quickActions]);

  const safeIndex = Math.min(selectedIndex, Math.max(0, items.length - 1));

  useEffect(() => {
    if (!listRef.current) return;
    const activeEl = listRef.current.querySelector(`[data-index="${safeIndex}"]`);
    if (activeEl) activeEl.scrollIntoView({ block: 'nearest' });
  }, [safeIndex]);

  const selectItem = (item) => {
    if (!item) return;
    if (item.type === 'recent') {
      const { entry } = item;
      if (entry.type === 'team') onSelectTeam(entry.id);
      else if (entry.type === 'player') onSelectPlayer(entry.id, { name: entry.label, teamName: entry.subtitle });
      else if (entry.type === 'match') onSelectMatch?.({ match_id: Number(entry.id) });
    } else if (item.type === 'team') {
      onSelectTeam(item.team.id);
    } else if (item.type === 'player') {
      onSelectPlayer(item.player.id, { name: item.player.name, teamName: item.player.teamName });
    } else if (item.type === 'action') {
      const { action } = item;
      if (action.kind === 'tab') onNavigateTab?.(action.tab);
      else if (action.kind === 'competition') onSelectCompetition?.(action.competitionKey);
      else if (action.kind === 'theme') onToggleTheme?.();
    }
    onClose();
  };

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (items.length > 0 ? (prev + 1) % items.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (items.length > 0 ? (prev - 1 + items.length) % items.length : 0));
    } else if (e.key === 'Enter' && items[safeIndex]) {
      e.preventDefault();
      selectItem(items[safeIndex]);
    }
  };

  const recentOffset = 0;
  const teamOffset = visibleRecent.length;
  const playerOffset = teamOffset + matchedTeams.length;
  const actionOffset = playerOffset + matchedPlayers.length;

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-label="Hızlı arama"
      className="modal-dialog w-full max-w-xl"
    >
      <div className="flex min-h-0 max-h-[inherit] flex-col overflow-hidden rounded-md border border-border bg-background-primary text-text-primary shadow-md" onKeyDown={handleKeyDown}>
        <div className="flex items-center gap-3 px-4 py-3 border-b border-border-light">
          <Search className="w-4 h-4 text-text-tertiary shrink-0" strokeWidth={1.5} aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            placeholder={`${competitionName}: takım, oyuncu veya komut ara`}
            className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-muted outline-none"
          />
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setSelectedIndex(0);
                inputRef.current?.focus();
              }}
              className="p-1 text-text-tertiary hover:text-text-primary rounded transition-colors cursor-pointer"
              aria-label="Aramayı temizle"
            >
              <X className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
            </button>
          )}
          <kbd className="hidden sm:inline-block rounded-sm border border-border bg-background-tertiary px-1.5 py-0.5 text-xs tabular-nums text-text-muted">
            ESC
          </kbd>
        </div>

        <div ref={listRef} className="min-h-0 overflow-y-auto p-2 space-y-3">
          {items.length === 0 ? (
            <EmptyState
              compact
              bordered={false}
              icon={SearchX}
              title="Sonuç yok"
              description="Eşleşen takım, oyuncu veya komut bulunamadı."
            />
          ) : (
            <>
              {visibleRecent.length > 0 && (
                <section>
                  <div className="flex items-center justify-between px-2.5 py-1">
                    <p className="text-xs font-medium text-text-tertiary">Son bakılanlar</p>
                    <button
                      type="button"
                      onClick={() => {
                        clearRecentHistory();
                        setRecent([]);
                      }}
                      className="cursor-pointer text-xs text-text-muted hover:text-text-primary transition-colors"
                    >
                      Temizle
                    </button>
                  </div>
                  <div className="space-y-0.5">
                    {visibleRecent.map((entry, i) => {
                      const idx = recentOffset + i;
                      const active = idx === safeIndex;
                      const typeLabel = entry.type === 'team' ? 'Kulüp' : entry.type === 'player' ? 'Oyuncu' : 'Maç';
                      return (
                        <button
                          key={`${entry.type}-${entry.id}`}
                          type="button"
                          data-index={idx}
                          onMouseEnter={() => setSelectedIndex(idx)}
                          onClick={() => selectItem({ type: 'recent', entry })}
                          className={`w-full flex items-center justify-between gap-3 px-2.5 py-2 rounded text-left text-sm transition-colors cursor-pointer ${
                            active ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-primary hover:bg-background-tertiary'
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <Clock className="w-4 h-4 text-text-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />
                            <span className="font-medium truncate">{entry.label}</span>
                          </div>
                          <span className="text-xs text-text-muted shrink-0">
                            {entry.subtitle && entry.subtitle !== typeLabel ? `${entry.subtitle} · ${typeLabel}` : typeLabel}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}

              {matchedTeams.length > 0 && (
                <section>
                  <p className="px-2.5 py-1 text-xs font-medium text-text-tertiary">Takımlar</p>
                  <div className="space-y-0.5">
                    {matchedTeams.map((team, i) => {
                      const idx = teamOffset + i;
                      const active = idx === safeIndex;
                      return (
                        <button
                          key={team.id}
                          type="button"
                          data-index={idx}
                          onMouseEnter={() => setSelectedIndex(idx)}
                          onClick={() => selectItem({ type: 'team', team })}
                          className={`w-full flex items-center justify-between gap-3 px-2.5 py-2 rounded text-left text-sm transition-colors cursor-pointer ${
                            active ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-primary hover:bg-background-tertiary'
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <img
                              src={team.badge}
                              alt=""
                              className="w-6 h-6 object-contain shrink-0"
                              onError={handleTeamBadgeError}
                            />
                            <span className="font-medium truncate">{team.name}</span>
                          </div>
                          <span className="inline-flex items-center gap-1 text-xs text-text-muted shrink-0">
                            <Shield className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
                            <span>Kulüp</span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}

              {matchedPlayers.length > 0 && (
                <section>
                  <p className="px-2.5 py-1 text-xs font-medium text-text-tertiary">Oyuncular</p>
                  <div className="space-y-0.5">
                    {matchedPlayers.map((player, i) => {
                      const idx = playerOffset + i;
                      const active = idx === safeIndex;
                      const team = player.teamId ? getTeam(player.teamId, player.teamName) : null;
                      return (
                        <button
                          key={player.id}
                          type="button"
                          data-index={idx}
                          onMouseEnter={() => setSelectedIndex(idx)}
                          onClick={() => selectItem({ type: 'player', player })}
                          className={`w-full flex items-center justify-between gap-3 px-2.5 py-2 rounded text-left text-sm transition-colors cursor-pointer ${
                            active ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-primary hover:bg-background-tertiary'
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <PlayerAvatar player={player} size="sm" shape="circle" className="w-7 h-7" />
                            <div className="min-w-0">
                              <p className="font-medium truncate">{player.name}</p>
                              <p className="text-xs text-text-secondary truncate">
                                {[player.isCurrentSeason ? player.teamName : 'Eski sezon', player.position].filter(Boolean).join(' · ')}
                              </p>
                            </div>
                          </div>
                          {team?.badge && (
                            <img
                              src={team.badge}
                              alt=""
                              className="w-5 h-5 object-contain shrink-0"
                              onError={handleTeamBadgeError}
                            />
                          )}
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}

              {quickActions.length > 0 && (
                <section>
                  <p className="px-2.5 py-1 text-xs font-medium text-text-tertiary">Hızlı komutlar</p>
                  <div className="space-y-0.5">
                    {quickActions.map((action, i) => {
                      const idx = actionOffset + i;
                      const active = idx === safeIndex;
                      const ActionIcon = action.kind === 'theme'
                        ? (theme === 'dark' ? Sun : Moon)
                        : action.kind === 'competition'
                          ? Trophy
                          : ArrowRight;
                      return (
                        <button
                          key={action.id}
                          type="button"
                          data-index={idx}
                          onMouseEnter={() => setSelectedIndex(idx)}
                          onClick={() => selectItem({ type: 'action', action })}
                          className={`w-full flex items-center justify-between gap-3 px-2.5 py-2 rounded text-left text-sm transition-colors cursor-pointer ${
                            active ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-primary hover:bg-background-tertiary'
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <ActionIcon className="w-4 h-4 text-text-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />
                            <span className="font-medium truncate">{action.label}</span>
                          </div>
                          <span className="text-xs text-text-muted shrink-0">
                            {action.kind === 'competition' ? 'Turnuva' : action.kind === 'theme' ? 'Tema' : 'Sayfa'}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}
            </>
          )}
        </div>

        <div className="flex items-center justify-between px-4 py-2 border-t border-border-light text-xs text-text-tertiary">
          <span>Gezinmek için ok tuşları</span>
          <span className="inline-flex items-center gap-1">
            <CornerDownLeft className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
            <span>Seç</span>
          </span>
        </div>
      </div>
    </dialog>
  );
}
