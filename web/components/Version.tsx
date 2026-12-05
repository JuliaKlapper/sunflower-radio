import type { UiVersion } from '@/lib/types';

export function VersionFooter({ running, stale }: { running: UiVersion | null; stale: boolean }) {
  if (running === null) return null;
  return (
    <footer className="version" data-testid="version">
      sunflower-radio v{running.version}
      {stale ? ' (old UI)' : ''}
    </footer>
  );
}

export function UpdateNotice({ onReload }: { onReload: () => void }) {
  return (
    <p className="notice update" data-testid="update">
      A newer version is on the radio.{' '}
      <button type="button" className="update-reload" onClick={onReload}>
        Reload
      </button>
    </p>
  );
}
