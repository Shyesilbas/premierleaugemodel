import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ArrowUpRight, X } from 'lucide-react';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import PlayerAvatar from '../PlayerAvatar';
import { BallIcon, RedCardIcon, YellowCardIcon } from './eventIcons';

const ratingClass = (r) =>
  r == null ? 'text-text-tertiary'
    : r >= 7.5 ? 'text-status-success-text'
    : r < 5.5 ? 'text-status-error-text'
    : 'text-text-primary';

// "won / total (%x)" for Opta success counts; null hides the row when nothing was attempted.
const ratio = (won, total, showPct = true) => {
  const t = Number(total || 0);
  if (t <= 0) return null;
  const w = Number(won || 0);
  return showPct ? `${w}/${t} (%${Math.round((w / t) * 100)})` : `${w}/${t}`;
};

// A row only when the value is non-zero (the Opta feed omits zeros, so most fields are sparse).
const nonZero = (label, value, highlight = false) => (Number(value || 0) > 0 ? [label, value, highlight] : null);
const ratioRow = (label, won, total, showPct = true) => {
  const text = ratio(won, total, showPct);
  return text ? [label, text] : null;
};

function StatGroup({ title, rows, wide = false }) {
  const visible = rows.filter(Boolean);
  if (visible.length === 0) return null;
  return (
    <section className={wide ? 'col-span-2' : ''}>
      <h4 className="mb-1 px-1 text-xs font-medium text-text-tertiary">{title}</h4>
      <dl className="divide-y divide-border-light rounded border border-border-light">
        {visible.map(([label, value, highlight]) => (
          <div key={label} className="flex items-center justify-between gap-2 px-2.5 py-1.5 text-xs">
            <dt className="text-text-secondary truncate" title={label}>{label}</dt>
            <dd className={`tabular-nums font-semibold ${highlight ? 'text-status-info-text' : 'text-text-primary'}`}>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function PlayerMatchPanel({ selectedPlayer, onClose, onSelectPlayer, isCompleted, formatPosition }) {
  const panelRef = useRef(null);
  const [coords, setCoords] = useState(null);

  useEffect(() => {
    if (!selectedPlayer) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose();
    // Desktop popover: clicking anywhere outside closes it (clicking another player then reopens on that player)
    const onDown = (e) => {
      if (window.innerWidth >= 1024 && panelRef.current && !panelRef.current.contains(e.target)) onClose();
    };
    window.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [selectedPlayer, onClose]);

  // Desktop: anchor the card next to the clicked player, in page coordinates so it scrolls with the page
  useLayoutEffect(() => {
    const a = selectedPlayer?.anchor;
    if (!a || window.innerWidth < 1024 || !panelRef.current) { setCoords(null); return; }
    const w = panelRef.current.offsetWidth;
    const h = panelRef.current.offsetHeight;
    const gap = 12;
    const left = window.innerWidth - a.right >= w + gap + 8 ? a.right + gap : Math.max(8, a.left - w - gap);
    const top = Math.min(Math.max(a.top + a.height / 2 - h / 2, 8), window.innerHeight - h - 8);
    setCoords({ top: top + window.scrollY, left: left + window.scrollX });
  }, [selectedPlayer]);

  if (!selectedPlayer) return null;

  const { player: p, stats: s, team } = selectedPlayer;
  const pos = String(p.position || s.position || 'M').toUpperCase();
  const isGK = ['G', 'GK'].includes(pos);
  const rating = s.rating ?? p.rating ?? null;
  const shots = Number(s.shots || 0);
  const onTarget = Number(s.shots_ontarget || 0);
  const minutes = Number(s.minutes || 0);
  const played = isCompleted && minutes > 0;
  // Opta player stats (PL matches from 5 Dec 2026); null for earlier matches and other competitions.
  const d = s.detail_stats || null;
  // Goals conceded while on the pitch when Opta has it, otherwise the opponent's final score.
  const conceded = s.goals_conceded ?? s.opp_score ?? 0;

  const summary = isGK
    ? [['Dakika', `${minutes}'`], ['Kurtarış', s.saves || 0], ['Yenen', conceded]]
    : [['Dakika', `${minutes}'`], ['Gol', s.goals || 0], ['Asist', s.assists || 0]];

  return createPortal(
    <>
      {/* Mobile-only backdrop; on desktop the card is a popover beside the clicked player */}
      <div className="fixed inset-0 z-header bg-black/40 lg:hidden" onClick={onClose} />

      <aside
        ref={panelRef}
        style={coords ? { top: coords.top, left: coords.left } : undefined}
        role="dialog"
        aria-label={`${p.name} maç performansı`}
        className={`fixed inset-x-0 bottom-0 z-dropdown flex max-h-screen animate-panel-in flex-col overflow-hidden rounded-t-md border border-border bg-background-primary shadow-md lg:absolute lg:inset-auto lg:max-h-screen lg:rounded ${d ? 'lg:w-96' : 'lg:w-80'}`}
      >
        {/* Header */}
        <div className="relative shrink-0 border-b border-border-light px-4 pb-3 pt-4 text-text-primary">
          <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-border lg:hidden" />
          <button
            type="button"
            onClick={onClose}
            className="absolute right-3 top-3 cursor-pointer rounded p-1.5 text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            aria-label="Kapat"
            title="Kapat (Esc)"
          >
            <X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
          </button>

          <div className="flex items-center gap-3 pr-8">
            <div className="relative shrink-0">
              <PlayerAvatar
                photoUrl={p.photo_url}
                name={p.name}
                shirt={p.shirt}
                fallback="initials"
                size="w-12 h-12 text-sm"
                className="bg-background-media"
              />
              {p.captain && (
                <span className="absolute -bottom-0.5 -left-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-background-primary text-xs font-semibold text-text-primary ring-1 ring-border" title="Kaptan">C</span>
              )}
            </div>
            <div className="min-w-0">
              <h3 className="text-base font-semibold leading-tight truncate">{p.name}</h3>
              <div className="mt-1 flex items-center gap-1.5 text-sm text-text-tertiary">
                <img src={team?.badge} alt="" className="w-4 h-4 object-contain" onError={handleTeamBadgeError} />
                <span className="truncate">{team?.name}</span>
              </div>
              <div className="mt-1 flex items-center gap-1.5 text-xs text-text-tertiary">
                <span className="tabular-nums">#{p.shirt ?? '-'}</span>
                <span aria-hidden="true">·</span>
                <span>{formatPosition(p.position)}</span>
                {isCompleted && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span>{s.is_starter ? 'İlk 11' : played ? 'Yedekten girdi' : 'Oynamadı'}</span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-4 divide-x divide-border-light text-center">
            <div className="py-0.5" title={isCompleted ? 'Maç notu' : '5 maçlık form puanı'}>
              <div className={`text-lg font-semibold leading-none tabular-nums ${ratingClass(rating)}`}>{rating != null ? Number(rating).toFixed(1) : '-'}</div>
              <div className="mt-1 text-xs text-text-tertiary">{isCompleted ? 'Not' : 'Form'}</div>
            </div>
            {isCompleted ? summary.map(([label, value]) => (
              <div key={label} className="py-0.5">
                <div className="text-lg font-semibold leading-none tabular-nums">{value}</div>
                <div className="mt-1 text-xs text-text-tertiary">{label}</div>
              </div>
            )) : (
              <>
                <div className="col-span-2 py-0.5">
                  <div className="text-sm font-semibold leading-5">{p.form_label || 'Normal'}</div>
                  <div className="mt-0.5 text-xs text-text-tertiary">Form durumu</div>
                </div>
                <div className="py-0.5">
                  <div className="text-lg font-semibold leading-none tabular-nums">{p.cards_risk ?? '-'}</div>
                  <div className="mt-1 text-xs text-text-tertiary">Kart riski</div>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-3 grid grid-cols-2 gap-3 content-start">
          {!isCompleted ? (
            <StatGroup
              title="Maç öncesi profil"
              wide
              rows={[
                p.form_rating != null && ['Form puanı (son 5)', Number(p.form_rating).toFixed(2)],
                p.attack_rating != null && ['Hücum puanı', Number(p.attack_rating).toFixed(1)],
                p.defense_rating != null && ['Savunma puanı', Number(p.defense_rating).toFixed(1)],
                p.cards_risk != null && ['Kart riski', `${p.cards_risk} / 10`, p.cards_risk >= 7],
              ]}
            />
          ) : !played ? (
            <p className="col-span-2 py-6 text-center text-sm text-text-tertiary">Bu oyuncu maçta forma giymedi.</p>
          ) : (
            <>
              {(s.goals > 0 || s.assists > 0 || s.yellow_cards > 0 || s.red_cards > 0 || s.penalties_missed > 0) && (
                <div className="col-span-2 flex flex-wrap gap-x-3 gap-y-1.5 px-1 text-sm text-text-primary">
                  {s.goals > 0 && <span className="inline-flex items-center gap-1.5"><BallIcon className="h-3.5 w-3.5" /> {s.goals} gol</span>}
                  {s.assists > 0 && <span className="tabular-nums">{s.assists} asist</span>}
                  {s.yellow_cards > 0 && <span className="inline-flex items-center gap-1.5"><YellowCardIcon /> Sarı kart</span>}
                  {s.red_cards > 0 && <span className="inline-flex items-center gap-1.5"><RedCardIcon /> Kırmızı kart</span>}
                  {s.penalties_missed > 0 && <span className="text-status-error-text">{s.penalties_missed} penaltı kaçırdı</span>}
                </div>
              )}

              <StatGroup
                title="Hücum"
                rows={[
                  ['Gol', s.goals || 0, s.goals > 0],
                  ['Asist', s.assists || 0, s.assists > 0],
                  ['Şut', shots],
                  ['İsabetli şut', shots > 0 ? `${onTarget} (%${Math.round((onTarget / shots) * 100)})` : onTarget],
                  ['Kilit pas', s.key_passes || 0, s.key_passes > 0],
                  d && nonZero('Büyük şans', d.big_chance_created, true),
                  d && nonZero('Kaçan fırsat', d.big_chance_missed),
                  d && ratioRow('Çalım', d.won_contest, d.total_contest, false),
                  d && nonZero('Ceza sahasında', d.touches_in_opp_box),
                  s.penalties_won > 0 && ['Kazanılan pen.', s.penalties_won, true],
                  s.offsides > 0 && ['Ofsayt', s.offsides],
                  s.attack_rating != null && ['Hücum notu', Number(s.attack_rating).toFixed(1)],
                ]}
              />
              {d && (
                <StatGroup
                  title="Pas"
                  rows={[
                    ratioRow('Pas', d.accurate_pass, d.total_pass),
                    ratioRow('Son üçte bir', d.successful_final_third_passes, d.total_final_third_passes, false),
                    ratioRow('Uzun top', d.accurate_long_balls, d.total_long_balls, false),
                    ratioRow('Orta', d.accurate_cross, d.total_cross, false),
                    ratioRow('Ara pas', d.accurate_through_ball, d.total_through_ball, false),
                    nonZero('Topla ilerletme', d.progressive_carries),
                    ['Topla buluşma', d.touches || 0],
                  ]}
                />
              )}
              <StatGroup
                title="Savunma"
                rows={[
                  isGK && ['Kurtarış', s.saves || 0, s.saves > 0],
                  ['Yenen gol', conceded],
                  d && ratioRow('Top kapma', d.won_tackle, d.total_tackle, false),
                  d && nonZero('Pas arası', d.interception),
                  d && nonZero('Top kazanma', d.ball_recovery),
                  d && nonZero('Uzaklaştırma', d.total_clearance),
                  d && nonZero('Şut bloğu', d.outfielder_block),
                  d && nonZero('Geçildi', d.challenge_lost),
                  s.penalties_conceded > 0 && ['Yaptırılan pen.', s.penalties_conceded],
                  s.defense_rating != null && ['Savunma notu', Number(s.defense_rating).toFixed(1)],
                ]}
              />
              {d && isGK && (
                <StatGroup
                  title="Kalecilik"
                  rows={[
                    nonZero('Ceza içi kurtarış', d.saved_ibox),
                    nonZero('Büyük şans', d.big_chance_saves, true),
                    nonZero('Yüksek top', d.good_high_claim),
                    nonZero('Yumruk', d.punches),
                    nonZero('Kaleden çıkış', d.accurate_keeper_sweeper),
                  ]}
                />
              )}
              {d && (
                <StatGroup
                  title="Mücadele"
                  rows={[
                    ratioRow('İkili mücadele', d.duel_won, Number(d.duel_won || 0) + Number(d.duel_lost || 0), false),
                    ratioRow('Hava topu', d.aerial_won, Number(d.aerial_won || 0) + Number(d.aerial_lost || 0), false),
                    ['Top kaybı', d.poss_lost_all || 0],
                    nonZero('Top çaldırdı', d.dispossessed),
                    nonZero('Hatadan şut', d.error_lead_to_shot),
                    nonZero('Hatadan gol', d.error_lead_to_goal),
                  ]}
                />
              )}
              <StatGroup
                title="Disiplin"
                rows={[
                  ['Yapılan faul', s.fouls_committed || 0],
                  ['Kazanılan faul', s.fouls_won || 0],
                  ['Sarı kart', s.yellow_cards || 0],
                  s.red_cards > 0 && ['Kırmızı kart', s.red_cards],
                ]}
              />
            </>
          )}
        </div>

        {onSelectPlayer && p?.id != null && (
          <div className="shrink-0 border-t border-border-light px-3 py-2">
            <button
              type="button"
              onClick={() => {
                onClose();
                onSelectPlayer(p.id);
              }}
              className="inline-flex h-9 w-full cursor-pointer items-center justify-center gap-1.5 rounded text-sm font-medium text-text-link transition-colors hover:bg-background-tertiary hover:text-text-linkHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              <span>Oyuncu profilini aç</span>
              <ArrowUpRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
            </button>
          </div>
        )}
      </aside>
    </>,
    document.body
  );
}
