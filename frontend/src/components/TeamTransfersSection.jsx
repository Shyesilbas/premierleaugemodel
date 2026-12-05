import { useState, useEffect, useMemo } from 'react';
import { ChevronDown, Search, ArrowLeftRight } from 'lucide-react';
import { getTeamTransfers } from '../services/teamService';
import { formatSeasonLabel } from '../utils/dateFormatters';
import Skeleton from './common/Skeleton';
import InlineError from './common/InlineError';
import EmptyState from './common/EmptyState';
import { SegmentedControl } from './common/Tabs';

const TRANSFER_TYPES = [
  { value: 'all', label: 'Tüm türler' },
  { value: 'Bonservis', label: 'Bonservisli' },
  { value: 'Kiralık', label: 'Kiralık' },
  { value: 'Kiradan Geri Dönüş', label: 'Kiradan dönüş' },
  { value: 'Serbest', label: 'Serbest / bedelsiz' },
  { value: 'Altyapı', label: 'Altyapı terfisi' },
];

const FIELD_CLASS = 'h-10 rounded border border-border bg-background-primary text-sm text-text-primary transition-colors duration-150 ease-out hover:border-card-border-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus';

function StatusDot({ tone }) {
  const tones = { success: 'bg-status-success', muted: 'bg-text-muted' };
  return <span aria-hidden="true" className={`inline-block w-1.5 h-1.5 rounded-full shrink-0 ${tones[tone]}`} />;
}

function KpiCell({ label, value, meta, tone = 'default' }) {
  return (
    <div className="bg-background-primary p-3 sm:p-4 flex flex-col gap-1 min-w-0">
      <span className="text-xs text-text-secondary truncate">{label}</span>
      <span className={`text-xl font-semibold tabular-nums ${tone === 'positive' ? 'text-status-success-text' : 'text-text-primary'}`}>
        {value}
      </span>
      <span className="text-xs text-text-tertiary truncate">{meta}</span>
    </div>
  );
}

function TransfersSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Yükleniyor">
      <Skeleton className="h-20 w-full" />
      <Skeleton className="h-10 w-full" />
      {Array.from({ length: 6 }).map((_, i) => (
        <Skeleton key={i} className="h-12 w-full" />
      ))}
    </div>
  );
}

export default function TeamTransfersSection({ teamId, season = '2026_27', onSelectPlayer }) {
  const [result, setResult] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [directionFilter, setDirectionFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [searchTerm, setSearchTerm] = useState('');

  const effectiveSeason = season === 'all' ? '2026_27' : season;
  const requestKey = `${teamId}:${effectiveSeason}:${reloadKey}`;

  useEffect(() => {
    if (!teamId) return undefined;
    let isMounted = true;

    getTeamTransfers(teamId, effectiveSeason)
      .then(resData => {
        if (isMounted) setResult({ key: requestKey, data: resData, error: false });
      })
      .catch(err => {
        console.error('Failed to load team transfers:', err);
        if (isMounted) setResult({ key: requestKey, data: null, error: true });
      });

    return () => {
      isMounted = false;
    };
  }, [teamId, effectiveSeason, requestKey]);

  const settled = result?.key === requestKey;
  const loading = Boolean(teamId && !settled);
  const error = settled && result.error;
  const data = settled ? result.data : null;

  const summary = data?.summary;

  const allTransfers = useMemo(() => {
    const list = [...(data?.arrivals || []), ...(data?.departures || [])];
    list.sort((a, b) => (b.date || '').localeCompare(a.date || ''));
    return list;
  }, [data]);

  const arrivalsCount = allTransfers.filter(t => t.direction === 'in').length;
  const departuresCount = allTransfers.length - arrivalsCount;

  const filteredTransfers = useMemo(() => {
    const query = searchTerm.toLowerCase().trim();
    return allTransfers.filter(item => {
      if (directionFilter !== 'all' && item.direction !== directionFilter) return false;
      if (typeFilter !== 'all' && item.transfer_type !== typeFilter) return false;
      if (query) {
        const inPlayer = (item.player_name || '').toLowerCase().includes(query);
        const inClub = (item.counterpart_club_name || '').toLowerCase().includes(query);
        if (!inPlayer && !inClub) return false;
      }
      return true;
    });
  }, [allTransfers, directionFilter, typeFilter, searchTerm]);

  if (loading) return <TransfersSkeleton />;

  if (error) {
    return <InlineError message="Transfer geçmişi yüklenemedi." onRetry={() => setReloadKey(k => k + 1)} />;
  }

  const seasonLabel = season && season !== 'all' ? `${formatSeasonLabel(season, '/')} sezonu` : 'Tüm sezonlar';
  const positive = summary && summary.net_balance_eur >= 0;

  return (
    <div className="flex flex-col gap-6">
      {summary && (
        <section
          aria-label="Transfer özeti"
          className="grid grid-cols-2 lg:grid-cols-4 gap-px bg-border border border-border rounded overflow-hidden"
        >
          <KpiCell label="Harcama" value={summary.total_spent_formatted} meta={`${summary.arrivals_count} gelen oyuncu`} />
          <KpiCell label="Gelir" value={summary.total_income_formatted} meta={`${summary.departures_count} giden oyuncu`} />
          <KpiCell
            label="Net bilanço"
            value={summary.net_balance_formatted}
            meta={positive ? 'Pozitif bakiye' : 'Yatırım ağırlıklı'}
            tone={positive ? 'positive' : 'default'}
          />
          <KpiCell
            label="Toplam hareket"
            value={summary.arrivals_count + summary.departures_count}
            meta={seasonLabel}
          />
        </section>
      )}

      <section aria-label="Transfer listesi" className="flex flex-col gap-3">
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-3">
          <SegmentedControl
            ariaLabel="Yön filtresi"
            value={directionFilter}
            onChange={setDirectionFilter}
            items={[
              { id: 'all', label: 'Tümü', count: allTransfers.length },
              { id: 'in', label: 'Gelenler', count: arrivalsCount },
              { id: 'out', label: 'Gidenler', count: departuresCount },
            ]}
          />

          <div className="flex items-end gap-2">
            <div className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-none">
              <label htmlFor="transfer-type" className="text-xs text-text-secondary">Transfer türü</label>
              <div className="relative">
                <select
                  id="transfer-type"
                  value={typeFilter}
                  onChange={e => setTypeFilter(e.target.value)}
                  className={`${FIELD_CLASS} w-full appearance-none pl-3 pr-9 cursor-pointer`}
                >
                  {TRANSFER_TYPES.map(t => (
                    <option key={t.value} value={t.value}>{t.label}</option>
                  ))}
                </select>
                <ChevronDown className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />
              </div>
            </div>

            <div className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-none">
              <label htmlFor="transfer-search" className="text-xs text-text-secondary">Ara</label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />
                <input
                  id="transfer-search"
                  type="text"
                  placeholder="Oyuncu veya kulüp"
                  value={searchTerm}
                  onChange={e => setSearchTerm(e.target.value)}
                  className={`${FIELD_CLASS} w-full sm:w-56 pl-9 pr-3 placeholder:text-text-tertiary`}
                />
              </div>
            </div>
          </div>
        </div>

        {filteredTransfers.length === 0 ? (
          <EmptyState icon={ArrowLeftRight} title="Transfer kaydı yok" description="Seçilen filtrelere uygun transfer kaydı yok." />
        ) : (
          <>
          <ul className="divide-y divide-border-light overflow-hidden rounded border border-border-light bg-background-primary shadow-sm sm:hidden">
            {filteredTransfers.map((item, idx) => {
              const isArrival = item.direction === 'in';
              return (
                <li key={item.id || idx} className="flex flex-col gap-1.5 px-3 py-3 text-sm">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() => onSelectPlayer?.({ id: item.player_id, tm_id: item.player_id, name: item.player_name })}
                        title={`${item.player_name} piyasa değeri geçmişi`}
                        className="block max-w-full truncate text-left font-medium text-text-primary hover:underline cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus rounded-sm"
                      >
                        {item.player_name}
                      </button>
                      <span className="block text-xs text-text-tertiary tabular-nums">
                        {item.age ? `${item.age} yaş · ` : ''}{item.date_formatted} · {item.season}
                      </span>
                    </div>
                    <span className="shrink-0 text-right font-medium text-text-primary tabular-nums">{item.fee_formatted}</span>
                  </div>
                  <div className="flex items-center gap-1.5 min-w-0">
                    <StatusDot tone={isArrival ? 'success' : 'muted'} />
                    <span className={isArrival ? 'text-status-success-text font-medium' : 'text-text-secondary'}>{isArrival ? 'Gelen' : 'Giden'}</span>
                    <span className="text-text-muted">·</span>
                    <span className="truncate font-medium text-text-primary">{item.counterpart_club_name}</span>
                  </div>
                  <div className="flex items-center justify-between gap-3 text-xs text-text-tertiary">
                    <span className="truncate">{item.transfer_type}</span>
                    {item.market_value_formatted && <span className="shrink-0 tabular-nums">Değer {item.market_value_formatted}</span>}
                  </div>
                </li>
              );
            })}
          </ul>
          <div className="hidden overflow-x-auto bg-background-primary border border-border-light rounded shadow-sm sm:block">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="bg-background-secondary border-b border-border-light text-text-secondary">
                  <th scope="col" className="py-2 px-3 font-medium">Tarih</th>
                  <th scope="col" className="py-2 px-3 font-medium border-l border-border">Oyuncu</th>
                  <th scope="col" className="py-2 px-3 font-medium border-l border-border">Yön ve kulüp</th>
                  <th scope="col" className="py-2 px-3 font-medium text-right border-l border-border">Piyasa değeri</th>
                  <th scope="col" className="py-2 px-3 font-medium text-right border-l border-border">Bonservis</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-light">
                {filteredTransfers.map((item, idx) => {
                  const isArrival = item.direction === 'in';
                  return (
                    <tr key={item.id || idx} className="transition-colors duration-150 ease-out hover:bg-background-tertiary">
                      <td className="py-3 px-3 whitespace-nowrap align-middle">
                        <span className="block text-text-primary tabular-nums">{item.date_formatted}</span>
                        <span className="block text-xs text-text-tertiary tabular-nums">{item.season}</span>
                      </td>

                      <td className="py-3 px-3 whitespace-nowrap align-middle border-l border-border-light">
                        <div className="flex items-center gap-2">
                          <div className="min-w-0">
                            <button
                              type="button"
                              onClick={() => onSelectPlayer?.({
                                id: item.player_id,
                                tm_id: item.player_id,
                                name: item.player_name,
                              })}
                              title={`${item.player_name} piyasa değeri geçmişi`}
                              className="block max-w-48 truncate text-left font-medium text-text-primary hover:underline cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus rounded-sm"
                            >
                              {item.player_name}
                            </button>
                            {item.age && <span className="block text-xs text-text-tertiary tabular-nums">{item.age} yaş</span>}
                          </div>
                        </div>
                      </td>

                      <td className="py-3 px-3 whitespace-nowrap align-middle border-l border-border-light">
                        <span className="flex items-center gap-1.5">
                          <StatusDot tone={isArrival ? 'success' : 'muted'} />
                          <span className={`text-sm ${isArrival ? 'text-status-success-text font-medium' : 'text-text-secondary'}`}>
                            {isArrival ? 'Gelen' : 'Giden'}
                          </span>
                          <span className="text-text-muted">·</span>
                          <span className="max-w-44 truncate font-medium text-text-primary">{item.counterpart_club_name}</span>
                        </span>
                        <span className="block text-xs text-text-tertiary">{item.transfer_type}</span>
                      </td>

                      <td className="py-3 px-3 whitespace-nowrap align-middle text-right text-text-secondary tabular-nums border-l border-border-light">
                        {item.market_value_formatted}
                      </td>

                      <td className="py-3 px-3 whitespace-nowrap align-middle text-right font-medium text-text-primary tabular-nums border-l border-border-light">
                        {item.fee_formatted}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </>
        )}

        <p className="text-xs text-text-secondary tabular-nums">
          {filteredTransfers.length} kayıt · Kaynak: Transfermarkt
        </p>
      </section>
    </div>
  );
}
