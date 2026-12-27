/** Shown while a page waits (PORT-002): nothing before 1 second; from 10 seconds the progress, or "Stop" when given. */
export default function Waiting(props: {
  what: string;
  /** 0 to 1, when it is known. */
  progress?: number;
  onStop?: () => void;
}): JSX.Element;
