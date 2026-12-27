/** The state of a source, table or check: word, shape and colour (PORT-002). */
export type State = "good" | "late" | "failed" | "hold" | "unknown";

/** Words: Good, Late, Failed, On hold, Not known. Shapes: circle, triangle, square, bar, ring. */
export default function StateMark(props: { state: State; since?: string }): JSX.Element;
