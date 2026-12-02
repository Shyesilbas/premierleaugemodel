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
  List,
  LayoutGrid,
  ChevronDown,
  GitBranch
} from 'lucide-react';
import EmptyState from './common/EmptyState';
import KnockoutBracket from './fixtures/KnockoutBracket';
import { CalendarX } from 'lucide-react';
import { Button } from './common/Button';
import { Card } from './common/Card';
import { Input } from './common/Input';
import { Select } from './common/Select';
import PageHeader from './common/PageHeader';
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

// The opening phase is a 36-team league (2024/25 on) or eight groups of four (until 2023/24).
const isFirstPhase = stage => stage === 'league' || stage === 'group';

function FilterRow({ label, children }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
      <span className="shrink-0 text-sm font-medium text-text-secondary sm:w-16">{label}</span>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export default function FixturesTab({ selectedSeason, setSelectedSeason, onSelectMatch, onSelectTeam }) {
  const { competitionKey, isCup, activeCompetition } = useCompetition();
  const [fixturesResult, setFixturesResult] = useState({ key: '', data: null });
  const [search, setSearch] = useState('');
  const [gwSelection, setGwSelection] = useState({ key: '', value: null });
  const [groupSelection, setGroupSelection] = useState({ key: '', value: null });
  const [stageSelection, setStageSelection] = useState({ key: '', value: null });
  const [isGameweekMenuOpen, setIsGameweekMenuOpen] = useState(false);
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
          setSyncStatus('completed');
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

    if (!search.trim()) return list;
    const q = search.toLowerCase();

    return list
      .map(gwObj => {
        const filteredDays = (gwObj.days || [])
          .map(dayObj => {
            const matchedMatches = (dayObj.matches || []).filter(m => 
              (m.home_name && m.home_name.toLowerCase().includes(q)) ||
              (m.away_name && m.away_name.toLowerCase().includes(q)) ||
              (m.ground_name && m.ground_name.toLowerCase().includes(q))
            );
            return { ...dayObj, matches: matchedMatches };
          })
          .filter(dayObj => dayObj.matches.length > 0);

        return { ...gwObj, days: filteredDays };
      })
      .filter(gwObj => gwObj.days.length > 0);
  }, [data.gameweeks, selectedGameweek, selectedStage, activeGroup, search, hasStages]);

  const activeGwObj = useMemo(() => {
    if (!data.gameweeks || selectedGameweek === 'all') return null;
    return data.gameweeks.find(g => String(g.gameweek) === String(selectedGameweek));
  }, [data.gameweeks, selectedGameweek]);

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
  const stepGameweek = (delta) => {
    const currentNum = selectedGameweek === 'all' ? currentGameweek : Number(selectedGameweek);
    setSelectedGameweek(String(Math.min(maxGw, Math.max(1, currentNum + delta))));
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Fikstür"
        subtitle={`${activeCompetition.name} · ${formatSeasonLabel(selectedSeason, '/')} sezonu maçları, sonuçlar ve puan durumu.`}
        actions={
          <>
            <Select
              aria-label="Sezon seç"
              value={selectedSeason}
              onChange={(event) => setSelectedSeason(event.target.value)}
              containerClassName="w-32"
              options={['2026_27', '2025_26', '2024_25', '2023_24', '2022_23'].map(season => ({ value: season, label: formatSeasonLabel(season) }))}
            />

            {(pendingMatchIds.size > 0 || batchStatus.status === 'running') && (
              <Button
                variant="secondary"
                onClick={handleBatchPendingRefresh}
                disabled={batchStatus.status === 'running'}
                title="Saati geçmiş veya verisi eksik maçları hemen çek"
                leftIcon={<RefreshCw size={14} strokeWidth={1.5} className={batchStatus.status === 'running' ? 'animate-spin' : ''} aria-hidden="true" />}
              >
                <span className="tabular-nums">
                  {batchStatus.status === 'running'
                    ? `${batchStatus.completed}/${batchStatus.total} yenileniyor`
                    : `Eksik maç verisi (${pendingMatchIds.size})`}
                </span>
              </Button>
            )}

            <div className="relative">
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
            </div>
          </>
        }
      />

      {(batchStatus.status === 'running' && batchStatus.total > 0) || syncMessage || (syncMatches.length > 0 && (syncStatus === 'completed' || syncStatus === 'failed')) ? (
        <Card padding="sm" className="space-y-2">
          {batchStatus.status === 'running' && batchStatus.total > 0 && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-sm text-text-secondary tabular-nums">
                <span>{batchStatus.message || 'Maç verileri güncelleniyor'}</span>
                <span>{batchStatus.completed} / {batchStatus.total}</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-background-tertiary">
                <div
                  className="h-full rounded-full bg-accent-teal transition-all duration-300"
                  style={{ width: `${Math.min(100, Math.round((batchStatus.completed / batchStatus.total) * 100))}%` }}
                />
              </div>
            </div>
          )}
          {syncMessage && (
            <p className={`flex items-center gap-1.5 text-sm ${syncStatus === 'failed' ? 'text-status-error-text' : syncStatus === 'completed' ? 'text-status-success-text' : 'text-text-tertiary'}`}>
              {syncStatus === 'completed' && <CheckCircle2 size={14} strokeWidth={1.5} aria-hidden="true" />}
              {syncStatus === 'failed' && <AlertCircle size={14} strokeWidth={1.5} aria-hidden="true" />}
              <span>{syncMessage}</span>
            </p>
          )}
          {syncMatches.length > 0 && (syncStatus === 'completed' || syncStatus === 'failed') && (
            <ul className="space-y-0.5 text-sm text-text-secondary">
              {syncMatches.map(name => (
                <li key={name} className="flex items-center gap-2">
                  <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-text-muted" aria-hidden="true" />
                  {name}
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      {/* Toolbar: view switch, week stepper, search and display mode */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <Tabs variant="segmented" items={viewItems} activeKey={activeView} onChange={setActiveView} ariaLabel="Görünüm" />

          {!hasStages && activeView === 'fixtures' && (
            <div className="flex items-center gap-1 rounded border border-border bg-background-primary p-0.5">
              <button
                type="button"
                onClick={() => stepGameweek(-1)}
                disabled={selectedGameweek !== 'all' && Number(selectedGameweek) <= 1}
                className="cursor-pointer rounded-sm p-1.5 text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Önceki hafta"
              >
                <ChevronLeft size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>

              <div className="relative">
                <button
                  type="button"
                  onClick={() => setIsGameweekMenuOpen(open => !open)}
                  aria-expanded={isGameweekMenuOpen}
                  className="flex cursor-pointer items-center gap-1.5 rounded-sm px-2 py-1 text-sm font-medium tabular-nums text-text-primary transition-colors hover:bg-background-tertiary"
                >
                  <span>{activeGwObj?.title || (selectedGameweek === 'all' ? 'Tüm haftalar' : `Hafta ${selectedGameweek}`)}</span>
                  {String(selectedGameweek) === String(currentGameweek) && (
                    <span className="h-1.5 w-1.5 rounded-full bg-status-success" aria-label="Güncel hafta" />
                  )}
                  <ChevronDown size={14} strokeWidth={1.5} className={`text-text-muted transition-transform ${isGameweekMenuOpen ? 'rotate-180' : ''}`} aria-hidden="true" />
                </button>

                {isGameweekMenuOpen && (
                  <>
                    <div className="fixed inset-0 z-dropdown" onClick={() => setIsGameweekMenuOpen(false)} />
                    <div className="absolute left-0 top-full z-dropdown mt-1.5 max-h-72 w-56 overflow-y-auto rounded border border-border bg-background-primary p-1 shadow-md">
                      <button
                        type="button"
                        onClick={() => { setSelectedGameweek('all'); setIsGameweekMenuOpen(false); }}
                        className={`w-full cursor-pointer rounded-sm px-2.5 py-1.5 text-left text-sm font-medium transition-colors ${
                          selectedGameweek === 'all' ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-secondary hover:bg-background-tertiary hover:text-text-primary'
                        }`}
                      >
                        Tüm haftalar
                      </button>
                      {(data.gameweeks || []).map(gwObj => {
                        const gw = gwObj.gameweek;
                        const isSelected = String(selectedGameweek) === String(gw);
                        const isCurrent = Number(gw) === Number(currentGameweek);
                        return (
                          <button
                            key={gw}
                            type="button"
                            onClick={() => { setSelectedGameweek(String(gw)); setIsGameweekMenuOpen(false); }}
                            className={`mt-0.5 flex w-full cursor-pointer items-center justify-between rounded-sm px-2.5 py-1.5 text-left text-sm font-medium tabular-nums transition-colors ${
                              isSelected ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-secondary hover:bg-background-tertiary hover:text-text-primary'
                            }`}
                          >
                            <span>{gwObj.title || `Hafta ${gw}`}</span>
                            {isCurrent && (
                              <span className="flex items-center gap-1.5 text-xs text-text-tertiary">
                                <span className="h-1.5 w-1.5 rounded-full bg-status-success" aria-hidden="true" />
                                Güncel
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </>
                )}
              </div>

              <button
                type="button"
                onClick={() => stepGameweek(1)}
                disabled={selectedGameweek !== 'all' && Number(selectedGameweek) >= maxGw}
                className="cursor-pointer rounded-sm p-1.5 text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Sonraki hafta"
              >
                <ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>
          )}

          {!hasStages && activeView === 'fixtures' && String(selectedGameweek) !== String(currentGameweek) && (
            <Button variant="ghost" size="sm" onClick={() => setSelectedGameweek(String(currentGameweek))} title="Güncel haftaya dön">
              <span className="tabular-nums">Hafta {currentGameweek}'e dön</span>
            </Button>
          )}

          {activeView === 'table' && !isCup && (
            <div className="flex flex-wrap items-center gap-3 text-sm text-text-tertiary">
              <span className="flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full bg-status-info" aria-hidden="true" />UCL (1-4)</span>
              <span className="flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full bg-status-warning" aria-hidden="true" />UEL (5)</span>
              <span className="flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full bg-status-error" aria-hidden="true" />Düşme (18-20)</span>
            </div>
          )}
        </div>

        {activeView === 'fixtures' && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="min-w-48 flex-1 sm:w-64 sm:flex-none">
              <Input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Takım veya stadyum ara"
                aria-label="Takım veya stadyum ara"
                leftIcon={<Search size={14} strokeWidth={1.5} aria-hidden="true" />}
              />
            </div>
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
        )}
      </div>

      {/* Phase filters for UEFA competitions: stage, then week, then group (each only when it applies) */}
      {hasStages && activeView === 'fixtures' && (
        <Card padding="sm" className="space-y-3">
          <FilterRow label="Aşama">
            <SegmentedControl
              ariaLabel="Aşama filtresi"
              value={selectedStage}
              onChange={(id) => {
                setSelectedStage(id);
                setSelectedGroup('all');
                setSelectedGameweek(isFirstPhase(id) ? String(Math.min(currentGameweek || 1, leagueWeekCount)) : 'all');
              }}
              items={stageOptions.map(st => {
                const unavailable = st.id !== 'all' && !availableStages.has(st.id);
                return { id: st.id, label: st.label, disabled: unavailable, title: unavailable ? 'Bu tur henüz belli değil' : undefined };
              })}
            />
          </FilterRow>

          {isFirstPhase(selectedStage) && (
            <FilterRow label="Hafta">
              <div className="flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setSelectedGameweek(String(Math.max(1, Number(selectedGameweek === 'all' ? currentGameweek : selectedGameweek) - 1)))}
                  disabled={selectedGameweek !== 'all' && Number(selectedGameweek) <= 1}
                  aria-label="Önceki hafta"
                  leftIcon={<ChevronLeft size={16} strokeWidth={1.5} aria-hidden="true" />}
                />
                <Select
                  value={selectedGameweek}
                  onChange={(event) => setSelectedGameweek(event.target.value)}
                  aria-label="Hafta seç"
                  containerClassName="w-44"
                >
                  <option value="all">Tüm haftalar</option>
                  {Array.from({ length: leagueWeekCount }, (_, i) => i + 1).map(week => (
                    <option key={week} value={String(week)}>
                      Hafta {week}{Number(currentGameweek) === week ? ' (güncel)' : ''}
                    </option>
                  ))}
                </Select>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setSelectedGameweek(String(Math.min(leagueWeekCount, Number(selectedGameweek === 'all' ? 0 : selectedGameweek) + 1)))}
                  disabled={selectedGameweek !== 'all' && Number(selectedGameweek) >= leagueWeekCount}
                  aria-label="Sonraki hafta"
                  leftIcon={<ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />}
                />
              </div>
            </FilterRow>
          )}

          {selectedStage === 'group' && groupLetters.length > 0 && (
            <FilterRow label="Grup">
              <SegmentedControl
                ariaLabel="Grup filtresi"
                value={activeGroup}
                onChange={setSelectedGroup}
                items={groupLetters.map(letter => ({ id: letter, label: letter }))}
              />
            </FilterRow>
          )}
        </Card>
      )}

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
          onRefreshMatch={handleSingleMatchRefresh}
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
