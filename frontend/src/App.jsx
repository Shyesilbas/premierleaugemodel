import React, { Suspense, lazy, useEffect, useState } from 'react';
import { Search, Trophy } from 'lucide-react';
import Sidebar, { MobileNav } from './components/Sidebar';
import CommandPalette from './components/common/CommandPalette';
import CompetitionSelector from './components/common/CompetitionSelector';
import ErrorBoundary from './components/common/ErrorBoundary';
import Skeleton from './components/common/Skeleton';
import ThemeToggle from './components/common/ThemeToggle';
import { CompetitionProvider } from './context/CompetitionContext';
import { useCompetition } from './context/competitionState';
import { ThemeProvider } from './context/ThemeContext';
import { getTeam } from './data/teams';
import { pushRecentHistory } from './utils/recentHistory';
import { navigateTo, parseUrlRoute } from './utils/router';

const FixturesTab = lazy(() => import('./components/FixturesTab'));
const TeamProfilesTab = lazy(() => import('./components/TeamProfilesTab'));
const PlayerProfilesTab = lazy(() => import('./components/PlayerProfilesTab'));
const PlayerCompareTab = lazy(() => import('./components/PlayerCompareTab'));
const RefereesTab = lazy(() => import('./components/RefereesTab'));
const MatchDetailPage = lazy(() => import('./components/MatchDetailPage'));
const ModelAuditTab = lazy(() => import('./components/ModelAuditTab'));
const StatsTab = lazy(() => import('./components/StatsTab'));
const FavoritesTab = lazy(() => import('./components/FavoritesTab'));

function RouteSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="İçerik yükleniyor">
      <div className="flex items-center justify-between gap-4">
        <Skeleton className="h-9 w-56" />
        <Skeleton className="h-9 w-36" />
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
      <Skeleton className="h-96 w-full" />
    </div>
  );
}

function AppInner() {
  const initialRoute = parseUrlRoute();
  const [activeTab, setActiveTab] = useState(() => initialRoute.tab || 'fixtures');
  const [selectedSeason, setSelectedSeason] = useState('2026_27');
  const [selectedTeamId, setSelectedTeamId] = useState(() => initialRoute.team || 1);
  const [selectedPlayerId, setSelectedPlayerId] = useState(() => initialRoute.playerId);
  const [comparePlayers, setComparePlayers] = useState(() => ({
    p1: initialRoute.compareP1,
    p2: initialRoute.compareP2,
  }));
  const [selectedMatch, setSelectedMatch] = useState(() => (
    initialRoute.matchId ? { match_id: Number(initialRoute.matchId) } : null
  ));
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem('pl-sidebar-collapsed') === 'true';
    } catch {
      return false;
    }
  });
  const [currentGameweek, setCurrentGameweek] = useState(1);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [matchReturn, setMatchReturn] = useState(null);

  const { activeCompetition, hasAudit } = useCompetition();
  // The audit tab belongs to competitions whose model has an audit page (Premier League only).
  const visibleTab = !hasAudit && activeTab === 'audit' ? 'fixtures' : activeTab;

  const handleSetSidebarCollapsed = (next) => {
    setSidebarCollapsed(next);
    try {
      localStorage.setItem('pl-sidebar-collapsed', String(next));
    } catch {}
  };

  useEffect(() => {
    const syncFromUrl = () => {
      const route = parseUrlRoute();
      setActiveTab(route.tab || 'fixtures');
      if (route.team) setSelectedTeamId(route.team);
      setSelectedPlayerId(route.playerId || null);
      if (route.compareP1 || route.compareP2) {
        setComparePlayers({ p1: route.compareP1, p2: route.compareP2 });
      }
      if (route.matchId) {
        setSelectedMatch((prev) => (
          prev && String(prev.match_id) === String(route.matchId)
            ? prev
            : { match_id: Number(route.matchId) }
        ));
      } else {
        setSelectedMatch(null);
      }
    };
    window.addEventListener('popstate', syncFromUrl);
    return () => window.removeEventListener('popstate', syncFromUrl);
  }, []);

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleSelectMatch = (match, gw = null) => {
    if (match) {
      const returnTab = visibleTab || 'fixtures';
      const returnLabels = {
        fixtures: 'Fikstür',
        teams: 'Takım profili',
        players: selectedPlayerId ? 'Oyuncu profili' : 'Oyuncular',
        'player-compare': 'Karşılaştırma',
        favorites: 'Takip listesi',
        stats: 'İstatistikler',
        referees: 'Hakemler',
        audit: 'Model denetimi',
      };
      setMatchReturn({
        tab: returnTab,
        label: returnLabels[returnTab] || 'Fikstür',
        team: returnTab === 'teams' ? selectedTeamId : null,
        playerId: returnTab === 'players' ? selectedPlayerId : null,
      });
      const home = match.home_name || (match.home_id ? getTeam(match.home_id)?.short : null);
      const away = match.away_name || (match.away_id ? getTeam(match.away_id)?.short : null);
      if (home && away) {
        pushRecentHistory({
          type: 'match',
          id: match.match_id,
          label: `${home} - ${away}`,
          subtitle: match.home_score != null && match.away_score != null ? `${match.home_score}-${match.away_score}` : (match.kickoff_label || 'Maç'),
        });
      }
    }
    setSelectedMatch(match);
    if (gw) setCurrentGameweek(gw);
    if (match) {
      navigateTo({ tab: 'fixtures', matchId: String(match.match_id) });
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleBackFromMatch = () => {
    const target = matchReturn || { tab: 'fixtures' };
    setSelectedMatch(null);
    setMatchReturn(null);
    setActiveTab(target.tab || 'fixtures');
    if (target.tab === 'teams' && target.team) {
      navigateTo({ tab: 'teams', team: target.team, matchId: null });
    } else if (target.tab === 'players' && target.playerId) {
      navigateTo({ tab: 'players', playerId: target.playerId, matchId: null });
    } else {
      navigateTo({ tab: target.tab || 'fixtures', matchId: null });
    }
  };

  const handleTabChange = (tab) => {
    setSelectedMatch(null);
    setMatchReturn(null);
    if (tab === 'players') {
      setSelectedPlayerId(null);
    }
    setActiveTab(tab);
    navigateTo({ tab, matchId: null, ...(tab === 'players' ? { playerId: null } : {}) });
  };

  const handleSelectTeamGlobal = (teamId) => {
    const id = Number(teamId);
    const t = getTeam(id);
    if (t?.name) {
      pushRecentHistory({ type: 'team', id, label: t.name, subtitle: 'Kulüp' });
    }
    setSelectedMatch(null);
    setMatchReturn(null);
    setSelectedTeamId(id);
    setActiveTab('teams');
    navigateTo({ tab: 'teams', team: id });
  };

  const handleSelectPlayerGlobal = (playerId, meta = null) => {
    setSelectedMatch(null);
    setMatchReturn(null);
    if (playerId == null) {
      setSelectedPlayerId(null);
      setActiveTab('players');
      navigateTo({ tab: 'players', playerId: null });
      return;
    }
    if (meta?.name) {
      pushRecentHistory({
        type: 'player',
        id: String(playerId),
        label: meta.name,
        subtitle: meta.teamName || 'Oyuncu',
      });
    }
    setSelectedPlayerId(String(playerId));
    setActiveTab('players');
    navigateTo({ tab: 'players', playerId: String(playerId) });
  };

  const handleClearPlayer = () => {
    handleSelectPlayerGlobal(null);
  };

  const handleComparePlayer = (playerId) => {
    setSelectedMatch(null);
    setComparePlayers({ p1: String(playerId), p2: null });
    setActiveTab('player-compare');
    navigateTo({ tab: 'player-compare', compareP1: String(playerId), compareP2: null });
  };

  return (
    <div className="min-h-screen bg-background-page text-text-primary">
      <a
        href="#main-content"
        className="visually-hidden focus:fixed focus:left-3 focus:top-3 focus:z-tooltip focus:rounded focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-text-inverse"
      >
        Ana içeriğe atla
      </a>

      <div className="flex min-h-screen">
        <Sidebar
          activeTab={visibleTab}
          setActiveTab={handleTabChange}
          collapsed={sidebarCollapsed}
          setCollapsed={handleSetSidebarCollapsed}
        />

        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-header flex items-center justify-between gap-2 border-b border-border-light bg-background-primary px-4 py-2.5 lg:px-8">
            <div className="flex shrink-0 items-center gap-2 lg:hidden">
              <div className="flex h-7 w-7 items-center justify-center rounded bg-primary text-text-inverse">
                <Trophy size={16} strokeWidth={1.5} aria-hidden="true" />
              </div>
              <span className="hidden whitespace-nowrap text-sm font-semibold text-text-primary sm:inline">Football Intel</span>
            </div>

            {/* Global search trigger (Cmd+K) */}
            <div className="min-w-0 max-w-md flex-1">
              <button
                type="button"
                onClick={() => setPaletteOpen(true)}
                aria-label="Hızlı arama (Cmd+K)"
                // lint-design-allow-fill: the search trigger looks like an input on purpose
                className="flex h-9 w-full min-w-0 cursor-pointer items-center justify-between gap-2 rounded border border-border bg-background-secondary px-3 text-sm text-text-muted transition-colors duration-150 hover:border-card-border-hover hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
              >
                <span className="flex min-w-0 items-center gap-2">
                  <Search size={16} strokeWidth={1.5} className="shrink-0" aria-hidden="true" />
                  <span className="truncate">{activeCompetition.shortName}: takım veya oyuncu ara</span>
                </span>
                <kbd className="hidden items-center gap-0.5 rounded border border-border bg-background-tertiary px-1.5 py-0.5 text-xs text-text-secondary sm:inline-flex">
                  Cmd+K
                </kbd>
              </button>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              <CompetitionSelector />
              <ThemeToggle />
            </div>
          </header>

          <MobileNav activeTab={visibleTab} setActiveTab={handleTabChange} />

          <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-7xl space-y-6 px-4 py-8 outline-none sm:px-6 lg:px-8">
          <ErrorBoundary key={selectedMatch ? `match-${selectedMatch.match_id}` : visibleTab}>
            <Suspense fallback={<RouteSkeleton />}>
              {selectedMatch ? (
                <MatchDetailPage
                  match={selectedMatch}
                  onBack={handleBackFromMatch}
                  backLabel={matchReturn?.label || 'Fikstür'}
                  onSelectTeam={handleSelectTeamGlobal}
                  onSelectPlayer={handleSelectPlayerGlobal}
                  currentGameweek={currentGameweek}
                  selectedSeason={selectedSeason}
                />
              ) : (
                <>
                  {visibleTab === 'fixtures' && (
                    <FixturesTab
                      selectedSeason={selectedSeason}
                      setSelectedSeason={setSelectedSeason}
                      onSelectMatch={handleSelectMatch}
                      onSelectTeam={handleSelectTeamGlobal}
                    />
                  )}

                  {visibleTab === 'teams' && (
                    <TeamProfilesTab
                      selectedSeason={selectedSeason}
                      setSelectedSeason={setSelectedSeason}
                      onSelectMatch={handleSelectMatch}
                      onSelectPlayer={handleSelectPlayerGlobal}
                      selectedTeamId={selectedTeamId}
                      onSelectTeam={setSelectedTeamId}
                    />
                  )}

                  {visibleTab === 'players' && (
                    <PlayerProfilesTab
                      key={`players-${selectedPlayerId || 'default'}`}
                      selectedSeason={selectedSeason}
                      setSelectedSeason={setSelectedSeason}
                      onSelectMatch={handleSelectMatch}
                      onSelectTeam={handleSelectTeamGlobal}
                      initialPlayerId={selectedPlayerId}
                      onSelectPlayer={handleSelectPlayerGlobal}
                      onBackToDiscovery={handleClearPlayer}
                      onComparePlayer={handleComparePlayer}
                    />
                  )}

                  {visibleTab === 'player-compare' && (
                    <PlayerCompareTab
                      selectedSeason={selectedSeason}
                      setSelectedSeason={setSelectedSeason}
                      initialP1Id={comparePlayers.p1}
                      initialP2Id={comparePlayers.p2}
                      onSelectPlayerProfile={handleSelectPlayerGlobal}
                    />
                  )}

                  {visibleTab === 'referees' && (
                    <RefereesTab
                      selectedSeason={selectedSeason}
                      onSelectMatch={handleSelectMatch}
                    />
                  )}

                  {visibleTab === 'stats' && (
                    <StatsTab
                      selectedSeason={selectedSeason}
                      setSelectedSeason={setSelectedSeason}
                      onSelectMatch={handleSelectMatch}
                      onSelectTeam={handleSelectTeamGlobal}
                      onSelectPlayer={handleSelectPlayerGlobal}
                    />
                  )}

                  {visibleTab === 'audit' && (
                    <ModelAuditTab
                      selectedSeason={selectedSeason}
                      onSelectMatch={handleSelectMatch}
                    />
                  )}

                  {visibleTab === 'favorites' && (
                    <FavoritesTab
                      selectedSeason={selectedSeason}
                      setSelectedSeason={setSelectedSeason}
                      onSelectTeam={handleSelectTeamGlobal}
                      onSelectPlayer={handleSelectPlayerGlobal}
                      onSelectMatch={handleSelectMatch}
                      onComparePlayer={handleComparePlayer}
                      onNavigateTab={handleTabChange}
                    />
                  )}
                </>
              )}
            </Suspense>
          </ErrorBoundary>
          </main>
        </div>
      </div>

      <CommandPalette
        isOpen={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSelectTeam={handleSelectTeamGlobal}
        onSelectPlayer={handleSelectPlayerGlobal}
        onSelectMatch={handleSelectMatch}
        onNavigateTab={handleTabChange}
      />
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <CompetitionProvider>
        <AppInner />
      </CompetitionProvider>
    </ThemeProvider>
  );
}
