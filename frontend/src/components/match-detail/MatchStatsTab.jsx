import { BarChart3 } from 'lucide-react';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';

const MISSING = 'Veri yok';

function StatRow({ item, calcBarWidths }) {
  const { homePct, awayPct } = calcBarWidths(item);
  const hVal = item.home !== undefined ? item.home : '-';
  const aVal = item.away !== undefined ? item.away : '-';
  const suffix = item.suffix || '';
  const isNotFound = (hVal === MISSING && aVal === MISSING) || Boolean(item.notFound);
  const hNum = Number(hVal);
  const aNum = Number(aVal);
  const comparable = !isNotFound && Number.isFinite(hNum) && Number.isFinite(aNum) && hNum !== aNum;
  const homeLeads = comparable && hNum > aNum;
  const awayLeads = comparable && aNum > hNum;
  const show = (value) => (value === MISSING ? <span className="text-text-tertiary">yok</span> : `${value}${suffix}`);

  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-2 text-xs">
        <span className={`min-w-10 tabular-nums ${homeLeads ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>{show(hVal)}</span>
        <span className={`truncate text-center font-medium ${item.isXg || item.label?.includes('xG') ? 'text-text-primary' : 'text-text-tertiary'}`}>{item.label}</span>
        <span className={`min-w-10 text-right tabular-nums ${awayLeads ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>{show(aVal)}</span>
      </div>
      {isNotFound ? (
        <div className="h-1.5 rounded-full bg-background-tertiary" title="Veri bulunamadı" />
      ) : (
        <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full bg-background-tertiary">
          <div style={{ width: `${homePct}%` }} className={`h-full rounded-l-full transition-all duration-300 ${homeLeads ? 'bg-accent-teal' : 'bg-border'}`} />
          <div style={{ width: `${awayPct}%` }} className={`h-full rounded-r-full transition-all duration-300 ${awayLeads ? 'bg-accent-teal' : 'bg-border'}`} />
        </div>
      )}
    </div>
  );
}

export default function MatchStatsTab({ teamStats, homeTeam, awayTeam, calcBarWidths }) {
  if (teamStats.length === 0) {
    return (
      <EmptyState
        icon={BarChart3}
        title="Takım istatistiği yok"
        description="Bu karşılaşma için takım istatistikleri henüz bulunmuyor."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-lg font-semibold text-text-primary">Takım karşılaştırması</h2>
          <p className="text-sm text-text-tertiary">İki takımın maç boyunca ürettiği metrikler; önde olan taraf vurgulanır.</p>
        </div>
        <div className="flex items-center gap-2 text-sm font-medium text-text-secondary">
          <img src={homeTeam.badge} alt="" className="h-4 w-4 object-contain" />
          <span>{homeTeam.short || homeTeam.name}</span>
          <span className="text-text-muted">vs</span>
          <span>{awayTeam.short || awayTeam.name}</span>
          <img src={awayTeam.badge} alt="" className="h-4 w-4 object-contain" />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {teamStats.map((cat, catIdx) => (
          <Card key={catIdx} className="space-y-3.5">
            <div className="flex items-center justify-between border-b border-border-light pb-3">
              <h3 className="text-sm font-semibold text-text-primary">{cat.category}</h3>
              <span className="text-xs tabular-nums text-text-tertiary">{cat.items.length} metrik</span>
            </div>
            {cat.items.map((item, itemIdx) => (
              <StatRow key={itemIdx} item={item} calcBarWidths={calcBarWidths} />
            ))}
          </Card>
        ))}
      </div>
    </div>
  );
}
