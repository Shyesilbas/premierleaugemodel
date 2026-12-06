import { useEffect, useState } from 'react';
import { History } from 'lucide-react';
import { getTeam } from '../../data/teams';
import { getMatchHeadToHead } from '../../services/matchService';
import { formatSeasonLabel, formatShortDay } from '../../utils/dateFormatters';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';
import InlineError from '../common/InlineError';
import Skeleton from '../common/Skeleton';

function MeetingRow({ meeting }) {
  const home = getTeam(meeting.home_id, meeting.home_name);
  const away = getTeam(meeting.away_id, meeting.away_name);
  const homeWon = meeting.home_score > meeting.away_score;
  const awayWon = meeting.away_score > meeting.home_score;
  const nameClass = (won, lost) => (won ? 'font-semibold text-text-primary' : lost ? 'text-text-secondary' : 'text-text-primary');
  const day = formatShortDay(meeting.kickoff_label);

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-sm sm:flex-nowrap">
      <span className="w-full shrink-0 text-xs tabular-nums text-text-tertiary sm:w-28">
        {formatSeasonLabel(meeting.season)}{day ? `, ${day}` : ''}
      </span>
      <div className="grid min-w-0 flex-1 grid-cols-versus items-center gap-2 sm:gap-4">
        <div className="flex min-w-0 items-center justify-end gap-2 text-right">
          <span className={`truncate ${nameClass(homeWon, awayWon)}`}>{home.short || meeting.home_name}</span>
          <img src={home.badge} alt="" className="h-5 w-5 shrink-0 object-contain" onError={handleTeamBadgeError} />
        </div>
        <span className="min-w-12 text-center font-semibold tabular-nums text-text-primary">
          {meeting.home_score} - {meeting.away_score}
        </span>
        <div className="flex min-w-0 items-center gap-2">
          <img src={away.badge} alt="" className="h-5 w-5 shrink-0 object-contain" onError={handleTeamBadgeError} />
          <span className={`truncate ${nameClass(awayWon, homeWon)}`}>{away.short || meeting.away_name}</span>
        </div>
      </div>
    </li>
  );
}

/** Last (up to five) meetings of the two teams before this match, with a win / draw / goal summary. */
export default function MatchHeadToHeadTab({ matchId, homeTeam, awayTeam }) {
  const [result, setResult] = useState(null);
  const [reloadSeq, setReloadSeq] = useState(0);

  useEffect(() => {
    if (matchId == null) return undefined;
    let cancelled = false;
    getMatchHeadToHead(matchId)
      .then((data) => { if (!cancelled) setResult({ key: `${matchId}-${reloadSeq}`, data, error: false }); })
      .catch(() => { if (!cancelled) setResult({ key: `${matchId}-${reloadSeq}`, data: null, error: true }); });
    return () => { cancelled = true; };
  }, [matchId, reloadSeq]);

  const current = result?.key === `${matchId}-${reloadSeq}` ? result : null;

  if (!current) {
    return (
      <Card padding="none" aria-busy="true" aria-label="Karşılaşma geçmişi yükleniyor">
        <div className="space-y-3 p-4">
          <Skeleton className="h-5 w-1/2" />
          {[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-8 w-full" />)}
        </div>
      </Card>
    );
  }

  if (current.error) {
    return <InlineError title="Karşılaşma geçmişi yüklenemedi" message="Bu maç için önceki karşılaşmalar alınamadı." onRetry={() => setReloadSeq((s) => s + 1)} />;
  }

  const meetings = current.data?.meetings || [];
  if (!meetings.length) {
    return (
      <EmptyState
        icon={History}
        title="Önceki karşılaşma yok"
        description={`${homeTeam.name} ile ${awayTeam.name} bu turnuvada kayıtlı verilerde bu maçtan önce hiç karşılaşmamış.`}
      />
    );
  }

  const s = current.data.summary || {};
  const summaryItems = [
    { id: 'home', label: homeTeam.short || homeTeam.name, value: s.home_wins, suffix: 'galibiyet', tone: s.home_wins > s.away_wins ? 'text-accent-teal' : 'text-text-primary' },
    { id: 'draw', label: 'Beraberlik', value: s.draws, tone: 'text-text-primary' },
    { id: 'away', label: awayTeam.short || awayTeam.name, value: s.away_wins, suffix: 'galibiyet', tone: s.away_wins > s.home_wins ? 'text-accent-teal' : 'text-text-primary' },
  ];

  return (
    <Card padding="none">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-border-light px-4 py-3">
        <h2 className="text-sm font-semibold text-text-primary">
          {meetings.length === 5 ? 'Son 5 karşılaşma' : `Son ${meetings.length} karşılaşma (kayıtlı olanların tümü)`}
        </h2>
        <span className="text-sm tabular-nums text-text-tertiary">Goller {s.home_goals} - {s.away_goals}</span>
      </div>
      <dl className="grid grid-cols-3 divide-x divide-border-light border-b border-border-light">
        {summaryItems.map((item) => (
          <div key={item.id} className="flex flex-col-reverse px-4 py-3 text-center">
            <dt className="truncate text-sm text-text-tertiary">{item.suffix ? `${item.label} ${item.suffix}` : item.label}</dt>
            <dd className={`text-xl font-semibold tabular-nums ${item.tone}`}>{item.value ?? 0}</dd>
          </div>
        ))}
      </dl>
      <ul className="divide-y divide-border-light">
        {meetings.map((meeting) => <MeetingRow key={meeting.match_id} meeting={meeting} />)}
      </ul>
    </Card>
  );
}
