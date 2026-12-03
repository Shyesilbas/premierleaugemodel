import React from 'react';
import {
  ArrowLeftRight,
  BarChart3,
  CalendarDays,
  ClipboardCheck,
  PanelLeft,
  PanelLeftClose,
  Scale,
  Shield,
  Star,
  UserCircle,
} from 'lucide-react';
import { useCompetition } from '../context/competitionState';
import { useFavorites } from '../utils/favorites';

function useNavSections() {
  const { hasAudit } = useCompetition();
  const { teams, players } = useFavorites();
  const favCount = teams.length + players.length;
  return [
    {
      title: 'Turnuva',
      items: [
        { id: 'fixtures', label: 'Fikstür', icon: CalendarDays },
        { id: 'teams', label: 'Takım profilleri', icon: Shield },
        { id: 'players', label: 'Oyuncu profilleri', icon: UserCircle },
        { id: 'player-compare', label: 'Oyuncu karşılaştırma', icon: ArrowLeftRight },
        { id: 'favorites', label: 'Takip listesi', icon: Star, count: favCount },
      ],
    },
    {
      title: 'Analitik',
      items: [
        { id: 'referees', label: 'Hakemler', icon: Scale },
        { id: 'stats', label: 'İstatistikler', icon: BarChart3 },
        ...(hasAudit ? [{ id: 'audit', label: 'Model takibi', icon: ClipboardCheck }] : []),
      ],
    },
  ];
}

// Desktop rail (w-60, collapsible to w-16). Small screens use MobileNav under the header instead.
export default function Sidebar({ activeTab, setActiveTab, collapsed, setCollapsed }) {
  const sections = useNavSections();
  const toggleLabel = collapsed ? 'Kenar çubuğunu genişlet' : 'Kenar çubuğunu daralt';

  return (
    <aside
      aria-label="Kenar çubuğu"
      className={`sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-background-primary text-text-primary lg:flex ${
        collapsed ? 'w-16' : 'w-60'
      }`}
    >
      <div className="flex h-14 items-center border-b border-border px-3">
        <button
          type="button"
          onClick={() => setCollapsed(!collapsed)}
          title={toggleLabel}
          aria-label={toggleLabel}
          aria-expanded={!collapsed}
          className={`flex h-8 w-8 cursor-pointer items-center justify-center rounded text-text-secondary transition-colors duration-150 hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
            collapsed ? 'mx-auto' : 'ml-auto'
          }`}
        >
          {collapsed ? <PanelLeft size={18} strokeWidth={1.5} /> : <PanelLeftClose size={18} strokeWidth={1.5} />}
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto p-2" aria-label="Ana menü">
        {sections.map((section) => (
          <div key={section.title} className="mb-1">
            {!collapsed && <p className="px-3 pb-1 pt-3 text-xs font-medium text-text-secondary">{section.title}</p>}
            <div className="space-y-1">
              {section.items.map((item) => {
                const Icon = item.icon;
                const isActive = activeTab === item.id;
                return (
                  <button
                    type="button"
                    key={item.id}
                    onClick={() => setActiveTab(item.id)}
                    title={collapsed ? item.label : undefined}
                    aria-label={collapsed ? item.label : undefined}
                    aria-current={isActive ? 'page' : undefined}
                    className={`flex w-full cursor-pointer items-center gap-3 rounded px-3 py-2 text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
                      isActive
                        ? 'bg-accent-teal-50 text-accent-teal-800'
                        : 'text-text-secondary hover:bg-background-tertiary hover:text-text-primary'
                    } ${collapsed ? 'justify-center px-0' : ''}`}
                  >
                    <Icon size={16} strokeWidth={1.5} aria-hidden="true" className="shrink-0" />
                    {!collapsed && <span className="min-w-0 flex-1 truncate text-left">{item.label}</span>}
                    {!collapsed && item.count > 0 && (
                      <span className="shrink-0 text-xs tabular-nums text-text-muted">{item.count}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </nav>
    </aside>
  );
}

// Sideways-scrolling tab row under the header on small screens.
export function MobileNav({ activeTab, setActiveTab }) {
  const items = useNavSections().flatMap((section) => section.items);
  return (
    <nav
      className="scrollbar-none flex gap-1 overflow-x-auto border-b border-border-light bg-background-primary px-3 py-2 lg:hidden"
      aria-label="Mobil menü"
    >
      {items.map((item) => {
        const Icon = item.icon;
        const isActive = activeTab === item.id;
        return (
          <button
            type="button"
            key={item.id}
            onClick={() => setActiveTab(item.id)}
            aria-current={isActive ? 'page' : undefined}
            className={`${isActive ? 'nav-btn nav-btn-active' : 'nav-btn'} !w-auto shrink-0 cursor-pointer whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus`}
          >
            <Icon size={16} strokeWidth={1.5} aria-hidden="true" />
            <span>{item.label}</span>
          </button>
        );
      })}
    </nav>
  );
}
