import { Activity } from 'lucide-react';
import EmptyState from '../common/EmptyState';

const EVENT_TYPE_LABELS = {
  goal: 'Gol',
  own_goal: 'Kendi kalesine gol',
  penalty_goal: 'Penaltı golü',
  penalty_missed: 'Kaçan penaltı',
  yellow_card: 'Sarı kart',
  red_card: 'Kırmızı kart',
  second_yellow: 'İkinci sarı kart',
  substitution: 'Oyuncu değişikliği',
  attempt_saved: 'Kurtarılan şut',
  attempt_blocked: 'Bloke edilen şut',
  miss: 'İsabetsiz şut',
  post: 'Direkten dönen şut',
  corner: 'Korner',
  offside: 'Ofsayt',
  foul: 'Faul',
  free_kick_won: 'Serbest vuruş',
  free_kick_lost: 'Faul',
  var: 'VAR incelemesi',
  kick_off: 'Başlama vuruşu',
  end_1: 'İlk yarı sonu',
  end_2: 'Maç sonu',
  end_14: 'Maç sonu',
};

function formatEventType(raw) {
  if (!raw) return 'Olay';
  const key = String(raw).trim().toLowerCase().replace(/\s+/g, '_');
  if (EVENT_TYPE_LABELS[key]) return EVENT_TYPE_LABELS[key];
  return String(raw).replace(/_/g, ' ');
}

function eventDotClass(raw) {
  const key = String(raw || '').toLowerCase();
  if (key.includes('goal')) return 'bg-accent-teal';
  if (key.includes('red') || key.includes('missed')) return 'bg-status-error';
  if (key.includes('yellow')) return 'bg-booking-yellow';
  return 'bg-text-muted';
}

export default function MatchEventsTab({ events }) {
  if (events.length === 0) {
    return <EmptyState icon={Activity} title="Olay kaydı yok" description="Bu karşılaşma için olay akışı kaydı bulunamadı." />;
  }

  return (
    <ul tabIndex={0} aria-label="Tüm maç olayları" className="max-h-96 divide-y divide-border-light overflow-y-auto rounded border border-border-light bg-background-primary shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus">
      {events.map((ev, idx) => {
        const rawType = ev.type || ev.event_type;
        const minute = ev.time?.label || (ev.minute != null ? `${ev.minute}'` : '-');
        return (
          <li key={ev.id || idx} className="flex items-start gap-3 px-4 py-3 transition-colors hover:bg-background-tertiary">
            <span className="w-11 shrink-0 pt-0.5 text-right text-xs font-semibold tabular-nums text-text-secondary">
              {minute}
            </span>
            <div className="min-w-0 flex-1 space-y-0.5">
              <span className="inline-flex items-center gap-1.5 text-xs text-text-tertiary">
                <span className={`h-1.5 w-1.5 rounded-full ${eventDotClass(rawType)}`} aria-hidden="true" />
                <span>{formatEventType(rawType)}</span>
              </span>
              <p className="text-sm text-text-primary">{ev.text}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
