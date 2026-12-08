import { ArrowRight, Info } from 'lucide-react';
import { Badge } from '../common/Badge';
import { Card } from '../common/Card';
import InlineError from '../common/InlineError';
import Skeleton from '../common/Skeleton';
import { probabilityToOdds } from '../../utils/matchModel';

const pct = (value) => (value != null && value !== '' ? `%${value}` : '-');
const num = (value) => (value != null && value !== '' ? value : '-');
const fmt1 = (value) => (value != null && !Number.isNaN(Number(value)) ? Number(value).toFixed(1) : '-');
const signed = (value) => (value > 0 ? `+${value}` : `${value}`);

const seasonLabel = (season) => String(season || '').replace('_', '/');

/** Training basis of a walk-forward prediction: the seasons the model saw, none of them the match's own. */
function basisText(basis) {
  if (basis?.kind !== 'walk_forward' || !basis.trained_seasons?.length) return null;
  const seasons = basis.trained_seasons;
  const span = seasons.length > 1
    ? `${seasonLabel(seasons[0])}-${seasonLabel(seasons[seasons.length - 1])}`
    : seasonLabel(seasons[0]);
  return ` Walk-forward: yalnızca ${span} sezonlarıyla eğitilmiş modelden; ${seasonLabel(basis.season)} sezonu eğitimde yok.`;
}

/** One-line notice above the prediction: model output, not market odds. */
function ModelNotice({ isCompleted, basis }) {
  return (
    <p className="flex items-start gap-2 rounded border border-border-light bg-background-primary px-4 py-2.5 text-sm text-text-secondary shadow-sm">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent-teal" strokeWidth={1.5} aria-hidden="true" />
      <span>
        Bunlar model tahminidir, gerçek bahis oranlarını ifade etmez.
        {isCompleted && ' Maç öncesi verilerle üretilmiştir; sonuçla karşılaştırmak içindir.'}
        {isCompleted && basisText(basis)}
      </span>
    </p>
  );
}

function SkillDot({ skill }) {
  const isModel = skill === 'model';
  const label = isModel
    ? 'Model'
    : skill === 'heuristic_from_saves'
      ? 'Türetilmiş'
      : 'Lig ortalaması';
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-text-tertiary">
      <span className={`h-1.5 w-1.5 rounded-full ${isModel ? 'bg-status-success' : 'bg-text-muted'}`} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

function Stat({ label, value, meta, size = 'lg', highlight = false }) {
  return (
    <div className="min-w-0 px-3 py-1 text-center">
      <span className="block truncate text-sm text-text-tertiary">{label}</span>
      <span className={`my-1 block font-semibold tabular-nums ${highlight ? 'text-accent-teal' : 'text-text-primary'} ${size === 'lg' ? 'text-2xl' : 'text-lg'}`}>
        {value}
      </span>
      {meta && <span className="block text-xs tabular-nums text-text-tertiary">{meta}</span>}
    </div>
  );
}

function CountRow({ title, detail, value, meta, skill }) {
  return (
    <div className="flex items-center justify-between gap-4 px-4 py-3">
      <div className="min-w-0 space-y-0.5">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
          <span className="text-sm font-medium text-text-primary">{title}</span>
          {skill && <SkillDot skill={skill} />}
        </div>
        <span className="block truncate text-xs text-text-tertiary">{detail}</span>
      </div>
      <div className="shrink-0 text-right">
        <span className="block text-sm font-semibold tabular-nums text-text-primary">{value}</span>
        {meta && <span className="block text-xs tabular-nums text-text-tertiary">{meta}</span>}
      </div>
    </div>
  );
}

export default function MatchPredictionTab({
  prediction,
  loadingPrediction,
  homeTeam,
  awayTeam,
  onOpenTab,
  failed = false,
  onRetry,
  isCompleted = false,
}) {
  if (loadingPrediction || (!prediction && !failed)) {
    return (
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12" role="status" aria-label="Tahminler yükleniyor">
        <div className="space-y-4 lg:col-span-7">
          <Skeleton className="h-52 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
        <div className="space-y-4 lg:col-span-5">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  }

  if (!prediction) {
    return (
      <div className="mx-auto max-w-2xl">
        <InlineError
          title="Tahminler alınamadı"
          message={isCompleted
            ? 'Bu maç için kayıtlı model tahmini yok veya sunucuya ulaşılamadı.'
            : 'Model bu maç için tahmin üretemedi veya sunucuya ulaşılamadı.'}
          onRetry={onRetry}
        />
      </div>
    );
  }

  const outcome = prediction.outcome || {};
  const goals = prediction.goals || {};
  const expectedTotal = goals.expected_total_goals
    ?? (goals.expected_home_goals != null && goals.expected_away_goals != null
      ? (Number(goals.expected_home_goals) + Number(goals.expected_away_goals)).toFixed(2)
      : null);

  const maxOutcome = Math.max(
    Number(outcome.home_win_pct) || 0,
    Number(outcome.draw_pct) || 0,
    Number(outcome.away_win_pct) || 0,
  );
  const bttsGated = goals.btts_source === 'baseline' || goals.btts_pct == null;

  const analysis = prediction.lineup_analysis;
  const impact = analysis?.lineup_impact;

  const countRows = [
    prediction.offsides && {
      key: 'offsides',
      title: 'Ofsayt',
      detail: prediction.offsides.expected_total >= 3.6 ? 'Yüksek savunma hattı beklentisi' : 'Derin blok beklentisi',
      value: `${num(prediction.offsides.expected_total)} ofsayt`,
      meta: prediction.offsides.prob_over_3_5_pct != null ? `3.5 üst ${pct(prediction.offsides.prob_over_3_5_pct)}` : null,
      skill: prediction.offsides.model_skill,
    },
    prediction.corners && {
      key: 'corners',
      title: 'Korner',
      detail: `${homeTeam.short || homeTeam.name}: ${num(prediction.corners.expected_home)} · ${awayTeam.short || awayTeam.name}: ${num(prediction.corners.expected_away)}`,
      value: `${num(prediction.corners.expected_total)} korner`,
      meta: `9.5 üst ${pct(prediction.corners.prob_over_9_5_pct)}`,
      skill: prediction.corners.model_skill,
    },
    prediction.cards && {
      key: 'cards',
      title: 'Kart ve disiplin',
      detail: `Hakem: ${prediction.referee?.name || 'belirtilmedi'}${prediction.referee?.avg_cards != null ? ` (${prediction.referee.avg_cards} kart/maç)` : ''}`,
      value: `${num(prediction.cards.expected_total)} kart`,
      meta: `3.5 üst ${pct(prediction.cards.prob_over_3_5_pct)}`,
      skill: prediction.cards.model_skill,
    },
    prediction.shots && {
      key: 'shots',
      title: 'Toplam şut',
      detail: prediction.shots.expected_home != null
        ? `${homeTeam.short || homeTeam.name} ${num(prediction.shots.expected_home)} · ${awayTeam.short || awayTeam.name} ${num(prediction.shots.expected_away)}`
        : 'Toplam maç şut beklentisi',
      value: `${num(prediction.shots.expected_total)} şut`,
      meta: prediction.shots.prob_over_24_5_pct != null ? `24.5 üst ${pct(prediction.shots.prob_over_24_5_pct)}` : 'tahmin',
      skill: prediction.shots.model_skill,
    },
    prediction.saves && {
      key: 'saves',
      title: 'Kurtarış',
      detail: `${homeTeam.short || homeTeam.name} ${num(prediction.saves.expected_home)} · ${awayTeam.short || awayTeam.name} ${num(prediction.saves.expected_away)}`,
      value: `${num(prediction.saves.expected_total)} kurtarış`,
      meta: 'kaleci beklentisi',
      skill: prediction.saves.model_skill,
    },
  ].filter(Boolean);

  // Place active skill-gated models before baseline reference averages.
  countRows.sort((a, b) => Number(b.skill === 'model') - Number(a.skill === 'model'));

  return (
    <div className="space-y-4 animate-fade-in">
    <ModelNotice isCompleted={isCompleted} basis={prediction.prediction_basis} />
    <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
      {/* Primary column: 1X2 and goals */}
      <div className="space-y-4 lg:col-span-7">
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-text-primary">1X2 olasılıkları</h2>
            <div className="flex items-center gap-2">
              {prediction.favorite_label && <Badge variant="primary">Favori: {prediction.favorite_label}</Badge>}
            </div>
          </div>

          {prediction.model_note && <p className="text-sm text-text-secondary">{prediction.model_note}</p>}

          <div className="grid grid-cols-3 divide-x divide-border-light">
            <Stat
              label={homeTeam.short || homeTeam.name}
              value={pct(outcome.home_win_pct)}
              meta={`1 · oran ${probabilityToOdds(outcome.home_win_pct)}`}
              highlight={Number(outcome.home_win_pct) === maxOutcome && maxOutcome > 0}
            />
            <Stat
              label="Beraberlik"
              value={pct(outcome.draw_pct)}
              meta={`X · oran ${probabilityToOdds(outcome.draw_pct)}`}
              highlight={Number(outcome.draw_pct) === maxOutcome && maxOutcome > 0}
            />
            <Stat
              label={awayTeam.short || awayTeam.name}
              value={pct(outcome.away_win_pct)}
              meta={`2 · oran ${probabilityToOdds(outcome.away_win_pct)}`}
              highlight={Number(outcome.away_win_pct) === maxOutcome && maxOutcome > 0}
            />
          </div>

          <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full bg-background-tertiary" aria-hidden="true">
            <div style={{ width: `${outcome.home_win_pct || 0}%` }} className="h-full bg-accent-teal transition-all duration-300" />
            <div style={{ width: `${outcome.draw_pct || 0}%` }} className="h-full bg-status-draw transition-all duration-300" />
            <div style={{ width: `${outcome.away_win_pct || 0}%` }} className="h-full bg-text-tertiary transition-all duration-300" />
          </div>
        </Card>

        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-text-primary">Gol beklentisi</h2>
            <span className="text-sm tabular-nums text-text-tertiary">
              Toplam beklenen gol <strong className="font-semibold text-text-primary">{num(expectedTotal)}</strong>
            </span>
          </div>

          <div className="flex justify-between gap-4 text-sm text-text-secondary">
            <span className="truncate">
              {homeTeam.name}: <strong className="font-semibold tabular-nums text-text-primary">{num(goals.expected_home_goals)}</strong>
            </span>
            <span className="truncate text-right">
              {awayTeam.name}: <strong className="font-semibold tabular-nums text-text-primary">{num(goals.expected_away_goals)}</strong>
            </span>
          </div>

          <div className="grid grid-cols-2 divide-border-light border-t border-border-light pt-4 sm:grid-cols-4 sm:divide-x">
            <Stat size="md" label="1.5 üst" value={pct(goals['over_1.5']?.pct)} meta={`oran ${probabilityToOdds(goals['over_1.5']?.pct)}`} />
            <Stat size="md" label="2.5 üst" value={pct(outcome.over_2_5_goals_pct)} meta={`oran ${probabilityToOdds(outcome.over_2_5_goals_pct)}`} />
            <Stat size="md" label="3.5 üst" value={pct(goals['over_3.5']?.pct)} meta={`oran ${probabilityToOdds(goals['over_3.5']?.pct)}`} />
            <Stat
              size="md"
              label="KG var"
              value={pct(goals.btts_pct)}
              meta={bttsGated ? 'Eşik kapalı' : `oran ${probabilityToOdds(goals.btts_pct)}`}
            />
          </div>

          {goals.team_totals && (
            <div className="space-y-3 border-t border-border-light pt-4">
              <h3 className="text-sm font-semibold text-text-primary">Takım gol baremleri</h3>

              <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
                {['home', 'away'].map((side) => {
                  const teamData = goals.team_totals[side];
                  const teamObj = side === 'home' ? homeTeam : awayTeam;
                  if (!teamData) return null;

                  return (
                    <div key={side} className="min-w-0 space-y-2">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="truncate text-sm font-medium text-text-primary">{teamObj.name}</span>
                        <span className="shrink-0 text-xs tabular-nums text-text-tertiary">λ {teamData.expected_goals}</span>
                      </div>
                      <ul className="divide-y divide-border-light text-sm">
                        {Object.entries(teamData.lines).map(([lineStr, lineData]) => (
                          <li key={lineStr} className="flex items-center justify-between gap-2 py-1.5 text-text-secondary">
                            <span className="tabular-nums">{lineStr} üst</span>
                            <span className="flex items-center gap-2 tabular-nums">
                              <span className="text-text-primary">%{lineData.over_pct}</span>
                              <span className="text-xs text-text-tertiary">oran {probabilityToOdds(lineData.over_pct)}</span>
                              <span className="text-xs text-text-tertiary">alt %{lineData.under_pct}</span>
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Secondary column: lineup impact and count predictions */}
      <div className="space-y-4 lg:col-span-5">
        {analysis && (
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-text-primary">İlk 11 ve kadro etkisi</h2>
              <span className="inline-flex items-center gap-1.5 text-xs text-text-tertiary">
                <span className={`h-1.5 w-1.5 rounded-full ${analysis.is_official ? 'bg-status-success' : 'bg-text-muted'}`} aria-hidden="true" />
                <span>{analysis.status_label || (analysis.is_official ? 'Resmi kadrolar' : 'Muhtemel 11')}</span>
              </span>
            </div>

            <div className="grid grid-cols-2 divide-x divide-border-light">
              {[
                { team: homeTeam, xi: analysis.home_xi },
                { team: awayTeam, xi: analysis.away_xi },
              ].map(({ team, xi }, idx) => (
                <div key={idx} className="min-w-0 px-3 text-center">
                  <span className="block truncate text-xs text-text-tertiary">{team.short || team.name}</span>
                  <span className="mt-0.5 block text-xl font-semibold tabular-nums text-text-primary">
                    {fmt1(xi?.team_overall)}
                    <span className="text-xs font-normal text-text-tertiary"> / 10</span>
                  </span>
                  <span className="mt-0.5 block text-xs tabular-nums text-text-tertiary">
                    Hücum {fmt1(xi?.team_attack)} · Savunma {fmt1(xi?.team_defense)}
                  </span>
                </div>
              ))}
            </div>

            {impact && (
              <div className="space-y-1.5 border-t border-border-light pt-3 text-xs">
                <div className="flex items-center justify-between gap-3 tabular-nums">
                  <span className="text-text-tertiary">Gol beklentisi deltası</span>
                  <span className="font-semibold text-text-primary">
                    {signed(impact.delta_home_goals)} / {signed(impact.delta_away_goals)}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-3 tabular-nums">
                  <span className="text-text-tertiary">Kart beklentisi deltası</span>
                  <span className={`font-semibold ${impact.delta_cards > 0 ? 'text-status-warning-text' : 'text-text-primary'}`}>
                    {signed(impact.delta_cards)}
                  </span>
                </div>
                {impact.summary_text && (
                  <p className="pt-1 text-text-secondary">{impact.summary_text}</p>
                )}
              </div>
            )}

            {onOpenTab && (
              <div className="border-t border-border-light pt-3">
                <button
                  type="button"
                  onClick={() => onOpenTab('lineups')}
                  className="inline-flex cursor-pointer items-center gap-1.5 text-sm font-medium text-text-link transition-colors hover:text-text-linkHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                >
                  <span>Kadroları incele</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                </button>
              </div>
            )}
          </Card>
        )}

        {countRows.length > 0 && (
          <Card padding="none" className="divide-y divide-border-light">
            <div className="flex items-center justify-between gap-2 px-4 py-3">
              <h2 className="text-sm font-semibold text-text-primary">Sayısal tahminler</h2>
              <span className="text-xs text-text-tertiary">Yetenek kapısına göre</span>
            </div>
            {countRows.map((row) => (
              <CountRow
                key={row.key}
                title={row.title}
                detail={row.detail}
                value={row.value}
                meta={row.meta}
                skill={row.skill}
              />
            ))}
          </Card>
        )}
      </div>
    </div>
    </div>
  );
}
