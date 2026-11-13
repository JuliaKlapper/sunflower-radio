import type { RecentText } from '@/lib/types';

interface EarlierListProps {
  stationName: string;
  entries: RecentText[];
}

const pad = (n: number) => String(n).padStart(2, '0');

/** Earlier now-playing texts of the current station, newest first, with local HH:MM. */
export function EarlierList({ stationName, entries }: EarlierListProps) {
  const rows = entries.flatMap((entry, index) => {
    const date = new Date(entry.at);
    if (Number.isNaN(date.getTime())) return [];
    return [
      {
        key: `${entry.at}${entry.text}${index}`,
        time: `${pad(date.getHours())}:${pad(date.getMinutes())}`,
        text: entry.text,
      },
    ];
  });
  if (rows.length === 0) return null;

  return (
    <section className="earlier" data-testid="earlier">
      <h2 className="earlier-heading">Earlier on {stationName}</h2>
      <ul className="earlier-list">
        {rows.map((row) => (
          <li key={row.key} className="earlier-row">
            <span className="earlier-time">{row.time}</span>
            <span className="earlier-text">{row.text}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
