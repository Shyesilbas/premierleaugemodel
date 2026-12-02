import { Badge } from '../common/Badge';
import { Card } from '../common/Card';
import InlineError from '../common/InlineError';
import Skeleton from '../common/Skeleton';
import { Tabs } from '../common/Tabs';

const SUB_TABS = [
  { id: 'outcome', label: 'Maç sonucu (1X2)' },
  { id: 'goals', label: 'Goller ve piyasalar' },
  { id: 'stats', label: 'Diğer istatistikler' },
];

const pct = (value) => (value != null && value !== '' ? `%${value}` : '-');
const num = (value) => (value != null && value !== '' ? value : '-');

function Stat({ label, value, meta, size = 'lg' }) {
  return (
    <div className="min-w-0 px-3 py-1 text-center">
      <span className="block truncate text-sm text-text-tertiary">{label}</span>
      <span className={`my-1 block font-semibold tabular-nums text-text-primary ${size === 'lg' ? 'text-2xl' : 'text-lg'}`}>{value}</span>
      {meta && <span className="block text-xs text-text-tertiary">{meta}</span>}
    </div>
  );
}

function StatRow({ title, detail, value, meta }) {
  return (
    <div className="flex items-center justify-between gap-4 px-4 py-3">
      <div className="min-w-0">
        <span className="block text-sm font-medium text-text-primary">{title}</span>
        <span className="block truncate text-sm text-text-tertiary">{detail}</span>
      </div>
      <div className="shrink-0 text-right">
        <span className="block text-base font-semibold tabular-nums text-text-primary">{value}</span>
        <span className="block text-xs tabular-nums text-text-tertiary">{meta}</span>
      </div>
    </div>
  );
}

export default function MatchPredictionTab({ prediction, loadingPrediction, predSubTab, setPredSubTab, homeTeam, awayTeam, failed = false, onRetry }) {
  const containerClass = 'mx-auto max-w-2xl space-y-4';

  if (loadingPrediction || (!prediction && !failed)) {
    return (
      <div className={containerClass} role="status" aria-label="Tahminler yükleniyor">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (!prediction) {
    return (
      <div className={containerClass}>
        <InlineError title="Tahminler alınamadı" message="Model bu maç için tahmin üretemedi veya sunucuya ulaşılamadı." onRetry={onRetry} />
      </div>
    );
  }

  const goals = prediction.goals || {};
  const expectedTotal = goals.expected_total_goals
    ?? (goals.expected_home_goals != null && goals.expected_away_goals != null
      ? (Number(goals.expected_home_goals) + Number(goals.expected_away_goals)).toFixed(2)
      : null);

  return (
    <div className={containerClass}>
      <Tabs variant="segmented" items={SUB_TABS} activeKey={predSubTab} onChange={setPredSubTab} ariaLabel="Tahmin kategorileri" />

      {predSubTab === 'outcome' && (
        <Card className="animate-fade-in space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-text-primary">1X2 olasılık dağılımı</h3>
            {prediction.favorite_label && <Badge variant="primary">Favori: {prediction.favorite_label}</Badge>}
          </div>

          {prediction.model_note && <p className="text-sm text-text-secondary">{prediction.model_note}</p>}

          <div className="grid grid-cols-3 divide-x divide-border-light">
            <Stat label={homeTeam.name} value={pct(prediction.outcome?.home_win_pct)} meta="1 (ev sahibi)" />
            <Stat label="Beraberlik" value={pct(prediction.outcome?.draw_pct)} meta="X" />
            <Stat label={awayTeam.name} value={pct(prediction.outcome?.away_win_pct)} meta="2 (deplasman)" />
          </div>

          <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full bg-background-tertiary" aria-hidden="true">
            <div style={{ width: `${prediction.outcome?.home_win_pct || 0}%` }} className="h-full bg-accent-teal" />
            <div style={{ width: `${prediction.outcome?.draw_pct || 0}%` }} className="h-full bg-status-draw" />
            <div style={{ width: `${prediction.outcome?.away_win_pct || 0}%` }} className="h-full bg-text-tertiary" />
          </div>
        </Card>
      )}

      {predSubTab === 'goals' && (
        <Card className="animate-fade-in space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-text-primary">Gol beklentisi ve olasılıklar</h3>
            <span className="text-sm tabular-nums text-text-tertiary">
              Toplam beklenen gol <strong className="font-semibold text-text-primary">{num(expectedTotal)}</strong>
            </span>
          </div>

          <div className="flex justify-between gap-4 text-sm text-text-secondary">
            <span className="truncate">{homeTeam.name}: <strong className="font-semibold tabular-nums text-text-primary">{num(goals.expected_home_goals)}</strong></span>
            <span className="truncate text-right">{awayTeam.name}: <strong className="font-semibold tabular-nums text-text-primary">{num(goals.expected_away_goals)}</strong></span>
          </div>

          <div className="grid grid-cols-2 divide-border-light border-t border-border-light pt-4 sm:grid-cols-4 sm:divide-x">
            <Stat size="md" label="1.5 üst" value={pct(goals['over_1.5']?.pct)} />
            <Stat size="md" label="2.5 üst" value={pct(prediction.outcome?.over_2_5_goals_pct)} />
            <Stat size="md" label="3.5 üst" value={pct(goals['over_3.5']?.pct)} />
            <Stat size="md" label="KG var" value={pct(goals.btts_pct)} />
          </div>

          {goals.team_totals && (
            <div className="space-y-3 border-t border-border-light pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-semibold text-text-primary">Takım gol baremleri</h4>
                <span className="text-xs text-text-tertiary">Ana çizgi piyasa baremidir</span>
              </div>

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
                        {Object.entries(teamData.lines).map(([lineStr, lineData]) => {
                          const isPrimary = Number(lineStr) === teamData.primary_line;
                          return (
                            <li
                              key={lineStr}
                              className={`flex items-center justify-between gap-2 py-1.5 ${isPrimary ? 'font-medium text-text-primary' : 'text-text-secondary'}`}
                            >
                              <span className="flex items-center gap-1.5 tabular-nums">
                                {lineStr} üst
                                {isPrimary && <span className="h-1.5 w-1.5 rounded-full bg-accent-teal" aria-label="Ana çizgi" />}
                              </span>
                              <span className="flex items-center gap-2 tabular-nums">
                                <span className="text-text-primary">%{lineData.over_pct}</span>
                                <span className="text-xs text-text-tertiary">{lineData.fair_odds_over}</span>
                                <span className="text-xs text-text-tertiary">alt %{lineData.under_pct}</span>
                              </span>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </Card>
      )}

      {predSubTab === 'stats' && (
        <Card padding="none" className="animate-fade-in divide-y divide-border-light">
          {prediction.corners && (
            <StatRow
              title="Korner"
              detail={`${homeTeam.short || homeTeam.name}: ${num(prediction.corners.expected_home)} · ${awayTeam.short || awayTeam.name}: ${num(prediction.corners.expected_away)}`}
              value={`${num(prediction.corners.expected_total)} korner`}
              meta={`9.5 üst ${pct(prediction.corners.prob_over_9_5_pct)}`}
            />
          )}
          {prediction.cards && (
            <StatRow
              title="Kart ve disiplin"
              detail={`Hakem: ${prediction.referee?.name || 'belirtilmedi'}${prediction.referee?.avg_cards != null ? ` (${prediction.referee.avg_cards} kart/maç)` : ''}`}
              value={`${num(prediction.cards.expected_total)} kart`}
              meta={`3.5 üst ${pct(prediction.cards.prob_over_3_5_pct)}`}
            />
          )}
          {prediction.saves && (
            <StatRow
              title="Şut ve kurtarış"
              detail={`Kurtarış: ${homeTeam.short || homeTeam.name} ${num(prediction.saves.expected_home)} · ${awayTeam.short || awayTeam.name} ${num(prediction.saves.expected_away)}`}
              value={`${num(prediction.shots?.expected_total)} şut`}
              meta={`${num(prediction.saves.expected_total)} kaleci kurtarışı`}
            />
          )}
          {prediction.throws && (
            <StatRow
              title="Taç ve ofsayt"
              detail={prediction.offsides?.expected_total != null
                ? (prediction.offsides.expected_total >= 3.6 ? 'Yüksek savunma hattı beklentisi' : 'Derin blok beklentisi')
                : 'Ofsayt beklentisi yok'}
              value={`${num(prediction.throws.expected_total)} taç`}
              meta={`${num(prediction.offsides?.expected_total)} ofsayt`}
            />
          )}
        </Card>
      )}
    </div>
  );
}
