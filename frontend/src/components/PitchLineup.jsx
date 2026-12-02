import React, { useMemo } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import PlayerAvatar from './PlayerAvatar';
import { BallIcon, RedCardIcon, YellowCardIcon } from './match-detail/eventIcons';

const POSITION_ORDER = { G: 0, GK: 0, D: 1, DEF: 1, M: 2, MID: 2, F: 3, FWD: 3 };
const POSITION_LABEL = { G: 'KL', GK: 'KL', D: 'DF', DEF: 'DF', M: 'OS', MID: 'OS', F: 'FV', FWD: 'FV' };

// Rating chips on the pitch sit on white so they read on green; tone comes from the status text color.
const ratingClass = (r) =>
  r >= 7.5 ? 'bg-status-success-bg text-status-success-text'
    : r < 5.5 ? 'bg-status-error-bg text-status-error-text'
    : 'bg-background-primary text-text-primary';

// Resolve rows (GK first) from backend formation_matrix, falling back to the formation label
function getTeamRows(lineup) {
  if (!lineup?.starters?.length) return [];

  const startersMap = new Map(lineup.starters.map(p => [p.id, p]));
  if (Array.isArray(lineup.formation_matrix) && lineup.formation_matrix.length > 0) {
    const rows = lineup.formation_matrix
      .map(ids => ids.map(id => startersMap.get(id)).filter(Boolean))
      .filter(r => r.length > 0);
    if (rows.reduce((acc, r) => acc + r.length, 0) >= 10) return rows;
  }

  const parts = String(lineup.formation || '4-3-3').split('-').map(n => parseInt(n, 10)).filter(n => !isNaN(n));
  const sorted = [...lineup.starters].sort((a, b) => {
    const oa = POSITION_ORDER[a.position] ?? 2;
    const ob = POSITION_ORDER[b.position] ?? 2;
    return oa !== ob ? oa - ob : (a.shirt || 99) - (b.shirt || 99);
  });

  const rows = [];
  let cur = 0;
  for (const count of [1, ...parts]) {
    if (cur >= sorted.length) break;
    rows.push(sorted.slice(cur, cur + count));
    cur += count;
  }
  if (cur < sorted.length) {
    if (rows.length > 0) rows[rows.length - 1] = rows[rows.length - 1].concat(sorted.slice(cur));
    else rows.push(sorted.slice(cur));
  }
  return rows;
}

// FIFA-standard 105x68 pitch markings, drawn horizontally
function PitchMarkings() {
  return (
    <g fill="none" stroke="rgba(255,255,255,0.45)" strokeWidth="0.35">
      <rect x="0" y="0" width="105" height="68" />
      <line x1="52.5" y1="0" x2="52.5" y2="68" />
      <circle cx="52.5" cy="34" r="9.15" />
      <circle cx="52.5" cy="34" r="0.5" fill="rgba(255,255,255,0.6)" />
      <rect x="0" y="13.84" width="16.5" height="40.32" />
      <rect x="0" y="24.84" width="5.5" height="18.32" />
      <circle cx="11" cy="34" r="0.4" fill="rgba(255,255,255,0.6)" />
      <path d="M16.5 26.69 A9.15 9.15 0 0 1 16.5 41.31" />
      <rect x="88.5" y="13.84" width="16.5" height="40.32" />
      <rect x="99.5" y="24.84" width="5.5" height="18.32" />
      <circle cx="94" cy="34" r="0.4" fill="rgba(255,255,255,0.6)" />
      <path d="M88.5 26.69 A9.15 9.15 0 0 0 88.5 41.31" />
      <rect x="-1.2" y="30.34" width="1.2" height="7.32" />
      <rect x="105" y="30.34" width="1.2" height="7.32" />
      <path d="M0 1 A1 1 0 0 0 1 0 M104 0 A1 1 0 0 0 105 1 M0 67 A1 1 0 0 1 1 68 M104 68 A1 1 0 0 1 105 67" />
    </g>
  );
}

function TeamHeader({ team, lineup, label, align = 'left' }) {
  const isRight = align === 'right';
  const ratingLabel = lineup?.starters?.[0]?.is_match_rating ? 'Maç notu' : '11 formu';
  return (
    <div className={`flex items-center gap-3 min-w-0 ${isRight ? 'flex-row-reverse text-right' : ''}`}>
      <img src={team?.badge} alt="" className="h-7 w-7 shrink-0 object-contain" />
      <div className="min-w-0">
        <div className="truncate text-sm font-semibold text-text-primary">{team?.name}</div>
        <div className={`mt-0.5 flex items-center gap-1.5 text-xs text-text-tertiary ${isRight ? 'justify-end' : ''}`}>
          <span>{label}</span>
          {lineup?.formation && (
            <span className="tabular-nums font-medium text-text-secondary">{lineup.formation}</span>
          )}
          {lineup?.team_ratings?.overall != null && (
            <span className="hidden sm:inline" title={ratingLabel}>
              · {ratingLabel} <strong className="font-semibold tabular-nums text-text-primary">{Number(lineup.team_ratings.overall).toFixed(1)}</strong>
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

export default function PitchLineup({
  homeLineup,
  awayLineup,
  homeTeam,
  awayTeam,
  playerStats = { home: [], away: [] },
  onPlayerClick,
}) {
  const getStats = (pid, side) => (playerStats?.[side] || []).find(p => p.id === pid) || {};

  const homeRows = useMemo(() => getTeamRows(homeLineup), [homeLineup]);
  const awayRows = useMemo(() => getTeamRows(awayLineup), [awayLineup]);

  const renderPlayerNode = (player, side) => {
    const stats = getStats(player.id, side);
    const goals = stats.goals || 0;
    const assists = stats.assists || 0;
    const rating = stats.rating ?? player.rating;
    const isMatchRating = stats.rating != null || player.is_match_rating;
    // shortcut: subbed-off minute is inferred from minutes played (no sub event join), off by stoppage time
    const subOffMinute = stats.minutes > 0 && stats.minutes < 90 && !stats.red_cards ? stats.minutes : null;
    const nameParts = (player.name || '').trim().split(/\s+/);
    const shortName = nameParts.length > 1 ? nameParts[nameParts.length - 1] : player.name;

    return (
      <button
        type="button"
        key={player.id || player.shirt}
        onClick={(e) => onPlayerClick && onPlayerClick(player, side, e)}
        title={`${player.name} (#${player.shirt ?? '-'}) · Detaylar için tıklayın`}
        className="group relative flex w-14 flex-col items-center rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-white sm:w-16"
      >
        <div className="relative transition-transform duration-200 group-hover:-translate-y-0.5">
          <PlayerAvatar
            photoUrl={player.photo_url}
            name={player.name}
            shirt={player.shirt}
            fallback="initials"
            size="w-8 h-8 sm:w-9 sm:h-9 text-xs"
            className="!border-0 ring-2 ring-white/90 transition group-hover:ring-white"
          />

          {rating != null && (
            <span
              className={`absolute -right-3 -top-1.5 rounded-sm px-0.5 text-center text-xs font-semibold leading-4 tabular-nums shadow-sm ${ratingClass(rating)}`}
              title={isMatchRating
                ? `Maç Performans Notu: ${Number(rating).toFixed(1)}/10`
                : `5 Maçlık Form Puanı: ${Number(rating).toFixed(1)}/10 · ${player.form_label || 'Normal'} · Kart Riski: ${player.cards_risk ?? '-'}/10`}
            >
              {Number(rating).toFixed(1)}
            </span>
          )}

          {player.captain && (
            <span className="absolute -left-1.5 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-background-primary text-xs font-semibold text-text-primary shadow-sm" title="Kaptan">
              C
            </span>
          )}

          {(goals > 0 || assists > 0 || stats.yellow_cards > 0 || stats.red_cards > 0 || subOffMinute || (!isMatchRating && player.cards_risk >= 7)) && (
            <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 flex items-center gap-0.5 whitespace-nowrap">
              {Array.from({ length: goals }).map((_, i) => (
                <span key={`g${i}`} className="flex h-4 w-4 items-center justify-center rounded-full bg-background-primary text-text-primary shadow-sm" title="Gol">
                  <BallIcon className="w-3 h-3" />
                </span>
              ))}
              {assists > 0 && (
                <span className="flex h-4 items-center rounded-full bg-background-primary px-1 text-xs font-semibold text-status-info-text shadow-sm" title={`${assists} asist`}>
                  A{assists > 1 ? assists : ''}
                </span>
              )}
              {stats.red_cards > 0 ? <RedCardIcon className="w-2.5 h-3.5 ring-1 ring-white" />
                : stats.yellow_cards > 0 ? <YellowCardIcon className="w-2.5 h-3.5 ring-1 ring-white" />
                : (!isMatchRating && player.cards_risk >= 7) ? (
                  <span className="h-3.5 w-2.5 rounded-sm border border-dashed border-white bg-status-warning" title={`Yüksek Kart Riski: ${player.cards_risk}/10`} />
                ) : null}
              {subOffMinute && (
                <span className="flex h-4 items-center rounded-full bg-background-primary pl-0.5 pr-1 text-xs font-semibold tabular-nums text-status-error-text shadow-sm" title={`${subOffMinute}' oyundan çıktı`}>
                  <ArrowDown className="w-2.5 h-2.5" strokeWidth={3} />{subOffMinute}'
                </span>
              )}
            </div>
          )}
        </div>

        <span className="mt-2 max-w-full truncate text-xs font-medium text-white">
          <span className="tabular-nums text-white/60 mr-0.5">{player.shirt}</span>{shortName}
        </span>
      </button>
    );
  };

  // Rows are GK-first. Mobile: vertical pitch (home bottom); xl+: horizontal pitch (home left).
  const renderHalf = (rows, side) => (
    <div className={`relative flex-1 flex ${side === 'home' ? 'flex-col-reverse lg:flex-row' : 'flex-col lg:flex-row-reverse'} py-2 lg:py-0 lg:px-2`}>
      {rows.map((row, i) => (
        <div key={`${side}-${i}`} className="flex-1 flex lg:flex-col items-center justify-around">
          {row.map(p => renderPlayerNode(p, side))}
        </div>
      ))}
    </div>
  );

  const renderBench = (lineup, team, side) => {
    const subs = lineup?.substitutes || [];
    const hasStats = (playerStats?.[side] || []).length > 0;
    return (
      <div className="min-w-0">
        <div className="flex items-center gap-2 border-b border-border-light bg-background-secondary px-4 py-2">
          <img src={team?.badge} alt="" className="w-5 h-5 object-contain" />
          <span className="text-xs font-semibold text-text-primary truncate">{team?.name}</span>
          <span className="ml-auto text-xs tabular-nums text-text-tertiary">{subs.length} oyuncu</span>
        </div>
        {subs.length === 0 ? (
          <p className="py-6 text-center text-sm text-text-tertiary">Kayıtlı yedek oyuncu yok.</p>
        ) : (
          <ul className="divide-y divide-border-light">
            {subs.map((sub, idx) => {
              const stats = getStats(sub.id, side);
              const played = stats.minutes > 0;
              const rating = played ? stats.rating : (hasStats ? null : sub.rating);
              return (
                <li key={sub.id || idx}>
                  <button
                    type="button"
                    onClick={(e) => onPlayerClick && onPlayerClick(sub, side, e)}
                    title={`${sub.name} maç performansını görüntüle`}
                    className={`w-full flex items-center gap-2.5 px-4 py-1.5 text-left hover:bg-background-tertiary transition-colors group ${hasStats && !played ? 'opacity-50 hover:opacity-100' : ''}`}
                  >
                    <span className="w-5 text-right text-xs tabular-nums text-text-tertiary">{sub.shirt ?? '-'}</span>
                    <PlayerAvatar photoUrl={sub.photo_url} name={sub.name} shirt={sub.shirt} fallback="initials" size="w-6 h-6 text-xs" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium text-text-primary">{sub.name}</div>
                      <div className="flex items-center gap-1.5 text-xs text-text-tertiary">
                        <span>{POSITION_LABEL[sub.position] || sub.position || '-'}</span>
                        {played && (
                          // shortcut: entry minute inferred as 90 - minutes played, off by stoppage time
                          <span className="inline-flex items-center text-status-success-text tabular-nums font-semibold" title="Oyuna girdi">
                            <ArrowUp className="w-2.5 h-2.5" strokeWidth={3} />{Math.max(1, 90 - stats.minutes)}'
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      {Array.from({ length: stats.goals || 0 }).map((_, i) => <BallIcon key={i} className="w-3.5 h-3.5 text-text-secondary" />)}
                      {stats.red_cards > 0 ? <RedCardIcon /> : stats.yellow_cards > 0 ? <YellowCardIcon /> : null}
                      {rating != null && (
                        <span className={`min-w-8 rounded-sm px-1 text-center text-xs font-semibold leading-5 tabular-nums ${ratingClass(rating)}`}>
                          {Number(rating).toFixed(1)}
                        </span>
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-5">
      <div className="overflow-hidden rounded border border-border-light bg-background-primary shadow-sm">
        <div className="flex items-center justify-between gap-4 border-b border-border-light px-4 py-2.5">
          <TeamHeader team={homeTeam} lineup={homeLineup} label="Ev" />
          <TeamHeader team={awayTeam} lineup={awayLineup} label="Dep" align="right" />
        </div>

        <div className="bg-pitch">
        <div className="mx-auto w-full max-w-sm lg:max-w-2xl">
        <div className="relative w-full aspect-pitch lg:aspect-pitch-wide bg-pitch select-none">
          <div className="absolute inset-0 flex flex-col lg:flex-row pointer-events-none">
            {[...Array(14)].map((_, i) => (
              <div key={i} className={`flex-1 ${i % 2 === 0 ? 'bg-white/5' : 'bg-black/5'}`} />
            ))}
          </div>
          <svg className="absolute inset-0 w-full h-full pointer-events-none lg:hidden" viewBox="-2 -2 72 109" preserveAspectRatio="none" aria-hidden="true">
            <g transform="translate(68 0) rotate(90)"><PitchMarkings /></g>
          </svg>
          <svg className="absolute inset-0 w-full h-full pointer-events-none hidden lg:block" viewBox="-2 -2 109 72" preserveAspectRatio="none" aria-hidden="true">
            <PitchMarkings />
          </svg>

          <div className="absolute inset-0 flex flex-col-reverse lg:flex-row px-1 py-1 lg:px-2 lg:py-2">
            {renderHalf(homeRows, 'home')}
            {renderHalf(awayRows, 'away')}
          </div>
        </div>
        </div>
        </div>
      </div>

      <div className="bg-background-primary border border-border-light rounded overflow-hidden shadow-sm">
        <div className="flex items-center justify-between border-b border-border-light px-4 py-3">
          <h4 className="text-sm font-semibold text-text-primary">Yedekler</h4>
          <span className="text-xs text-text-tertiary">Detay için oyuncuya tıklayın</span>
        </div>
        <div className="grid grid-cols-1 divide-border-light md:grid-cols-2 md:divide-x">
          {renderBench(homeLineup, homeTeam, 'home')}
          {renderBench(awayLineup, awayTeam, 'away')}
        </div>
      </div>
    </div>
  );
}
