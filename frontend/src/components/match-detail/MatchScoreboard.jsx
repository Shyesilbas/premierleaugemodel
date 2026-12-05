import { ArrowLeft, RotateCw } from 'lucide-react';
import { formatKickoffTurkey, formatShortDay } from '../../utils/dateFormatters';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import TeamForm from '../TeamForm';

const formatXg = (value) => (value != null ? Number(value).toFixed(2) : '-');
const minuteValue = (minute) => {
  const [base, extra] = String(minute || '').replace(/'/g, '').split('+');
  return (parseInt(base, 10) || 0) + (parseInt(extra, 10) || 0) / 100;
};

/** Solid card glyph sized to sit in a text line (red cards in the header and the event list). */
function RedCardGlyph({ className = '' }) {
  return <span className={`inline-block h-3.5 w-2.5 shrink-0 rounded-sm bg-status-error ${className}`.trim()} aria-hidden="true" />;
}

const surname = (name) => {
  const parts = String(name || '').trim().split(/\s+/);
  return parts.length > 1 ? parts.slice(1).join(' ') : parts[0] || '';
};

/** Sent-off players under the team name ("[card] Barcola 60'"); a bare count when the timeline has no names. */
function RedCardLine({ events, count, teamName, isAway }) {
  if (!events.length && !count) return null;
  if (!events.length) {
    const label = `${teamName}: ${count} kırmızı kart`;
    return (
      <span className={`mt-1 flex items-center gap-0.5 ${isAway ? 'justify-end' : ''}`} role="img" aria-label={label} title={label}>
        {Array.from({ length: Math.min(count, 3) }, (_, i) => <RedCardGlyph key={i} />)}
      </span>
    );
  }
  return (
    <ul className={`mt-1 flex flex-wrap gap-x-3 gap-y-0.5 ${isAway ? 'justify-end' : ''}`} aria-label={`${teamName} kırmızı kartlar`}>
      {events.map((event, index) => (
        <li
          key={`${event.player_id || index}-${event.minute}`}
          className="flex items-center gap-1.5 text-sm text-text-secondary"
          title={`${event.player_name || 'Bilinmeyen oyuncu'}: kırmızı kart, ${event.minute}`}
        >
          <RedCardGlyph />
          <span className="truncate">{surname(event.player_name) || 'Bilinmeyen oyuncu'}</span>
          <span className="tabular-nums text-text-tertiary">{event.minute}</span>
        </li>
      ))}
    </ul>
  );
}

/** Goals counted for one team (scorer, assist, penalty or own goal by an opponent), in minute order. */
function TeamEventList({ goals, align }) {
  const items = goals.map((g) => ({ ...g, kind: 'goal' })).sort((a, b) => minuteValue(a.minute) - minuteValue(b.minute));
  if (!items.length) return <div />;
  const isAway = align === 'right';
  return (
    <ul className={`min-w-0 space-y-1 ${isAway ? 'text-right' : 'text-left'}`}>
      {items.map((item, index) => (
        <li
          key={`${item.kind}-${item.minute}-${item.player_id || index}`}
          className={`flex items-baseline gap-2 text-sm text-text-secondary ${isAway ? 'flex-row-reverse' : ''}`}
        >
          <span className="w-9 shrink-0 font-medium tabular-nums text-text-tertiary">{item.minute}</span>
          <span className="min-w-0">
            <span className={`inline-flex items-center gap-1.5 ${isAway ? 'flex-row-reverse' : ''}`}>
              <span className="font-medium text-text-primary">{item.player_name || 'Bilinmeyen oyuncu'}</span>
              {item.kind === 'goal' && item.is_penalty && <span className="text-text-tertiary">(P)</span>}
              {item.kind === 'goal' && item.is_own_goal && <span className="text-text-tertiary">(KK)</span>}
            </span>
            {item.kind === 'goal' && item.assist_name && !item.is_own_goal && (
              <span className="block text-text-tertiary">Asist: {item.assist_name}</span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

function TeamBlock({ team, teamId, manager, form, redCards, redCardEvents = [], side, onSelectTeam }) {
  const isAway = side === 'away';
  const canNavigate = Boolean(onSelectTeam && teamId != null);

  return (
    <div className={`flex flex-1 min-w-0 items-center gap-3 ${isAway ? 'flex-row-reverse text-right' : ''}`}>
      {canNavigate ? (
        <button
          type="button"
          onClick={() => onSelectTeam(teamId)}
          className="shrink-0 cursor-pointer rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
          aria-label={`${team.name} takım profilini aç`}
          title={`${team.name} takım profilini aç`}
        >
          <img
            src={team.badge}
            alt=""
            className="w-10 h-10 object-contain"
            onError={handleTeamBadgeError}
          />
        </button>
      ) : (
        <img
          src={team.badge}
          alt=""
          className="w-10 h-10 object-contain shrink-0"
          onError={handleTeamBadgeError}
        />
      )}
      <div className="min-w-0">
        <div className={`flex items-center gap-2 ${isAway ? 'justify-end' : ''}`}>
          {canNavigate ? (
            <button
              type="button"
              onClick={() => onSelectTeam(teamId)}
              className="min-w-0 cursor-pointer rounded text-left transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
              title={`${team.name} takım profilini aç`}
            >
              <h2 className="text-lg font-semibold leading-tight truncate text-current">
                <span className="sm:hidden">{team.short || team.name}</span>
                <span className="hidden sm:inline">{team.name}</span>
              </h2>
            </button>
          ) : (
            <h2 className="text-lg font-semibold text-text-primary leading-tight truncate">
              <span className="sm:hidden">{team.short || team.name}</span>
              <span className="hidden sm:inline">{team.name}</span>
            </h2>
          )}
        </div>
        <RedCardLine events={redCardEvents} count={redCards} teamName={team.name} isAway={isAway} />
        {manager && <p className="hidden truncate text-sm text-text-tertiary sm:block">{manager}</p>}
        {form.length > 0 && (
          <div className={`mt-1.5 flex items-center gap-2 ${isAway ? 'justify-end' : ''}`}>
            <span className="text-xs text-text-tertiary">Son {form.length}</span>
            <TeamForm
              results={form}
              label={`${team.name} maç öncesi son ${form.length} lig maçı: soldan eskiden yeniye`}
            />
          </div>
        )}
      </div>
    </div>
  );
}

export default function MatchScoreboard({ match, homeTeam, awayTeam, homeManager, awayManager, isCompleted, loading, meta, homeRedCards, awayRedCards, homeGoals, awayGoals, homeRedEvents = [], awayRedEvents = [], recentForm, onBack, backLabel = 'Fikstür', onRefresh, onSelectTeam }) {
  const homeXg = match.home_xg ?? meta.home_xg;
  const awayXg = match.away_xg ?? meta.away_xg;
  const hasXg = homeXg != null || awayXg != null;
  const halfTime = meta.halfTimeScore;
  const hasHalfTime = isCompleted && halfTime?.homeScore != null && halfTime?.awayScore != null;
  const hasEvents = isCompleted && homeGoals.length + awayGoals.length > 0;
  const kickoffRaw = match.kickoff_label || meta.kickoff_label || match.time_label || '';
  const kickoff = formatKickoffTurkey(kickoffRaw);
  const kickoffTime = kickoff.time;
  const kickoffDay = formatShortDay(kickoffRaw);

  const contextItems = [
    match.gameweek ? `${match.gameweek}. Hafta` : null,
    kickoff.day ? `${kickoff.day}${kickoff.time ? `, ${kickoff.time} TSİ` : ''}` : (kickoffRaw || null),
    match.ground_name || meta.ground || homeTeam.stadium,
    (match.referee_name || meta.referee) ? `Hakem: ${match.referee_name || meta.referee}` : null,
    meta.attendance ? `${Number(meta.attendance).toLocaleString()} seyirci` : null,
  ].filter(Boolean);

  return (
    <section className="rounded border border-border-light bg-background-primary shadow-sm" aria-label="Maç özeti">
      <h1 className="visually-hidden">{homeTeam.name} - {awayTeam.name}</h1>
      <div className="flex items-center justify-between gap-3 px-4 py-2 border-b border-border-light">
        <button
          type="button"
          onClick={onBack}
          className="-ml-2 inline-flex h-9 cursor-pointer items-center gap-2 rounded px-2 text-sm font-medium text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
        >
          <ArrowLeft className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          <span>{backLabel}</span>
        </button>

        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 text-sm text-text-tertiary">
            <span className={`h-1.5 w-1.5 rounded-full ${isCompleted ? 'bg-text-muted' : 'bg-status-success'}`} aria-hidden="true" />
            {isCompleted ? 'Tamamlandı' : 'Oynanmadı'}
          </span>
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              aria-label="Maç verilerini yenile"
              title="Maç verilerini yenile"
              className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus disabled:cursor-default disabled:opacity-50"
            >
              <RotateCw className={`w-4 h-4 ${loading ? 'animate-spin motion-reduce:animate-none' : ''}`} strokeWidth={1.5} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      <div className="px-4 py-5 sm:px-5">
        <div className="flex items-center justify-between gap-3">
          <TeamBlock
            team={homeTeam}
            teamId={match?.home_id}
            manager={homeManager}
            form={recentForm[String(match?.home_id)] || []}
            redCards={homeRedCards}
            redCardEvents={homeRedEvents}
            side="home"
            onSelectTeam={onSelectTeam}
          />

          <div className="flex flex-col items-center shrink-0 text-center min-w-20">
            {isCompleted ? (
              <span className="text-3xl font-semibold tabular-nums text-text-primary leading-none">
                {match.home_score} - {match.away_score}
              </span>
            ) : kickoffTime ? (
              <>
                <span className="text-2xl font-semibold tabular-nums leading-none text-text-primary">{kickoffTime}</span>
                <span className="mt-1 text-xs tabular-nums text-text-tertiary">{kickoffDay ? `${kickoffDay}, TSİ` : 'TSİ'}</span>
              </>
            ) : (
              <span className="text-xl font-medium leading-none text-text-tertiary">vs</span>
            )}
            {hasHalfTime && (
              <span className="mt-1.5 text-xs tabular-nums text-text-tertiary">
                İY {halfTime.homeScore} - {halfTime.awayScore}
              </span>
            )}
            {isCompleted && hasXg && (
              <span className="mt-0.5 text-xs tabular-nums text-text-tertiary">
                xG {formatXg(homeXg)} - {formatXg(awayXg)}
              </span>
            )}
          </div>

          <TeamBlock
            team={awayTeam}
            teamId={match?.away_id}
            manager={awayManager}
            form={recentForm[String(match?.away_id)] || []}
            redCards={awayRedCards}
            redCardEvents={awayRedEvents}
            side="away"
            onSelectTeam={onSelectTeam}
          />
        </div>

        {hasEvents && (
          <div className="mt-4 grid grid-cols-2 gap-4 border-t border-border-light pt-3">
            <TeamEventList goals={homeGoals} align="left" />
            <TeamEventList goals={awayGoals} align="right" />
          </div>
        )}
      </div>

      {contextItems.length > 0 && (
        <p className="flex flex-wrap gap-x-3 gap-y-1 border-t border-border-light px-4 py-2.5 text-sm text-text-tertiary sm:px-5">
          {contextItems.map((item, index) => (
            <span key={index} className="tabular-nums">{item}</span>
          ))}
        </p>
      )}
    </section>
  );
}
