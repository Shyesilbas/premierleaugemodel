import { ArrowDown, ArrowUp, Users } from 'lucide-react';
import EmptyState from '../common/EmptyState';
import { SegmentedControl } from '../common/Tabs';
import { SQUAD_POSITION_TABS, getPositionLabel } from './teamProfileUtils';

const COLUMNS = [
  { field: 'shirt', label: 'No', align: 'left', title: 'Forma numarasına göre sırala' },
  { field: 'name', label: 'Oyuncu', align: 'left', title: 'İsme göre sırala' },
  { field: 'position', label: 'Mevki', align: 'left', title: 'Mevkiye göre sırala', hideOnMobile: true },
  { field: 'market_value_eur', label: 'Piyasa değeri', align: 'right', title: 'Piyasa değerine göre sırala', hideOnMobile: true },
  { field: 'appearances', label: 'Maç', align: 'right', title: 'Oynadığı maç sayısına göre sırala' },
  { field: 'starts', label: 'İlk 11', align: 'right', title: 'İlk 11 başlama sayısına göre sırala' },
  { field: 'goals', label: 'Gol', align: 'right', title: 'Gol sayısına göre sırala' },
  { field: 'assists', label: 'Asist', align: 'right', title: 'Asist sayısına göre sırala' },
  { field: 'yellow_cards', label: 'Sarı', align: 'right', title: 'Sarı karta göre sırala' },
  { field: 'red_cards', label: 'Kırmızı', align: 'right', title: 'Kırmızı karta göre sırala' },
];

const count = (value) => value ?? 0;

export default function TeamSquadSection({
  activeTeamTab,
  displayedSquad,
  currentMeta,
  selectedSquadTab,
  setSelectedSquadTab,
  teamStaff,
  displayedSquadCounts,
  filteredSquad,
  handleSquadSort,
  squadSortField,
  squadSortDirection,
  setSelectedPlayerForMv,
}) {
  if (activeTeamTab !== 'squad' || displayedSquad.length === 0) return null;

  return (
    <section aria-label="Kadro listesi" className="flex flex-col gap-4">
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-3">
        <div className="flex flex-col gap-1 min-w-0">
          <h3 className="text-lg font-semibold text-text-primary">Kadro</h3>
          <p className="text-sm text-text-secondary tabular-nums">
            {currentMeta.name} · {selectedSquadTab === 'all' ? displayedSquad.length : `${filteredSquad.length} / ${displayedSquad.length}`} oyuncu
            {teamStaff?.players?.length > 0 && ' · PulseLive lisanslı kadro'}
          </p>
        </div>

        <SegmentedControl
          ariaLabel="Mevki filtresi"
          value={selectedSquadTab}
          onChange={setSelectedSquadTab}
          items={SQUAD_POSITION_TABS.map(tab => ({ id: tab.id, label: tab.label, count: displayedSquadCounts[tab.id] || 0 }))}
        />
      </div>

      {filteredSquad.length === 0 ? (
        <EmptyState icon={Users} title="Oyuncu bulunamadı" description="Bu mevkide kayıtlı oyuncu bulunamadı." />
      ) : (
        <div className="overflow-x-auto bg-background-primary border border-border-light rounded shadow-sm">
          <table className="w-full text-left text-sm border-collapse">
            <thead>
              <tr className="bg-background-secondary border-b border-border-light text-text-secondary">
                {COLUMNS.map((col, index) => {
                  const active = squadSortField === col.field;
                  const Arrow = squadSortDirection === 'asc' ? ArrowUp : ArrowDown;
                  return (
                    <th
                      key={col.field}
                      scope="col"
                      aria-sort={active ? (squadSortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                      className={`font-medium ${index > 0 ? 'border-l border-border' : ''}  ${col.align === 'right' ? 'text-right' : ''}  ${col.hideOnMobile ? 'hidden sm:table-cell' : ''}`}
                    >
                      <button
                        type="button"
                        onClick={() => handleSquadSort(col.field)}
                        title={col.title}
                        className={`w-full py-2 px-3 inline-flex items-center gap-1 whitespace-nowrap cursor-pointer transition-colors duration-150 ease-out hover:text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus ${col.align === 'right' ? 'justify-end' : ''}  ${active ? 'text-text-primary' : ''}`}
                      >
                        {col.label}
                        {active && <Arrow className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />}
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border-light">
              {filteredSquad.map(player => (
                <tr key={player.id} className="transition-colors duration-150 ease-out hover:bg-background-tertiary">
                  <td className="py-2.5 px-3 whitespace-nowrap text-text-secondary tabular-nums">
                    {player.shirt != null && player.shirt !== '' ? player.shirt : '—'}
                  </td>

                  <td className="py-2.5 px-3 border-l border-border-light">
                    <span className="flex items-center gap-2 min-w-36">
                      <span className="font-medium text-text-primary truncate">{player.name}</span>
                      {player.captain && <span className="shrink-0 text-xs text-text-secondary">Kaptan</span>}
                    </span>
                    <span className="sm:hidden block text-xs text-text-tertiary">{getPositionLabel(player.position)}</span>
                  </td>

                  <td className="hidden sm:table-cell py-2.5 px-3 whitespace-nowrap text-text-secondary border-l border-border-light">
                    {getPositionLabel(player.position)}
                  </td>

                  <td className="hidden sm:table-cell py-2.5 px-3 whitespace-nowrap text-right tabular-nums border-l border-border-light">
                    {player.market_value_formatted ? (
                      <button
                        type="button"
                        onClick={() => setSelectedPlayerForMv(player)}
                        title={`${player.name} piyasa değeri geçmişi`}
                        className="text-text-primary hover:underline cursor-pointer rounded-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                      >
                        {player.market_value_formatted}
                      </button>
                    ) : (
                      <span className="text-text-muted">—</span>
                    )}
                  </td>

                  <td className="py-2.5 px-3 text-right tabular-nums text-text-primary border-l border-border-light">{count(player.appearances)}</td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary border-l border-border-light">{count(player.starts)}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums border-l border-border-light ${player.goals > 0 ? 'font-medium text-text-primary' : 'text-text-muted'}`}>{count(player.goals)}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums border-l border-border-light ${player.assists > 0 ? 'font-medium text-text-primary' : 'text-text-muted'}`}>{count(player.assists)}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums border-l border-border-light ${player.yellow_cards > 0 ? 'text-text-primary' : 'text-text-muted'}`}>{count(player.yellow_cards)}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums border-l border-border-light ${player.red_cards > 0 ? 'font-medium text-status-error-text' : 'text-text-muted'}`}>{count(player.red_cards)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
