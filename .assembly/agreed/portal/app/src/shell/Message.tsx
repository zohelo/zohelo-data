/** What a page says when something went wrong or when there is nothing to show (PORT-002). */
export default function Message(props: {
  /** One sentence, for example "The list could not be loaded." */
  what: string;
  /** True for "nothing to show": only `what` is shown, and it is no alert. */
  empty?: boolean;
  /** The technical text, for example "HTTP 503"; it stands behind "Details". */
  details?: string;
  /** Adds the button "Try again". */
  onRetry?: () => void;
}): JSX.Element;
