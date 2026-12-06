import { useMemo } from 'react';
import { ArrowRightLeft, Clock } from 'lucide-react';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import PlayerAvatar from '../PlayerAvatar';
import EmptyState from '../common/EmptyState';
import { BallIcon, MissedPenaltyIcon, PenaltyBallIcon, RedCardIcon, YellowCardIcon } from './eventIcons';

const PERIOD_TYPES = new Set(['period_start', 'period_end', 'added_time']);

function parseMinuteNumber(raw) {
  if (raw == null) return null;
  const match = /^(\d+)(?:\+(\d+))?/.exec(String(raw).trim());
  if (!match) return null;
  const base = Number(match[1]);
  const extra = match[2] ? Number(match[2]) : 0;
  return base + Math.min(extra, 10) * 0.4;
}

function isHalfTimeEvent(item) {
  if (item.type !== 'period_end') return false;
  const label = String(item.label || '').toLowerCase();
  if (label.includes('maç sonu') || label.includes('full time') || /\bft\b/.test(label)) return false;
  return true;
}

function formatAddedTime(item) {
  const combined = `${item.description || ''} ${item.label || ''}`;
  const plusMatch = /\+?\s*(\d+)/.exec(combined);
  const mins = plusMatch ? `+${plusMatch[1]} dk` : (item.description || 'Uzatma');
  const baseMin = item.minute ? String(item.minute).replace(/\s+/g, '') : '';
  return baseMin ? `${baseMin} · ${mins} uzatma` : `${mins} uzatma`;
}

function EventIcon({ item }) {
  const isGoal = item.type === 'goal';
  if (isGoal && item.is_penalty) return <PenaltyBallIcon className="h-3.5 w-3.5 text-status-success-text" />;
  if (isGoal && item.is_own_goal) return <BallIcon className="h-3.5 w-3.5 text-status-error-text" />;
  if (isGoal) return <BallIcon className="h-3.5 w-3.5 text-accent-teal" />;
  if (item.type === 'penalty_missed') return <MissedPenaltyIcon className="h-3.5 w-3.5 text-status-error-text" />;
  if (item.type === 'yellow_card') return <YellowCardIcon className="h-3.5 w-2.5" />;
  if (item.type === 'red_card') return <RedCardIcon className="h-3.5 w-2.5" />;
  if (item.type === 'substitution') return <ArrowRightLeft className="h-3.5 w-3.5 text-text-tertiary" strokeWidth={1.5} />;
  return <Clock className="h-3.5 w-3.5 text-text-tertiary" strokeWidth={1.5} />;
}

function Tag({ tone, children }) {
  const color = tone === 'success'
    ? 'text-status-success-text border-status-success-border'
    : 'text-status-error-text border-status-error-border';
  return <span className={`shrink-0 rounded-sm border px-1.5 text-xs font-medium ${color}`}>{children}</span>;
}

function MatchMinuteStrip({ items, isHomeItem, homeTeam, awayTeam }) {
  const markers = useMemo(() => {
    const list = [];
    for (let i = 0; i < items.length; i += 1) {
      const item = items[i];
      if (PERIOD_TYPES.has(item.type) || item.type === 'substitution') continue;
      const min = parseMinuteNumber(item.minute);
      if (min == null) continue;
      const clamped = Math.max(0, Math.min(95, min));
      const pct = (clamped / 95) * 100;
      const home = isHomeItem(item);
      const kindLabel = item.type === 'goal'
        ? (item.is_own_goal ? 'Kendi kalesine gol' : item.is_penalty ? 'Penaltı golü' : 'Gol')
        : item.type === 'penalty_missed'
          ? 'Kaçan penaltı'
          : item.type === 'red_card'
            ? 'Kırmızı kart'
            : 'Sarı kart';
      list.push({
        key: `${i}-${item.minute}-${item.player_name || item.type}`,
        pct,
        home,
        type: item.type,
        title: `${item.minute} · ${home ? (homeTeam.short || homeTeam.name) : (awayTeam.short || awayTeam.name)} · ${item.player_name || ''} (${kindLabel})`,
      });
    }
    return list;
  }, [items, isHomeItem, homeTeam, awayTeam]);

  if (markers.length === 0) return null;

  return (
    <div className="border-b border-border-light px-4 py-3">
      <div className="mb-1 flex items-center justify-between text-xs tabular-nums text-text-tertiary">
        <span>0&apos;</span>
        <span>45&apos;</span>
        <span>90&apos;</span>
      </div>
      <div className="relative h-8" aria-label="Maç dakika dağılımı">
        <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-border" />
        <div className="absolute left-1/2 top-1 bottom-1 w-px -translate-x-1/2 bg-border-light" />
        {markers.map((m) => {
          const dotColor = m.type === 'goal'
            ? 'bg-accent-teal h-2.5 w-2.5'
            : m.type === 'red_card' || m.type === 'penalty_missed'
              ? 'bg-status-error h-2 w-2'
              : 'bg-booking-yellow h-2 w-2';
          return (
            <span
              key={m.key}
              title={m.title}
              style={{ left: `${m.pct}%` }}
              className={`absolute -translate-x-1/2 rounded-full ${dotColor} ${m.home ? 'top-1' : 'bottom-1'}`}
            />
          );
        })}
      </div>
      <div className="mt-0.5 flex items-center justify-between text-xs text-text-tertiary">
        <span>Üst: {homeTeam.short || homeTeam.name}</span>
        <span>Alt: {awayTeam.short || awayTeam.name}</span>
      </div>
    </div>
  );
}

function EventBody({ item, isHome, onPlayerClick }) {
  const align = isHome ? 'flex-row-reverse text-right' : 'flex-row text-left';
  const justify = isHome ? 'justify-end' : 'justify-start';
  const side = isHome ? 'home' : 'away';

  const triggerPlayer = (e) => {
    if (!onPlayerClick || !item.player_id) return;
    onPlayerClick(
      { id: item.player_id, name: item.player_name, photo_url: item.photo_url },
      side,
      e,
    );
  };

  const clickable = Boolean(onPlayerClick && item.player_id);

  if (item.type === 'goal') {
    return (
      <div className={`flex items-center gap-2.5 ${align}`}>
        <PlayerAvatar photoUrl={item.photo_url} name={item.player_name} size="w-8 h-8 text-xs" className="shrink-0" />
        <div className="min-w-0 flex-1">
          <div className={`flex flex-wrap items-center gap-1.5 text-sm font-semibold text-text-primary ${justify}`}>
            {clickable ? (
              <button
                type="button"
                onClick={triggerPlayer}
                className="cursor-pointer truncate text-text-primary transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
              >
                {item.player_name}
              </button>
            ) : (
              <span className="truncate">{item.player_name}</span>
            )}
            {item.is_penalty && <Tag tone="success">Penaltı</Tag>}
            {item.is_own_goal && <Tag tone="error">KK</Tag>}
          </div>
          {item.assist_name && (
            <p className="truncate text-xs text-text-tertiary">Asist: {item.assist_name}</p>
          )}
        </div>
        {item.score && (
          <span className="shrink-0 text-sm font-semibold tabular-nums text-accent-teal">{item.score}</span>
        )}
      </div>
    );
  }

  if (item.type === 'penalty_missed') {
    return (
      <div className={isHome ? 'text-right' : 'text-left'}>
        <p className="text-sm font-semibold text-status-error-text">
          Kaçan penaltı{item.player_name ? <span className="text-text-primary"> · {item.player_name}</span> : null}
        </p>
        {item.description && <p className="truncate text-xs text-text-tertiary">{item.description}</p>}
      </div>
    );
  }

  if (item.type === 'yellow_card' || item.type === 'red_card') {
    return (
      <div className={`flex items-center gap-2.5 ${align}`}>
        <PlayerAvatar photoUrl={item.photo_url} name={item.player_name} size="w-7 h-7 text-xs" className="shrink-0" />
        <div className="min-w-0 flex-1">
          {clickable ? (
            <button
              type="button"
              onClick={triggerPlayer}
              className="block max-w-full cursor-pointer truncate text-sm font-medium text-text-primary transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              {item.player_name}
            </button>
          ) : (
            <p className="truncate text-sm font-medium text-text-primary">{item.player_name}</p>
          )}
          <p className={`text-xs ${item.type === 'red_card' ? 'text-status-error-text' : 'text-text-tertiary'}`}>
            {item.type === 'yellow_card' ? 'Sarı kart' : 'Kırmızı kart'}
          </p>
        </div>
      </div>
    );
  }

  if (item.type === 'substitution') {
    return (
      <div className={`space-y-0.5 text-xs ${isHome ? 'text-right' : 'text-left'}`}>
        <p className={`flex items-center gap-1.5 ${justify}`}>
          <span className="text-status-success-text" aria-label="Giren">&#9650;</span>
          <span className="truncate text-sm font-medium text-text-primary">{item.player_in_name}</span>
        </p>
        <p className={`flex items-center gap-1.5 text-text-tertiary ${justify}`}>
          <span className="text-status-error-text" aria-label="Çıkan">&#9660;</span>
          <span className="truncate">{item.player_out_name}</span>
        </p>
      </div>
    );
  }

  return null;
}

export default function MatchTimelineTab({ timeline, homeTeam, awayTeam, homeTeamId, onPlayerClick }) {
  const isHomeItem = useMemo(() => (item) => Boolean(
    (item.team_id && Number(item.team_id) === Number(homeTeamId)) ||
    (item.team_name && homeTeam.name && item.team_name.toLowerCase().includes(homeTeam.name.toLowerCase())),
  ), [homeTeamId, homeTeam.name]);

  const visibleItems = useMemo(() => (
    (timeline || []).filter((item) => {
      if (item.type === 'period_start') return false;
      if (item.type === 'period_end') return isHalfTimeEvent(item);
      return true;
    })
  ), [timeline]);

  if (visibleItems.length === 0) {
    return <EmptyState icon={Clock} title="Zaman akışı yok" description="Bu karşılaşma için zaman akışı kaydı bulunamadı." />;
  }

  return (
    <div className="overflow-hidden rounded border border-border-light bg-background-primary shadow-sm">
      {/* Team header */}
      <div className="flex items-center border-b border-border-light text-sm font-semibold text-text-primary">
        <div className="flex min-w-0 flex-1 items-center justify-end gap-2 px-4 py-2.5">
          <span className="truncate">{homeTeam.short || homeTeam.name}</span>
          <img src={homeTeam.badge} alt="" className="h-5 w-5 shrink-0 object-contain" onError={handleTeamBadgeError} />
        </div>
        <div className="w-16 shrink-0 text-center text-xs font-normal text-text-tertiary">Dakika</div>
        <div className="flex min-w-0 flex-1 items-center justify-start gap-2 px-4 py-2.5">
          <img src={awayTeam.badge} alt="" className="h-5 w-5 shrink-0 object-contain" onError={handleTeamBadgeError} />
          <span className="truncate">{awayTeam.short || awayTeam.name}</span>
        </div>
      </div>

      {/* 0'-45'-90' visual event distribution */}
      <MatchMinuteStrip items={visibleItems} isHomeItem={isHomeItem} homeTeam={homeTeam} awayTeam={awayTeam} />

      {/* Chronological feed with center spine */}
      <div tabIndex={0} role="region" aria-label="Maç akışı olayları" className="max-h-96 overflow-y-auto focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus">
      <ol className="relative">
        <div className="pointer-events-none absolute bottom-0 left-1/2 top-0 w-px -translate-x-1/2 bg-border-light" aria-hidden="true" />
        {visibleItems.map((item, idx) => {
          if (item.type === 'period_end') {
            return (
              <li
                key={idx}
                className="relative flex items-center justify-center gap-2 border-t border-border-light bg-background-secondary px-4 py-2 text-xs first:border-t-0"
              >
                <span className="font-semibold text-text-primary">Devre arası</span>
                {item.score && (
                  <>
                    <span className="text-text-muted" aria-hidden="true">·</span>
                    <span className="font-semibold tabular-nums text-text-primary">{item.score}</span>
                  </>
                )}
              </li>
            );
          }

          if (item.type === 'added_time') {
            return (
              <li
                key={idx}
                className="relative flex items-center justify-center border-t border-border-light px-4 py-1.5 first:border-t-0"
              >
                <span className="bg-background-primary px-2.5 text-xs tabular-nums text-text-tertiary">
                  {formatAddedTime(item)}
                </span>
              </li>
            );
          }

          const isHome = isHomeItem(item);
          const isGoal = item.type === 'goal';

          return (
            <li
              key={idx}
              className="relative flex items-center border-t border-border-light first:border-t-0 transition-colors hover:bg-background-tertiary"
            >
              <div className="min-w-0 flex-1 px-3 py-2.5 sm:px-4">
                {isHome && <EventBody item={item} isHome onPlayerClick={onPlayerClick} />}
              </div>

              <div className="relative flex w-16 shrink-0 flex-col items-center justify-center py-2">
                <span
                  className={`flex h-7 w-7 items-center justify-center rounded-full border bg-background-primary ${isGoal ? 'border-accent-teal' : 'border-border-light'}`}
                >
                  <EventIcon item={item} />
                </span>
                <span className={`mt-0.5 text-xs tabular-nums ${isGoal ? 'font-semibold text-text-primary' : 'font-medium text-text-tertiary'}`}>
                  {item.minute}
                </span>
              </div>

              <div className="min-w-0 flex-1 px-3 py-2.5 sm:px-4">
                {!isHome && <EventBody item={item} isHome={false} onPlayerClick={onPlayerClick} />}
              </div>
            </li>
          );
        })}
      </ol>
      </div>
    </div>
  );
}
