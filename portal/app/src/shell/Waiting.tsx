/** Renders a waiting view with progressive disclosure after 1s and 10s (PORT-002). */
import React, { useEffect, useState } from "react";

/** Renders a waiting view with progressive disclosure. */
export default function Waiting(props: {
  what: string;
  progress?: number;
  onStop?: () => void;
}): React.JSX.Element {
  const { what, progress, onStop } = props;
  const [elapsed, setElapsed] = useState<number>(0);

  useEffect(() => {
    const t1 = setTimeout(() => setElapsed(1000), 1000);
    const t10 = setTimeout(() => setElapsed(10000), 10000);
    return () => {
      clearTimeout(t1);
      clearTimeout(t10);
    };
  }, []);

  if (elapsed < 1000) {
    return <div role="status" aria-live="polite" />;
  }

  const showProgress = elapsed >= 10000 && typeof progress === "number";
  const showStop = elapsed >= 10000 && onStop;
  const percent = showProgress ? Math.round(progress * 100) : null;

  return (
    <div role="status" aria-live="polite" className="flex items-center gap-3 py-2 text-foreground">
      <div className="animate-spin h-4 w-4 border-2 border-primary border-t-transparent rounded-full" />
      <span>
        {what}
        {percent !== null ? ` ${percent} percent` : ""}
      </span>
      {showStop && onStop && (
        <button
          type="button"
          onClick={onStop}
          className="px-2.5 py-1 text-xs font-medium bg-secondary text-secondary-foreground rounded hover:bg-secondary/80 transition-colors"
        >
          Stop
        </button>
      )}
    </div>
  );
}
