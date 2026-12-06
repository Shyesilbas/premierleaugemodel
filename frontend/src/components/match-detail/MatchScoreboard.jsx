import { ArrowLeft, CalendarDays, MapPin, RotateCw, Users, Whistle } from 'lucide-react';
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

/** One team's goals (scorer, assist, penalty or own goal by an opponent) and red cards, in minute order. */
function TeamEventList({ goals, redCards, align }) {
  const items = [
    ...goals.map((g) => ({ ...g, kind: 'goal' })),
    ...redCards.map((r) => ({ ...r, kind: 'red' })),
  ].sort((a, b) => minuteValue(a.minute) - minuteValue(b.minute));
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
              {item.kind === 'red' && <RedCardGlyph className="self-center" />}
              <span className="font-medium text-text-primary">{item.player_name || 'Bilinmeyen oyuncu'}</span>
              {item.kind === 'goal' && item.is_penalty && <span className="text-text-tertiary">(P)</span>}
              {item.kind === 'goal' && item.is_own_goal && <span className="text-text-tertiary">(KK)</span>}
            </span>
            {item.kind === 'red' && <span className="block text-text-tertiary">Kırmızı kart</span>}
            {item.kind === 'goal' && item.assist_name && !item.is_own_goal && (
              <span className="block text-text-tertiary">Asist: {item.assist_name}</span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

function TeamBlock({ team, teamId, manager, form, side, onSelectTeam }) {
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

export default function MatchScoreboard({ match, homeTeam, awayTeam, homeManager, awayManager, isCompleted, loading, meta, homeGoals, awayGoals, homeRedEvents = [], awayRedEvents = [], recentForm, onBack, backLabel = 'Fikstür', onRefresh, onSelectTeam }) {
  const homeXg = match.home_xg ?? meta.home_xg;
  const awayXg = match.away_xg ?? meta.away_xg;
  const hasXg = homeXg != null || awayXg != null;
  const halfTime = meta.halfTimeScore;
  const hasHalfTime = isCompleted && halfTime?.homeScore != null && halfTime?.awayScore != null;
  const hasEvents = isCompleted
    && homeGoals.length + awayGoals.length + homeRedEvents.length + awayRedEvents.length > 0;
  const kickoffRaw = match.kickoff_label || meta.kickoff_label || match.time_label || '';
  const kickoff = formatKickoffTurkey(kickoffRaw);
  const kickoffTime = kickoff.time;
  const kickoffDay = formatShortDay(kickoffRaw);

  const kickoffText = kickoff.day ? `${kickoff.day}${kickoff.time ? `, ${kickoff.time} TSİ` : ''}` : (kickoffRaw || null);
  const referee = match.referee_name || meta.referee;
  const contextItems = [
    kickoffText && {
      key: 'kickoff',
      icon: CalendarDays,
      label: 'Tarih',
      text: (match.gameweek || meta.gameweek) ? `${match.gameweek || meta.gameweek}. hafta · ${kickoffText}` : kickoffText,
    },
    (match.ground_name || meta.ground || homeTeam.stadium) && { key: 'ground', icon: MapPin, label: 'Stadyum', text: match.ground_name || meta.ground || homeTeam.stadium },
    referee && referee !== 'Atanmadı' && { key: 'referee', icon: Whistle, label: 'Hakem', text: referee },
    meta.attendance && { key: 'attendance', icon: Users, label: 'Seyirci', text: `${Number(meta.attendance).toLocaleString('tr-TR')} seyirci` },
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
            side="away"
            onSelectTeam={onSelectTeam}
          />
        </div>

        {hasEvents && (
          <div className="mt-4 grid grid-cols-2 gap-4 border-t border-border-light pt-3">
            <TeamEventList goals={homeGoals} redCards={homeRedEvents} align="left" />
            <TeamEventList goals={awayGoals} redCards={awayRedEvents} align="right" />
          </div>
        )}
      </div>

      {contextItems.length > 0 && (
        <ul className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 border-t border-border-light px-4 py-3 text-sm text-text-secondary sm:px-5">
          {contextItems.map(({ key, icon: Icon, label, text }) => (
            <li key={key} className="inline-flex min-w-0 items-center gap-1.5" title={`${label}: ${text}`}>
              <Icon className="h-3.5 w-3.5 shrink-0 text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />
              <span className="visually-hidden">{label}: </span>
              <span className="tabular-nums">{text}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
