import { Tabs } from './Tabs';

// Underline tab row for page-level sections; thin adapter over Tabs for the `{ tabs, active }` call shape.
export default function TabBar({ tabs, active, onChange, label, idPrefix = 'tab' }) {
  return <Tabs items={tabs} activeKey={active} onChange={onChange} ariaLabel={label} idPrefix={idPrefix} />;
}
