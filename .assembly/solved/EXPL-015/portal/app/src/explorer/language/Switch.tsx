/**
 * The switch of the language: two buttons, the chosen one pressed.
 */
import { type Language, useLanguage } from "./words";

const CHOICES: [Language, string][] = [
  ["en", "English"],
  ["pl", "Polski"],
];

export default function Switch() {
  const [language, choose] = useLanguage();
  return (
    <div role="group" aria-label="Language">
      {CHOICES.map(([code, label]) => (
        <button
          key={code}
          type="button"
          aria-pressed={language === code}
          onClick={() => choose(code)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
