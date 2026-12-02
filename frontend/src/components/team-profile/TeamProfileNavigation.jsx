import { Activity, Calendar, Coins, Shield, Users } from 'lucide-react';
import { Tabs } from '../common/Tabs';

export default function TeamProfileNavigation({ profile, activeTeamTab, setActiveTeamTab, displayedSquad, managerChanges, showGameProfile = true }) {
  if (!profile) return null;

  const items = [
    { id: 'fixtures', label: 'Fikstür ve sonuçlar', icon: Calendar, count: profile?.matches?.length || 0 },
    showGameProfile && { id: 'profile', label: 'Oyun profili', icon: Activity },
    { id: 'squad', label: 'Kadro', icon: Users, count: displayedSquad.length },
    { id: 'managers', label: 'Teknik direktörler', icon: Shield, count: managerChanges.length },
    { id: 'transfers', label: 'Transferler', icon: Coins },
  ].filter(Boolean);

  return (
    <Tabs
      items={items}
      activeKey={activeTeamTab}
      onChange={setActiveTeamTab}
      ariaLabel="Takım profili bölümleri"
      idPrefix="team-tab"
    />
  );
}
