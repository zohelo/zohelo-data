/** Renders an error or message view (PORT-002). */
import React from "react";

/** Renders an error or message view. */
export default function Message(props: {
  what: string;
  empty?: boolean;
  details?: string;
  onRetry?: () => void;
}): React.JSX.Element {
  const { what, empty, details, onRetry } = props;

  if (empty) {
    return <div>{what}</div>;
  }

  return (
    <div role="alert" className="p-4 rounded-md bg-destructive/10 text-destructive-foreground border border-destructive/20 space-y-2">
      <p className="text-foreground">
        {what} Your data is safe. Try again.
      </p>
      {details && (
        <details className="text-sm text-muted-foreground">
          <summary className="cursor-pointer font-medium text-foreground">Details</summary>
          <p className="mt-1 font-mono text-xs">{details}</p>
        </details>
      )}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-3 py-1.5 text-sm font-medium bg-primary text-primary-foreground rounded hover:bg-primary/90 transition-colors"
        >
          Try again
        </button>
      )}
    </div>
  );
}
