/** Renders the state mark with word, shape and colour (PORT-002). */
import React from "react";

export type State = "good" | "late" | "failed" | "hold" | "unknown";

/** Renders a state mark with word, shape and colour. */
export default function StateMark(props: { state: State; since?: string }): React.JSX.Element {
  const { state, since } = props;

  const config: Record<State, { word: string; colorClass: string; shape: string; svg: React.JSX.Element }> = {
    good: {
      word: "Good",
      colorClass: "text-emerald-700",
      shape: "circle",
      svg: <circle cx="12" cy="12" r="8" fill="currentColor" />,
    },
    late: {
      word: "Late",
      colorClass: "text-amber-700",
      shape: "triangle",
      svg: <polygon points="12,4 20,20 4,20" fill="currentColor" />,
    },
    failed: {
      word: "Failed",
      colorClass: "text-red-700",
      shape: "square",
      svg: <rect x="5" y="5" width="14" height="14" fill="currentColor" />,
    },
    hold: {
      word: "On hold",
      colorClass: "text-zinc-700",
      shape: "bar",
      svg: <rect x="4" y="10" width="16" height="4" rx="2" fill="currentColor" />,
    },
    unknown: {
      word: "Not known",
      colorClass: "text-zinc-700",
      shape: "ring",
      svg: <circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" strokeWidth="4" />,
    },
  };

  const current = config[state] || config.unknown;

  return (
    <>
      <style dangerouslySetInnerHTML={{ __html: `
        .text-emerald-700 { color: #047857; }
        .dark .text-emerald-700 { color: #6ee7b7; }
        .text-amber-700 { color: #b45309; }
        .dark .text-amber-700 { color: #fcd34d; }
        .text-red-700 { color: #b91c1c; }
        .dark .text-red-700 { color: #fca5a5; }
        .text-zinc-700 { color: #3f3f46; }
        .dark .text-zinc-700 { color: #f4f4f5; }
      ` }} />
      <span className={`inline-flex items-center gap-1.5 font-medium ${current.colorClass}`}>
        <svg aria-hidden="true" data-shape={current.shape} width="20" height="20" viewBox="0 0 24 24" className="inline-block shrink-0">
          {current.svg}
        </svg>
        <span>
          {current.word}
          {since ? ` since ${since}` : ""}
        </span>
      </span>
    </>
  );
}
