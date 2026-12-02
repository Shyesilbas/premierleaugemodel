import { TrendingUp } from 'lucide-react';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';
import Skeleton from '../common/Skeleton';
import { SegmentedControl } from '../common/Tabs';

const odd = (value) => (value ? value.toFixed(2) : '-');

function OddStat({ label, value, open, meta }) {
  return (
    <div className="min-w-0 px-3 py-1 text-center">
      <span className="block truncate text-sm text-text-tertiary">{label}</span>
      <span className="my-1 block text-2xl font-semibold tabular-nums text-text-primary">{odd(value)}</span>
      {meta && <span className="block text-xs text-text-tertiary">{meta}</span>}
      {open ? <span className="block text-xs tabular-nums text-text-tertiary">Açılış {open.toFixed(2)}</span> : null}
    </div>
  );
}

function SmallOdd({ label, value, open }) {
  return (
    <div className="min-w-0 px-3 py-1 text-center">
      <span className="block truncate text-sm text-text-tertiary">{label}</span>
      <span className="my-0.5 block text-lg font-semibold tabular-nums text-text-primary">{odd(value)}</span>
      {open ? <span className="block text-xs tabular-nums text-text-tertiary">Açılış {open.toFixed(2)}</span> : null}
    </div>
  );
}

function LineRow({ title, detail, over, under }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <div className="min-w-0">
        <span className="block text-sm font-medium text-text-primary">{title}</span>
        <span className="block text-sm text-text-tertiary">{detail}</span>
      </div>
      <div className="shrink-0 text-right text-sm tabular-nums">
        <span className="block font-semibold text-text-primary">Üst {over.toFixed(2)}</span>
        {under ? <span className="block text-text-tertiary">Alt {under.toFixed(2)}</span> : null}
      </div>
    </div>
  );
}

export default function MatchOddsTab({ loadingOdds, oddsData, selectedBookmaker, setSelectedBookmaker, homeTeam, awayTeam }) {
  if (loadingOdds) {
    return (
      <div className="mx-auto max-w-2xl space-y-4" role="status" aria-label="Oranlar yükleniyor">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }

  if (oddsData.length === 0) {
    return (
      <EmptyState
        icon={TrendingUp}
        title="Oran verisi yok"
        description="Bu karşılaşma için kaydedilmiş bahis piyasası oranı bulunmuyor. Oranlar şu anda 2026/27 sezonunda tamamlanan maçlar için aktiftir."
      />
    );
  }

  const currentBm = oddsData.find(b => b.bookmaker === selectedBookmaker) || oddsData[0];

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <SegmentedControl
        ariaLabel="Bahis şirketi"
        value={currentBm.bookmaker}
        onChange={setSelectedBookmaker}
        items={oddsData.map(bm => ({ id: bm.bookmaker, label: bm.bookmaker }))}
      />

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-text-primary">Maç sonucu (kapanış oranları)</h3>
          <span className="text-sm text-text-tertiary">{currentBm.bookmaker}</span>
        </div>
        <div className="grid grid-cols-3 divide-x divide-border-light">
          <OddStat label={homeTeam.name} value={currentBm.home_last_seen} open={currentBm.home_open} meta="1 (ev sahibi)" />
          <OddStat label="Beraberlik" value={currentBm.draw_last_seen} open={currentBm.draw_open} meta="X" />
          <OddStat label={awayTeam.name} value={currentBm.away_last_seen} open={currentBm.away_open} meta="2 (deplasman)" />
        </div>
      </Card>

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-text-primary">Gol ve karşılıklı gol oranları</h3>
          <span className="text-sm text-text-tertiary">Piyasa kapanışı</span>
        </div>
        <div className="grid grid-cols-2 gap-y-3 sm:grid-cols-4 sm:divide-x sm:divide-border-light">
          <SmallOdd label="2.5 üst" value={currentBm.over_25_last_seen} open={currentBm.over_25_open} />
          <SmallOdd label="2.5 alt" value={currentBm.under_25_last_seen} open={currentBm.under_25_open} />
          <SmallOdd label="KG var" value={currentBm.btts_yes_last_seen} open={currentBm.btts_yes_open} />
          <SmallOdd label="KG yok" value={currentBm.btts_no_last_seen} open={currentBm.btts_no_open} />
        </div>
      </Card>

      {(currentBm.corners_over_last_seen || currentBm.cards_over_last_seen) && (
        <Card className="space-y-2">
          <h3 className="text-sm font-semibold text-text-primary">Korner ve kart piyasaları</h3>
          <div className="divide-y divide-border-light">
            {currentBm.corners_over_last_seen && (
              <LineRow title="9.5 korner" detail="Kapanış çizgisi" over={currentBm.corners_over_last_seen} under={currentBm.corners_under_last_seen} />
            )}
            {currentBm.cards_over_last_seen && (
              <LineRow title="4.5 kart" detail="Disiplin piyasası" over={currentBm.cards_over_last_seen} under={currentBm.cards_under_last_seen} />
            )}
          </div>
        </Card>
      )}

      <Card padding="none" className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-border-light px-4 py-3">
          <h3 className="text-sm font-semibold text-text-primary">Tüm sağlayıcıların kapanış oranları</h3>
          <span className="text-sm tabular-nums text-text-tertiary">{oddsData.length} sağlayıcı</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border-light bg-background-secondary text-xs text-text-tertiary">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">Bahis şirketi</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">1</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">X</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">2</th>
                <th scope="col" className="px-3 py-2.5 text-right font-medium">2.5 üst</th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">KG var</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-light tabular-nums">
              {oddsData.map(b => {
                const active = b.bookmaker === currentBm.bookmaker;
                return (
                  <tr key={b.bookmaker} className={active ? 'bg-accent-teal-50 text-accent-teal-800' : 'text-text-primary transition-colors hover:bg-background-tertiary'}>
                    <td className="px-4 py-2.5 font-medium">{b.bookmaker}</td>
                    <td className="px-3 py-2.5 text-right">{odd(b.home_last_seen)}</td>
                    <td className="px-3 py-2.5 text-right">{odd(b.draw_last_seen)}</td>
                    <td className="px-3 py-2.5 text-right">{odd(b.away_last_seen)}</td>
                    <td className="px-3 py-2.5 text-right">{odd(b.over_25_last_seen)}</td>
                    <td className="px-4 py-2.5 text-right">{odd(b.btts_yes_last_seen)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
