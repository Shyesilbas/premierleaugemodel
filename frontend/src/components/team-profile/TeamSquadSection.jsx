import React, { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Search, Users } from 'lucide-react';
import PlayerAvatar from '../PlayerAvatar';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';
import { Input } from '../common/Input';
import { SegmentedControl } from '../common/Tabs';
import { SQUAD_POSITION_TABS, getPositionLabel } from './teamProfileUtils';

const COLUMNS = [
  { field: 'shirt', label: 'No', align: 'left', title: 'Forma numarasına göre sırala', width: 'w-10 sm:w-12' },
  { field: 'name', label: 'Oyuncu', align: 'left', title: 'İsme göre sırala', width: '' },
  { field: 'market_value_eur', label: 'Değer', align: 'right', title: 'Piyasa değerine göre sırala', hideOnMobile: true, width: 'w-24' },
  { field: 'appearances', label: 'Maç', align: 'right', title: 'Oynadığı maç sayısına göre sırala', width: 'w-12 sm:w-16' },
  { field: 'starts', label: 'İlk 11', align: 'right', title: 'İlk 11 başlama sayısına göre sırala', hideOnMobile: true, width: 'w-12 sm:w-16' },
  { field: 'goals', label: 'Gol', align: 'right', title: 'Gol sayısına göre sırala', width: 'w-12 sm:w-16' },
  { field: 'assists', label: 'Asist', align: 'right', title: 'Asist sayısına göre sırala', width: 'w-12 sm:w-16' },
  { field: 'yellow_cards', label: 'Sarı', align: 'right', title: 'Sarı karta göre sırala', hideOnMobile: true, width: 'w-14' },
  { field: 'red_cards', label: 'Kırm.', align: 'right', title: 'Kırmızı karta göre sırala', hideOnMobile: true, width: 'w-14' },
];

const count = (value) => value ?? 0;

function foldText(s) {
  return String(s || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ı/g, 'i')
    .replace(/İ/g, 'i')
    .toLowerCase()
    .trim();
}

export default function TeamSquadSection({
  activeTeamTab,
  displayedSquad,
  currentMeta,
  selectedSquadTab,
  setSelectedSquadTab,
  displayedSquadCounts,
  filteredSquad,
  handleSquadSort,
  squadSortField,
  squadSortDirection,
  setSelectedPlayerForMv,
  onSelectPlayer,
}) {
  const [query, setQuery] = useState('');

  const visibleSquad = useMemo(() => {
    const q = foldText(query);
    if (!q) return filteredSquad;
    return filteredSquad.filter((p) => foldText(p.name).includes(q));
  }, [filteredSquad, query]);

  if (activeTeamTab !== 'squad' || displayedSquad.length === 0) return null;

  return (
    <Card as="section" padding="none" aria-label="Kadro listesi" className="overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-border-light px-4 py-3 lg:flex-row lg:items-center lg:justify-between sm:px-5">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Kadroda ara..."
            aria-label={`${currentMeta.name} kadrosunda oyuncu ara`}
            containerClassName="w-full sm:w-52"
            leftIcon={<Search className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />}
          />
          <span className="text-xs tabular-nums text-text-tertiary">
            {visibleSquad.length === displayedSquad.length
              ? `${displayedSquad.length} oyuncu`
              : `${visibleSquad.length} / ${displayedSquad.length} oyuncu`}
          </span>
        </div>

        <SegmentedControl
          ariaLabel="Mevki filtresi"
          value={selectedSquadTab}
          onChange={setSelectedSquadTab}
          items={SQUAD_POSITION_TABS.map((tab) => ({ id: tab.id, label: tab.label, count: displayedSquadCounts[tab.id] || 0 }))}
        />
      </div>

      {visibleSquad.length === 0 ? (
        <div className="p-6">
          <EmptyState
            compact
            bordered={false}
            icon={Users}
            title="Oyuncu bulunamadı"
            description="Seçili mevki veya aramayla eşleşen oyuncu bulunmuyor."
          />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm border-collapse">
            <thead>
              <tr className="bg-background-secondary border-b border-border-light text-xs text-text-tertiary">
                {COLUMNS.map((col) => {
                  const active = squadSortField === col.field;
                  const Arrow = squadSortDirection === 'asc' ? ArrowUp : ArrowDown;
                  return (
                    <th
                      key={col.field}
                      scope="col"
                      aria-sort={active ? (squadSortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                      className={`font-medium ${col.width} ${col.align === 'right' ? 'text-right' : ''} ${col.hideOnMobile ? 'hidden sm:table-cell' : ''}`}
                    >
                      <button
                        type="button"
                        onClick={() => handleSquadSort(col.field)}
                        title={col.title}
                        className={`w-full py-2.5 px-3 inline-flex items-center gap-1 whitespace-nowrap cursor-pointer transition-colors duration-150 ease-out hover:text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus ${col.align === 'right' ? 'justify-end' : ''} ${active ? 'font-semibold text-accent-teal' : ''}`}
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
              {visibleSquad.map((player) => (
                <tr key={player.id} className="transition-colors duration-150 ease-out hover:bg-background-tertiary">
                  <td className="py-2.5 px-2 sm:px-3 whitespace-nowrap text-xs font-medium text-text-tertiary tabular-nums">
                    {player.shirt != null && player.shirt !== '' ? player.shirt : '—'}
                  </td>

                  <td className="w-full max-w-0 py-2.5 px-3 sm:w-auto sm:max-w-none">
                    <div className="flex items-center gap-2 sm:gap-3 sm:min-w-44">
                      <PlayerAvatar player={player} size="sm" shape="circle" className="hidden h-8 w-8 shrink-0 sm:flex" />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          {onSelectPlayer && player.id != null ? (
                            <button
                              type="button"
                              onClick={() => onSelectPlayer(player.id)}
                              className="cursor-pointer truncate text-left font-medium text-text-primary transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                              title={`${player.name} oyuncu profilini aç`}
                            >
                              {player.name}
                            </button>
                          ) : (
                            <span className="truncate font-medium text-text-primary">{player.name}</span>
                          )}
                          {player.captain && (
                            <span className="shrink-0 rounded-sm border border-border px-1 text-xs font-medium text-text-secondary" title="Kaptan">
                              K
                            </span>
                          )}
                        </div>
                        <span className="block text-xs text-text-tertiary">{getPositionLabel(player.position)}</span>
                      </div>
                    </div>
                  </td>

                  <td className="hidden sm:table-cell py-2.5 px-3 whitespace-nowrap text-right text-xs tabular-nums">
                    {player.market_value_formatted ? (
                      <button
                        type="button"
                        onClick={() => setSelectedPlayerForMv(player)}
                        title={`${player.name} piyasa değeri geçmişi`}
                        className="font-medium text-text-primary hover:text-accent-teal hover:underline cursor-pointer rounded-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                      >
                        {player.market_value_formatted}
                      </button>
                    ) : (
                      <span className="text-text-muted">—</span>
                    )}
                  </td>

                  <td className="py-2.5 px-3 text-right tabular-nums text-text-primary">{count(player.appearances)}</td>
                  <td className="hidden sm:table-cell py-2.5 px-3 text-right tabular-nums text-text-secondary">{count(player.starts)}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums ${player.goals > 0 ? 'font-semibold text-text-primary' : 'text-text-muted'}`}>{count(player.goals)}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums ${player.assists > 0 ? 'font-semibold text-text-primary' : 'text-text-muted'}`}>{count(player.assists)}</td>
                  <td className={`hidden sm:table-cell py-2.5 px-3 text-right tabular-nums ${player.yellow_cards > 0 ? 'text-text-primary' : 'text-text-muted'}`}>{count(player.yellow_cards)}</td>
                  <td className={`hidden sm:table-cell py-2.5 px-3 text-right tabular-nums ${player.red_cards > 0 ? 'font-semibold text-status-error-text' : 'text-text-muted'}`}>{count(player.red_cards)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
