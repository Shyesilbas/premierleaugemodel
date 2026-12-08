import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Lock } from 'lucide-react';
import { getTeam } from '../../data/teams';
import { formatIsoDate } from '../../utils/dateFormatters';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import { Card } from '../common/Card';
import AuditMatchDetail, { HitStatus } from './AuditMatchDetail';

const OUTCOME_LABEL = { home: '1', draw: 'X', away: '2' };

function TeamLine({ team, name, won }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <img src={team.badge} alt="" className="h-5 w-5 shrink-0 object-contain" onError={handleTeamBadgeError} />
      <span className={`truncate ${won ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>{name}</span>
    </span>
  );
}

/** Pick plus hit as one cell: "2.5 üst %56" in green when it hit, red when it missed. */
function PickCell({ pick, prob, hit }) {
  const tone = hit === true ? 'text-status-success-text' : hit === false ? 'text-status-error-text' : 'text-text-primary';
  return (
    <span className="whitespace-nowrap tabular-nums">
      <span className={`font-medium ${tone}`}>{pick}</span>
      {prob != null && <span className="ml-1 text-xs text-text-tertiary">%{prob}</span>}
    </span>
  );
}

function OriginLine({ match }) {
  if (match.evaluation_type === 'prospective') {
    return (
      <span className="inline-flex items-center gap-1 text-status-success-text" title="Maç öncesi donduruldu">
        <Lock size={12} strokeWidth={2} aria-hidden="true" />
        Canlı kayıt
      </span>
    );
  }
  if (match.evaluation_type === 'in_sample_backfill') return <span>Geriye dönük</span>;
  if (match.evaluation_type === 'walk_forward') {
    const seasons = match.trained_seasons || [];
    const span = seasons.length ? `${seasons[0].replace('_', '/')}-${seasons[seasons.length - 1].replace('_', '/')}` : '';
    return <span title={span ? `Yalnızca ${span} sezonlarıyla eğitilmiş model` : undefined}>Walk-forward</span>;
  }
  return <span>Bekliyor</span>;
}

function AuditRow({ match: m, onSelectMatch }) {
  const [open, setOpen] = useState(false);
  const played = m.is_played !== false;
  const home = getTeam(m.home_id, m.home_name);
  const away = getTeam(m.away_id, m.away_name);
  const overPick = m.prob_over_25 >= 50 ? '2.5 üst' : '2.5 alt';
  const overProb = m.prob_over_25 >= 50 ? m.prob_over_25 : Number((100 - m.prob_over_25).toFixed(1));
  const bttsThreshold = m.btts_threshold || 56.6;
  const bttsPick = m.prob_btts >= bttsThreshold ? 'KG var' : 'KG yok';
  const bttsProb = m.prob_btts >= bttsThreshold ? m.prob_btts : Number((100 - m.prob_btts).toFixed(1));
  const pickProb = m.predicted_winner === 'home' ? m.prob_home : m.predicted_winner === 'away' ? m.prob_away : m.prob_draw;
  const pickName = m.predicted_winner === 'home' ? (home.short || m.home_name) : m.predicted_winner === 'away' ? (away.short || m.away_name) : 'Beraberlik';

  const openMatch = () => {
    onSelectMatch?.({
      ...m,
      id: m.match_id,
      status: played ? 'COMPLETED' : 'UPCOMING',
      is_played: played,
    }, m.gameweek);
  };

  return (
    <>
      <tr className="transition-colors hover:bg-background-tertiary">
        <td className="px-4 py-3">
          <div className="flex min-w-48 flex-col gap-1 text-sm">
            <TeamLine team={home} name={m.home_name} won={played && m.home_score > m.away_score} />
            <TeamLine team={away} name={m.away_name} won={played && m.away_score > m.home_score} />
          </div>
          <div className="mt-1 flex items-center gap-1.5 whitespace-nowrap text-xs tabular-nums text-text-tertiary">
            <span>Hafta {m.gameweek} · {formatIsoDate(m.match_date)}</span>
            <span aria-hidden="true">·</span>
            <OriginLine match={m} />
          </div>
        </td>
        <td className="whitespace-nowrap px-4 py-3 tabular-nums">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-text-primary">{pickName}</span>
            <span className="rounded-sm bg-accent-teal-50 px-1.5 py-0.5 text-xs font-semibold text-accent-teal-800">%{pickProb}</span>
          </div>
          <p className="mt-1 text-xs text-text-tertiary">
            1 %{m.prob_home} · X %{m.prob_draw} · 2 %{m.prob_away}
          </p>
        </td>
        <td className="whitespace-nowrap px-4 py-3 tabular-nums">
          {played ? (
            <>
              <p className="text-sm font-semibold text-text-primary">{m.score}</p>
              <p className="mt-1 text-xs text-text-tertiary">Sonuç {OUTCOME_LABEL[m.actual_result] || '-'}</p>
            </>
          ) : (
            <span className="text-sm text-text-tertiary">-</span>
          )}
        </td>
        <td className="px-4 py-3"><PickCell pick={overPick} prob={overProb} hit={m.hit_over_25} /></td>
        <td className="px-4 py-3"><PickCell pick={bttsPick} prob={bttsProb} hit={m.hit_btts} /></td>
        <td className="whitespace-nowrap px-4 py-3"><HitStatus hit={m.hit_1x2} /></td>
        <td className="whitespace-nowrap px-2 py-3 text-right">
          <div className="flex items-center justify-end gap-0.5">
            <button
              type="button"
              onClick={() => setOpen(v => !v)}
              aria-expanded={open}
              aria-label={open ? 'Tahmin ayrıntılarını gizle' : 'Tahmin ayrıntılarını göster'}
              title="Tahmin ayrıntıları"
              className="cursor-pointer rounded p-1.5 text-text-tertiary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              <ChevronDown size={16} strokeWidth={1.5} className={`transition-transform duration-150 ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
            </button>
            {onSelectMatch && (
              <button
                type="button"
                onClick={openMatch}
                aria-label="Maç detayını aç"
                title="Maç detayını aç"
                className="cursor-pointer rounded p-1.5 text-text-tertiary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
              >
                <ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>
            )}
          </div>
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={7} className="bg-background-secondary px-4 py-3">
            <AuditMatchDetail match={m} />
          </td>
        </tr>
      )}
    </>
  );
}

/** One row per audited match, NBA paper-trading layout: match, pick, score, side predictions, 1X2 result. */
export default function AuditPredictionsTable({ matches, onSelectMatch, emptyText }) {
  return (
    <Card padding="none" className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border-light bg-background-secondary text-xs text-text-tertiary">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium">Maç</th>
              <th scope="col" className="px-4 py-2.5 font-medium">Model tahmini</th>
              <th scope="col" className="px-4 py-2.5 font-medium">Skor</th>
              <th scope="col" className="px-4 py-2.5 font-medium">Alt / üst</th>
              <th scope="col" className="px-4 py-2.5 font-medium">KG</th>
              <th scope="col" className="px-4 py-2.5 font-medium">1X2</th>
              <th scope="col" className="px-2 py-2.5"><span className="sr-only">İşlemler</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-light">
            {matches.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-text-tertiary">{emptyText}</td>
              </tr>
            ) : (
              matches.map(m => <AuditRow key={m.match_id} match={m} onSelectMatch={onSelectMatch} />)
            )}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
