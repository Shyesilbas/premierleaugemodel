import FixturesGameweeksView from './fixtures/FixturesGameweeksView';
import FixturesStandingsView, { GroupStandingsPanel } from './fixtures/FixturesStandingsView';
import { formatSeasonLabel } from '../utils/dateFormatters';
import React, { useState, useEffect, useMemo } from 'react';
import { 
  Search, 
  Calendar, 
  ChevronRight, 
  ChevronLeft,
  Trophy,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  List,
  LayoutGrid,
  ChevronDown,
  GitBranch,
  Star,
  X,
  CalendarX,
} from 'lucide-react';
import { useFavorites } from '../utils/favorites';
import EmptyState from './common/EmptyState';
import KnockoutBracket from './fixtures/KnockoutBracket';
import { Button } from './common/Button';
import { Input } from './common/Input';
import { Select } from './common/Select';
import { SegmentedControl, Tabs } from './common/Tabs';
import { clearAllCaches, syncDataVersion } from '../utils/teamProfileCache';
import { invalidateApiCache } from '../services/apiClient';
import {
  getGroupedFixtures,
  getKnockoutBracket,
  getMatchBatchRefreshStatus,
  getPendingMatches,
  getSeasonSyncStatus,
  getSingleMatchRefreshStatus,
  getStandings,
  startMatchBatchRefresh,
  startSeasonSync,
  startSingleMatchRefresh,
} from '../services/competitionService';
import { getTeamManagers } from '../services/teamService';
import { useCompetition } from '../context/competitionState';
import { STATIC_DATA } from '../utils/staticData';

// The opening phase is a 36-team league (2024/25 on) or eight groups of four (until 2023/24).
const isFirstPhase = stage => stage === 'league' || stage === 'group';

export default function FixturesTab({ selectedSeason, setSelectedSeason, onSelectMatch, onSelectTeam }) {
  const { competitionKey, isCup, activeCompetition } = useCompetition();
  const [fixturesResult, setFixturesResult] = useState({ key: '', data: null });
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const { teams: favTeams } = useFavorites();
  const [gwSelection, setGwSelection] = useState({ key: '', value: null });
  const [groupSelection, setGroupSelection] = useState({ key: '', value: null });
  const [stageSelection, setStageSelection] = useState({ key: '', value: null });
  const [staffResult, setStaffResult] = useState({ key: '', data: {} });
  const [syncStatus, setSyncStatus] = useState('idle');
  const [syncMessage, setSyncMessage] = useState('');
  const [syncMatches, setSyncMatches] = useState([]);
  const [isSyncMenuOpen, setIsSyncMenuOpen] = useState(false);
  const [dataRefreshVersion, setDataRefreshVersion] = useState(0);
  const [pendingResult, setPendingResult] = useState({ key: '', ids: [] });
  const [refreshingMatchId, setRefreshingMatchId] = useState(null);
  const [batchStatus, setBatchStatus] = useState({
    status: 'idle',
    completed: 0,
    total: 0,
    message: '',
  });

  // Display Mode: 'list' (Kompakt Liste) | 'cards' (Detaylı Kartlar)
  const [displayMode, setDisplayMode] = useState(() => {
    try {
      return localStorage.getItem('fixtures_display_mode') || 'list';
    } catch {
      return 'list';
    }
  });

  const handleDisplayModeChange = (mode) => {
    setDisplayMode(mode);
    try {
      localStorage.setItem('fixtures_display_mode', mode);
    } catch {}
  };

  // Standings & Bracket View State
  const [viewState, setViewState] = useState({ competition: competitionKey, view: 'fixtures' });
  const [bracketResult, setBracketResult] = useState({ key: '', data: null, error: false });
  const [bracketReload, setBracketReload] = useState(0);
  const [standingsResult, setStandingsResult] = useState({ key: '', standings: [], groups: [] });
  const [standingsType, setStandingsType] = useState('all');

  const rawView = viewState.competition === competitionKey ? viewState.view : 'fixtures';
  const activeView = !isCup && rawView === 'bracket' ? 'fixtures' : rawView;
  const setActiveView = (view) => setViewState({ competition: competitionKey, view });

  const seasonParam = selectedSeason || '2026_27';
  const fixturesKey = `${seasonParam}:${competitionKey}:${dataRefreshVersion}`;
  const bracketKey = `${seasonParam}:${competitionKey}:${bracketReload}:${dataRefreshVersion}`;

  const data = (fixturesResult.key === fixturesKey ? fixturesResult.data : null) || {
    gameweeks: [],
    total_matches: 0,
    current_gameweek: 1,
  };
  const loading = Boolean(fixturesResult.key !== fixturesKey);
  const currentGameweek = data?.current_gameweek || (data?.gameweeks?.length ? data.gameweeks[0].gameweek : 1);

  const dataGameweeks = data.gameweeks;
  const defaultStage = useMemo(() => {
    if (!isCup) return 'all';
    const current = (dataGameweeks || []).find(gw => Number(gw.gameweek) === Number(currentGameweek));
    return current?.stage || 'league';
  }, [isCup, dataGameweeks, currentGameweek]);
  const defaultGameweek = !isCup || isFirstPhase(defaultStage) ? String(currentGameweek) : 'all';

  const selectedStage = stageSelection.key === fixturesKey && stageSelection.value !== null
    ? stageSelection.value
    : defaultStage;
  const setSelectedStage = (value) => setStageSelection({ key: fixturesKey, value });

  const selectedGameweek = gwSelection.key === fixturesKey && gwSelection.value !== null
    ? gwSelection.value
    : defaultGameweek;
  const setSelectedGameweek = (value) => setGwSelection({ key: fixturesKey, value });

  const selectedGroup = groupSelection.key === fixturesKey && groupSelection.value !== null
    ? groupSelection.value
    : 'all';
  const setSelectedGroup = (value) => setGroupSelection({ key: fixturesKey, value });

  useEffect(() => {
    if (activeView !== 'bracket' || !isCup) return undefined;
    let cancelled = false;
    getKnockoutBracket(seasonParam, competitionKey)
      .then(result => {
        if (!cancelled) setBracketResult({ key: bracketKey, data: result, error: false });
      })
      .catch(() => {
        if (!cancelled) setBracketResult({ key: bracketKey, data: null, error: true });
      });
    return () => { cancelled = true; };
  }, [activeView, competitionKey, isCup, seasonParam, bracketKey]);

  const bracketSettled = bracketResult.key === bracketKey;
  const bracket = bracketSettled ? bracketResult.data : null;
  const bracketLoading = activeView === 'bracket' && isCup && !bracketSettled;
  const bracketError = bracketSettled && bracketResult.error;

  useEffect(() => {
    let cancelled = false;
    getGroupedFixtures(seasonParam, competitionKey)
      .then(resData => {
        if (cancelled) return;
        const normalized = resData || { gameweeks: [], total_matches: 0 };
        setFixturesResult({ key: fixturesKey, data: normalized });
      })
      .catch(err => {
        console.error('Error fetching grouped fixtures:', err);
        if (!cancelled) setFixturesResult({ key: fixturesKey, data: { gameweeks: [], total_matches: 0, current_gameweek: 1 } });
      });
    return () => { cancelled = true; };
  }, [seasonParam, competitionKey, fixturesKey]);

  useEffect(() => {
    let cancelled = false;
    getPendingMatches(seasonParam, competitionKey)
      .then(resData => {
        if (!cancelled) {
          setPendingResult({ key: fixturesKey, ids: resData?.pending_match_ids || [] });
        }
      })
      .catch(() => {
        if (!cancelled) setPendingResult({ key: fixturesKey, ids: [] });
      });
    return () => { cancelled = true; };
  }, [seasonParam, competitionKey, fixturesKey]);

  const pendingMatchIds = useMemo(
    () => new Set((pendingResult.key === fixturesKey ? pendingResult.ids : []).map((id) => Number(id))),
    [pendingResult, fixturesKey],
  );

  const teamManagers = staffResult.key === fixturesKey ? staffResult.data : {};

  useEffect(() => {
    let cancelled = false;
    getTeamManagers(seasonParam, competitionKey)
      .then(resData => {
        if (cancelled) return;
        setStaffResult({ key: fixturesKey, data: resData.managers || {} });
      })
      .catch(err => {
        console.error('Error fetching team managers:', err);
        if (!cancelled) setStaffResult({ key: fixturesKey, data: {} });
      });
    return () => { cancelled = true; };
  }, [seasonParam, competitionKey, fixturesKey]);

  const standingsData = useMemo(
    () => (standingsResult.key === fixturesKey ? standingsResult.standings : []),
    [standingsResult, fixturesKey],
  );
  const standingsGroups = useMemo(
    () => (standingsResult.key === fixturesKey ? standingsResult.groups : []),
    [standingsResult, fixturesKey],
  );
  const loadingStandings = Boolean(standingsResult.key !== fixturesKey);

  // Fetch Standings data on season change (ETag revalidated via loadApiFresh)
  useEffect(() => {
    let cancelled = false;
    getStandings(seasonParam, competitionKey)
      .then(resData => {
        if (cancelled) return;
        setStandingsResult({
          key: fixturesKey,
          standings: resData?.standings || [],
          groups: resData?.groups || [],
        });
      })
      .catch(err => {
        console.error('Error fetching standings:', err);
        if (!cancelled) setStandingsResult({ key: fixturesKey, standings: [], groups: [] });
      });
    return () => { cancelled = true; };
  }, [seasonParam, competitionKey, fixturesKey]);

  useEffect(() => {
    if (syncStatus !== 'running') return undefined;
    let cancelled = false;
    let timer;
    const pollStatus = async () => {
      try {
        const job = await getSeasonSyncStatus();
        if (cancelled) return;
        if (job.status === 'completed') {
          // A run can finish with part of the data still missing (e.g. UEFA has not published a match's statistics yet): show it as a warning.
          setSyncStatus(job.warnings?.length ? 'warning' : 'completed');
          setSyncMessage(job.message || 'Veriler güncellendi.');
          setSyncMatches(job.matches || []);
          clearAllCaches();
          await syncDataVersion();
          setDataRefreshVersion(version => version + 1);
          return;
        }
        if (job.status === 'failed') {
          setSyncStatus('failed');
          setSyncMessage(job.message || 'Veri güncellemesi tamamlanamadı.');
          if (job.matches?.length) {
            setSyncMatches(job.matches);
            clearAllCaches();
            await syncDataVersion();
            setDataRefreshVersion(version => version + 1);
          }
          return;
        }
        timer = setTimeout(pollStatus, 2000);
      } catch (error) {
        if (cancelled) return;
        setSyncStatus('failed');
        setSyncMessage(error.message || 'Güncelleme durumu alınamadı.');
      }
    };
    pollStatus();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [syncStatus]);

  const triggerSeasonSync = async (kind = 'matches') => {
    setSyncMatches([]);
    setSyncStatus('starting');
    setSyncMessage('Başlandı...');
    try {
      const season = selectedSeason && selectedSeason !== 'all' ? selectedSeason : '2026_27';
      const job = await startSeasonSync(season, kind, competitionKey);
      setSyncStatus(job.status === 'completed' ? 'completed' : 'running');
      setSyncMessage(job.message || (job.already_running ? 'Başka bir güncelleme devam ediyor...' : 'Başlandı...'));
    } catch (error) {
      setSyncStatus('failed');
      setSyncMessage(error.message || 'Güncelleme başlatılamadı.');
    }
  };

  useEffect(() => {
    if (batchStatus.status !== 'running') return undefined;
    let cancelled = false;
    let timer;
    const pollBatch = async () => {
      try {
        const job = await getMatchBatchRefreshStatus();
        if (cancelled) return;
        setBatchStatus({
          status: job.status || 'idle',
          completed: Number(job.completed || 0),
          total: Number(job.total || 0),
          message: job.message || '',
        });
        if (job.status === 'completed' || job.status === 'failed') {
          if (job.matches?.length) setSyncMatches(job.matches);
          setSyncStatus(job.status);
          setSyncMessage(job.message || '');
          clearAllCaches();
          invalidateApiCache();
          await syncDataVersion();
          setDataRefreshVersion((v) => v + 1);
          return;
        }
        timer = setTimeout(pollBatch, 1000);
      } catch (err) {
        if (!cancelled) {
          setBatchStatus((prev) => ({ ...prev, status: 'failed', message: err?.message || 'Güncelleme durumu alınamadı.' }));
        }
      }
    };
    timer = setTimeout(pollBatch, 500);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [batchStatus.status]);

  const handleBatchPendingRefresh = async () => {
    if (batchStatus.status === 'running' || pendingMatchIds.size === 0) return;
    setSyncMatches([]);
    setSyncStatus('idle');
    setSyncMessage('');
    try {
      const job = await startMatchBatchRefresh(seasonParam, competitionKey, [...pendingMatchIds]);
      setBatchStatus({
        status: job.status || 'running',
        completed: Number(job.completed || 0),
        total: Number(job.total || pendingMatchIds.size),
        message: job.message || 'Eksik maçlar getiriliyor...',
      });
    } catch (err) {
      setSyncStatus('failed');
      setSyncMessage(err?.message || 'Eksik maçlar yenilenemedi.');
    }
  };

  const handleSingleMatchRefresh = async (matchId) => {
    if (!matchId || refreshingMatchId) return;
    setRefreshingMatchId(matchId);
    try {
      await startSingleMatchRefresh(matchId, seasonParam, competitionKey);
      for (let i = 0; i < 30; i += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 900));
        const st = await getSingleMatchRefreshStatus(matchId);
        if (st.status === 'completed' || st.status === 'failed' || st.status === 'idle') {
          if (st.message) {
            setSyncStatus(st.status === 'failed' ? 'failed' : 'completed');
            setSyncMessage(st.message);
          }
          break;
        }
      }
      clearAllCaches();
      invalidateApiCache();
      await syncDataVersion();
      setDataRefreshVersion((v) => v + 1);
    } catch (err) {
      setSyncStatus('failed');
      setSyncMessage(err?.message || 'Maç yenilenemedi.');
    } finally {
      setRefreshingMatchId(null);
    }
  };

  // Sorted standings based on overall/home/away
  const displayedStandings = useMemo(() => {
    if (!standingsData.length) return [];
    if (standingsType === 'all') return standingsData;

    return [...standingsData].sort((a, b) => {
      if ((a.group || '') !== (b.group || '')) return String(a.group || '').localeCompare(String(b.group || ''));
      const aData = a[standingsType] || a;
      const bData = b[standingsType] || b;
      if (bData.points !== aData.points) return bData.points - aData.points;
      if (bData.gd !== aData.gd) return bData.gd - aData.gd;
      return bData.gf - aData.gf;
    });
  }, [standingsData, standingsType]);

  const teamForms = useMemo(() => new Map(
    standingsData.map(team => [Number(team.id), team.form || []])
  ), [standingsData]);

  const allGwNumbers = (data.gameweeks || []).map(g => g.gameweek);
  // Cups always use the league phase + knockout navigation, even before the knockout rounds exist.
  const hasStages = isCup;
  const availableStages = useMemo(
    () => new Set((data.gameweeks || []).map(gw => gw.stage || 'league')),
    [data.gameweeks]
  );
  const firstPhase = availableStages.has('group') ? 'group' : 'league';
  const groupLetters = useMemo(() => {
    const letters = new Set();
    (data.gameweeks || []).forEach(gw => (gw.days || []).forEach(day => (day.matches || []).forEach(m => { if (m.group) letters.add(m.group); })));
    return [...letters].sort();
  }, [data.gameweeks]);
  // Short labels; stages that do not exist are hidden once the season is over, shown dimmed while it is still running.
  const seasonInProgress = useMemo(
    () => (data.gameweeks || []).some(gw => (gw.days || []).some(day => (day.matches || []).some(m => m.status !== 'COMPLETED'))),
    [data.gameweeks]
  );
  const stageOptions = [
    { id: firstPhase, label: firstPhase === 'group' ? 'Grup aşaması' : 'Lig aşaması' },
    { id: 'playoff', label: 'Play-off' },
    { id: 'r16', label: 'Son 16' },
    { id: 'qf', label: 'Çeyrek final' },
    { id: 'sf', label: 'Yarı final' },
    { id: 'final', label: 'Final' },
    { id: 'all', label: 'Tüm turlar' },
  ].filter(st => st.id === 'all' || availableStages.has(st.id) || seasonInProgress);
  // The group stage always shows exactly one group; fall back to the first when none (or an unknown one) is picked.
  const activeGroup = selectedStage === 'group' && groupLetters.length
    ? (groupLetters.includes(selectedGroup) ? selectedGroup : groupLetters[0])
    : 'all';
  const leagueWeekCount = useMemo(() => {
    const weeks = (data.gameweeks || []).filter(gw => isFirstPhase(gw.stage || 'league')).map(gw => gw.gameweek);
    return weeks.length ? Math.max(...weeks) : 8;
  }, [data.gameweeks]);

  // Filter gameweeks and matches based on search, selectedGameweek, and selectedStage
  const filteredGameweeks = useMemo(() => {
    if (!data.gameweeks) return [];

    let list = data.gameweeks;

    if (hasStages) {
      if (isFirstPhase(selectedStage)) {
        list = list.filter(gw => isFirstPhase(gw.stage));
        if (selectedGameweek !== 'all') {
          list = list.filter(gw => String(gw.gameweek) === String(selectedGameweek));
        }
      } else if (selectedStage !== 'all') {
        list = list.filter(gw => gw.stage === selectedStage);
      }
    } else {
      if (selectedGameweek !== 'all') {
        list = list.filter(gw => String(gw.gameweek) === String(selectedGameweek));
      }
    }

    if (activeGroup !== 'all') {
      list = list
        .map(gw => ({ ...gw, days: (gw.days || []).map(day => ({ ...day, matches: (day.matches || []).filter(m => m.group === activeGroup) })).filter(day => day.matches.length) }))
        .filter(gw => gw.days.length);
    }

    const favSet = favoritesOnly && favTeams.length > 0 ? new Set(favTeams) : null;
    const q = search.trim().toLowerCase();

    if (!q && statusFilter === 'all' && !favSet) return list;

    return list
      .map(gwObj => {
        const filteredDays = (gwObj.days || [])
          .map(dayObj => {
            const matchedMatches = (dayObj.matches || []).filter(m => {
              if (statusFilter === 'completed' && m.status !== 'COMPLETED') return false;
              if (statusFilter === 'upcoming' && m.status === 'COMPLETED') return false;
              if (favSet && !favSet.has(String(m.home_id)) && !favSet.has(String(m.away_id))) return false;
              if (!q) return true;
              return (
                (m.home_name && m.home_name.toLowerCase().includes(q)) ||
                (m.away_name && m.away_name.toLowerCase().includes(q)) ||
                (m.ground_name && m.ground_name.toLowerCase().includes(q))
              );
            });
            return { ...dayObj, matches: matchedMatches };
          })
          .filter(dayObj => dayObj.matches.length > 0);

        return { ...gwObj, days: filteredDays };
      })
      .filter(gwObj => gwObj.days.length > 0);
  }, [data.gameweeks, selectedGameweek, selectedStage, activeGroup, search, statusFilter, favoritesOnly, favTeams, hasStages]);

  const matchesById = useMemo(() => {
    const byId = new Map();
    (data.gameweeks || []).forEach(gw => (gw.days || []).forEach(day => (day.matches || []).forEach(m => byId.set(Number(m.match_id), m))));
    return byId;
  }, [data.gameweeks]);

  const handleMatchClick = (match) => {
    const homeManager = teamManagers[String(match.home_id)];
    const awayManager = teamManagers[String(match.away_id)];
    onSelectMatch?.({ ...match, home_manager: homeManager || null, away_manager: awayManager || null }, currentGameweek);
  };

  const busySync = syncStatus === 'starting' || syncStatus === 'running';
  const maxGw = allGwNumbers.length ? Math.max(...allGwNumbers) : 38;
  const viewItems = [
    { id: 'fixtures', label: 'Fikstür', icon: Calendar },
    { id: 'table', label: 'Puan tablosu', icon: Trophy },
    ...(isCup ? [{ id: 'bracket', label: 'Turnuva ağacı', icon: GitBranch }] : []),
  ];
  // Cups step through the opening phase only; knockout rounds are picked by stage.
  const maxWeek = hasStages ? leagueWeekCount : maxGw;
  const weekOptions = hasStages
    ? Array.from({ length: leagueWeekCount }, (_, i) => i + 1)
    : (data.gameweeks || []).map(gwObj => Number(gwObj.gameweek));
  const stepGameweek = (delta) => {
    const currentNum = selectedGameweek === 'all' ? Number(currentGameweek || 1) : Number(selectedGameweek);
    setSelectedGameweek(String(Math.min(maxWeek, Math.max(1, currentNum + delta))));
  };

  // Keyboard Left/Right navigation between gameweeks when viewing fixtures
  useEffect(() => {
    if (activeView !== 'fixtures' || (hasStages && !isFirstPhase(selectedStage))) return undefined;
    const onKeyDown = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = e.target?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target?.isContentEditable) return;
      if (document.querySelector('dialog[open]')) return;
      if (e.key === 'ArrowLeft') {
        const currentNum = selectedGameweek === 'all' ? Number(currentGameweek || 1) : Number(selectedGameweek);
        if (currentNum > 1) {
          e.preventDefault();
          setGwSelection({ key: fixturesKey, value: String(currentNum - 1) });
        }
      } else if (e.key === 'ArrowRight') {
        const currentNum = selectedGameweek === 'all' ? Number(currentGameweek || 1) : Number(selectedGameweek);
        if (currentNum < maxWeek) {
          e.preventDefault();
          setGwSelection({ key: fixturesKey, value: String(currentNum + 1) });
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [activeView, hasStages, selectedStage, selectedGameweek, currentGameweek, maxWeek, fixturesKey]);

  const showStatusLine = (batchStatus.status === 'running' && batchStatus.total > 0) || syncMessage;
  const dismissStatus = () => {
    setSyncMessage('');
    setSyncMatches([]);
  };
  const weekSelect = (
    <div className="flex w-full items-center gap-0.5 sm:w-auto">
      <Button
        variant="ghost"
        size="sm"
        onClick={() => stepGameweek(-1)}
        disabled={selectedGameweek !== 'all' && Number(selectedGameweek) <= 1}
        aria-label="Önceki hafta"
        leftIcon={<ChevronLeft size={16} strokeWidth={1.5} aria-hidden="true" />}
      />
      <Select
        value={selectedGameweek}
        onChange={(event) => setSelectedGameweek(event.target.value)}
        aria-label="Hafta seç"
        containerClassName="min-w-0 flex-1 sm:w-40 sm:flex-none"
      >
        <option value="all">Tüm haftalar</option>
        {weekOptions.map(week => (
          <option key={week} value={String(week)}>
            Hafta {week}{Number(currentGameweek) === week ? ' (güncel)' : ''}
          </option>
        ))}
      </Select>
      <Button
        variant="ghost"
        size="sm"
        onClick={() => stepGameweek(1)}
        disabled={selectedGameweek !== 'all' && Number(selectedGameweek) >= maxWeek}
        aria-label="Sonraki hafta"
        leftIcon={<ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />}
      />
      {String(selectedGameweek) !== String(currentGameweek) && currentGameweek && Number(currentGameweek) <= maxWeek && (
        <Button variant="ghost" size="sm" onClick={() => setSelectedGameweek(String(currentGameweek))} title="Güncel haftaya dön">
          Güncel hafta
        </Button>
      )}
    </div>
  );

  return (
    <div className="space-y-5">
      <h1 className="sr-only">Fikstür</h1>
      <div className="space-y-3">
        {/* One row: view tabs on the left, season and data controls on the right (no page title row). */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="min-w-0 flex-1">
            <Tabs items={viewItems} activeKey={activeView} onChange={setActiveView} ariaLabel="Fikstür görünümü" />
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <>
              <Select
                aria-label="Sezon seç"
                value={selectedSeason}
                onChange={(event) => setSelectedSeason(event.target.value)}
                containerClassName="w-32"
                options={(competitionKey === 'premier_league'
                  ? ['2026_27', '2025_26', '2024_25', '2023_24', '2022_23', '2021_22', '2020_21', '2019_20']
                  : ['2026_27', '2025_26', '2024_25', '2023_24', '2022_23']
                ).map(season => ({ value: season, label: formatSeasonLabel(season) }))}
              />

              {!STATIC_DATA && (pendingMatchIds.size > 0 || batchStatus.status === 'running') && (
                <Button
                  variant="secondary"
                  onClick={handleBatchPendingRefresh}
                  disabled={batchStatus.status === 'running'}
                  title="Saati geçmiş veya verisi eksik maçları hemen çek"
                  leftIcon={<RefreshCw size={14} strokeWidth={1.5} className={batchStatus.status === 'running' ? 'animate-spin' : ''} aria-hidden="true" />}
                >
                  <span className="tabular-nums">
                    {batchStatus.status === 'running'
                      ? `${batchStatus.completed}/${batchStatus.total}`
                      : `Eksik veri (${pendingMatchIds.size})`}
                  </span>
                </Button>
              )}

              {!STATIC_DATA && <div className="relative">
                <Button
                  variant="secondary"
                  onClick={() => setIsSyncMenuOpen(open => !open)}
                  disabled={busySync}
                  aria-expanded={isSyncMenuOpen}
                  leftIcon={<RefreshCw size={14} strokeWidth={1.5} className={busySync ? 'animate-spin' : ''} aria-hidden="true" />}
                  rightIcon={<ChevronDown size={14} strokeWidth={1.5} className={`transition-transform ${isSyncMenuOpen ? 'rotate-180' : ''}`} aria-hidden="true" />}
                >
                  {busySync ? 'Eşitleniyor' : 'Veri güncelle'}
                </Button>
                {isSyncMenuOpen && (
                  <>
                    <div className="fixed inset-0 z-dropdown" onClick={() => setIsSyncMenuOpen(false)} />
                    <div className="absolute right-0 top-full z-dropdown mt-1.5 w-72 rounded border border-border bg-background-primary p-1 shadow-md">
                      {[
                        { kind: 'referees', label: 'Hakemler', hint: 'Atanan hakemleri çek' },
                        { kind: 'lineups', label: 'Kadrolar', hint: 'Önümüzdeki 2 saatteki maçların resmi kadroları' },
                        { kind: 'matches', label: 'Maç verisi', hint: `${activeCompetition.name}: sonuçlar, istatistikler, kadrolar` },
                      ].filter(({ kind }) => activeCompetition.syncKinds.includes(kind)).map(({ kind, label, hint }) => (
                        <button
                          key={kind}
                          type="button"
                          onClick={() => { setIsSyncMenuOpen(false); triggerSeasonSync(kind); }}
                          className="block w-full cursor-pointer rounded-sm px-3 py-2 text-left transition-colors hover:bg-background-tertiary"
                        >
                          <span className="block text-sm font-medium text-text-primary">{label}</span>
                          <span className="block text-xs text-text-tertiary">{hint}</span>
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </div>}
            </>
          </div>
        </div>

        {showStatusLine && (
          <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            {batchStatus.status === 'running' && batchStatus.total > 0 ? (
              <>
                <RefreshCw size={14} strokeWidth={1.5} className="animate-spin text-accent-teal" aria-hidden="true" />
                <span className="text-text-secondary">{batchStatus.message || 'Maç verileri güncelleniyor'}</span>
                <span className="h-1.5 w-24 overflow-hidden rounded-full bg-background-tertiary" aria-hidden="true">
                  <span
                    className="block h-full rounded-full bg-accent-teal transition-all duration-300"
                    style={{ width: `${Math.min(100, Math.round((batchStatus.completed / batchStatus.total) * 100))}%` }}
                  />
                </span>
                <span className="tabular-nums text-text-tertiary">{batchStatus.completed}/{batchStatus.total}</span>
              </>
            ) : (
              <>
                {syncStatus === 'completed' && <CheckCircle2 size={14} strokeWidth={1.5} className="text-status-success-text" aria-hidden="true" />}
                {syncStatus === 'failed' && <AlertCircle size={14} strokeWidth={1.5} className="text-status-error-text" aria-hidden="true" />}
                {syncStatus === 'warning' && <AlertTriangle size={14} strokeWidth={1.5} className="text-status-warning-text" aria-hidden="true" />}
                <span className={syncStatus === 'failed' ? 'text-status-error-text' : syncStatus === 'warning' ? 'text-status-warning-text' : syncStatus === 'completed' ? 'text-status-success-text' : 'text-text-tertiary'}>
                  {syncMessage}
                </span>
                {syncMatches.length > 0 && (
                  <span className="min-w-0 truncate text-text-tertiary" title={syncMatches.join(', ')}>
                    {syncMatches.slice(0, 3).join(', ')}{syncMatches.length > 3 ? ` ve ${syncMatches.length - 3} maç daha` : ''}
                  </span>
                )}
                {!busySync && (
                  <button
                    type="button"
                    onClick={dismissStatus}
                    aria-label="Bildirimi kapat"
                    className="cursor-pointer rounded-sm p-0.5 text-text-tertiary transition-colors hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                  >
                    <X size={14} strokeWidth={1.5} aria-hidden="true" />
                  </button>
                )}
              </>
            )}
          </div>
        )}

        {activeView === 'fixtures' && (
          <div className="flex flex-wrap items-center gap-2">
            {hasStages && (
              <Select
                value={selectedStage}
                onChange={(event) => {
                  const id = event.target.value;
                  setSelectedStage(id);
                  setSelectedGroup('all');
                  setSelectedGameweek(isFirstPhase(id) ? String(Math.min(currentGameweek || 1, leagueWeekCount)) : 'all');
                }}
                aria-label="Aşama"
                containerClassName="w-44"
              >
                {stageOptions.map(st => {
                  const unavailable = st.id !== 'all' && !availableStages.has(st.id);
                  return (
                    <option key={st.id} value={st.id} disabled={unavailable}>
                      {st.label}{unavailable ? ' (belli değil)' : ''}
                    </option>
                  );
                })}
              </Select>
            )}

            {(!hasStages || isFirstPhase(selectedStage)) && weekSelect}

            {selectedStage === 'group' && groupLetters.length > 0 && (
              <SegmentedControl
                ariaLabel="Grup filtresi"
                value={activeGroup}
                onChange={setSelectedGroup}
                items={groupLetters.map(letter => ({ id: letter, label: letter }))}
              />
            )}

            <div className="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
              {favTeams.length > 0 && (
                <button
                  type="button"
                  onClick={() => setFavoritesOnly((prev) => !prev)}
                  aria-pressed={favoritesOnly}
                  title="Sadece takip ettiğim takımların maçları"
                  className={`inline-flex h-9 cursor-pointer items-center gap-1.5 rounded border px-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
                    favoritesOnly
                      ? 'border-accent-teal bg-accent-teal-50 text-accent-teal-800'
                      : 'border-border bg-background-primary text-text-secondary hover:border-card-border-hover hover:text-text-primary'
                  }`}
                >
                  <Star className={`h-3.5 w-3.5 ${favoritesOnly ? 'fill-current' : ''}`} strokeWidth={1.5} aria-hidden="true" />
                  <span>Takip ({favTeams.length})</span>
                </button>
              )}
              {seasonInProgress && (
                <Select
                  aria-label="Maç durumu filtresi"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  containerClassName="min-w-0 flex-1 sm:w-36 sm:flex-none"
                  options={[
                    { value: 'all', label: 'Tüm maçlar' },
                    { value: 'upcoming', label: 'Oynanmamış' },
                    { value: 'completed', label: 'Tamamlanan' },
                  ]}
                />
              )}
              <Input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Takım veya stadyum ara"
                aria-label="Takım veya stadyum ara"
                containerClassName="order-last w-full sm:order-none sm:w-52"
                leftIcon={<Search size={14} strokeWidth={1.5} aria-hidden="true" />}
              />
              <SegmentedControl
                ariaLabel="Görünüm yoğunluğu"
                value={displayMode}
                onChange={handleDisplayModeChange}
                items={[
                  { id: 'list', label: <span className="hidden sm:inline">Liste</span>, icon: List, ariaLabel: 'Kompakt liste', title: 'Kompakt liste' },
                  { id: 'cards', label: <span className="hidden sm:inline">Kart</span>, icon: LayoutGrid, ariaLabel: 'Detaylı kartlar', title: 'Detaylı kartlar' },
                ]}
              />
            </div>
          </div>
        )}
      </div>

      {/* Conditional View: Puan Tablosu vs Fikstür */}
      {!loading && !data.total_matches ? (
        <EmptyState
          icon={CalendarX}
          title="Maç verisi yok"
          description="Bu turnuva ve sezon için henüz doğrulanmış maç verisi yok."
        />
      ) : activeView === 'bracket' ? (
        <KnockoutBracket
          bracket={bracket}
          loading={bracketLoading}
          error={bracketError}
          onRetry={() => setBracketReload(key => key + 1)}
          matchesById={matchesById}
          onSelectMatch={handleMatchClick}
          onSelectTeam={onSelectTeam}
        />
      ) : activeView === 'table' ? (
        <FixturesStandingsView
          displayedStandings={displayedStandings}
          groups={standingsGroups}
          standingsType={standingsType}
          setStandingsType={setStandingsType}
          loadingStandings={loadingStandings}
          onSelectTeam={onSelectTeam}
        />
      ) : (
        <FixturesGameweeksView
          loading={loading}
          filteredGameweeks={filteredGameweeks}
          displayMode={displayMode}
          currentGameweek={currentGameweek}
          teamManagers={teamManagers}
          teamForms={teamForms}
          pendingMatchIds={pendingMatchIds}
          refreshingMatchId={refreshingMatchId}
          onRefreshMatch={STATIC_DATA ? undefined : handleSingleMatchRefresh}
          onMatchClick={handleMatchClick}
          onSelectTeam={onSelectTeam}
        />
      )}

      {/* Table of the selected group, under its fixtures */}
      {activeView === 'fixtures' && activeGroup !== 'all' && (
        <GroupStandingsPanel
          group={activeGroup}
          rows={standingsData.filter(team => team.group === activeGroup)}
          loading={loadingStandings}
          onSelectTeam={onSelectTeam}
        />
      )}


    </div>
  );
}
