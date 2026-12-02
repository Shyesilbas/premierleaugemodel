const RESULT_META = {
  W: { title: 'Galibiyet', dot: 'bg-status-success' },
  D: { title: 'Beraberlik', dot: 'bg-status-draw' },
  L: { title: 'Mağlubiyet', dot: 'bg-status-error' },
};

/** Last results as dots, oldest to newest (the rightmost dot is the most recent match). */
export default function TeamForm({
  results = [],
  className = '',
  itemClassName = '',
  getKey = (_, index) => index,
  getTitle,
  label,
}) {
  if (!results.length) return null;
  const letters = results.map((item) => (typeof item === 'string' ? item : item?.result));
  const count = (r) => letters.filter((x) => x === r).length;
  const summary = label
    || `Son ${results.length} maç: ${count('W')} galibiyet, ${count('D')} beraberlik, ${count('L')} mağlubiyet (sağdaki en yeni)`;

  return (
    <span className={`inline-flex items-center gap-1 ${className}`.trim()} role="img" aria-label={summary} title={getTitle ? undefined : summary}>
      {results.map((item, index) => {
        const meta = RESULT_META[letters[index]] || RESULT_META.L;
        return (
          <span
            key={getKey(item, index)}
            className={`h-2 w-2 rounded-full ${meta.dot} ${itemClassName}`.trim()}
            title={getTitle ? getTitle(item, meta) : undefined}
          />
        );
      })}
    </span>
  );
}
