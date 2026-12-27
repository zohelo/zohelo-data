/** What an entry is made from and used for, one step at a time (CAT-007). */
export default function Origin(props: {
  /** Name as in warehouse/catalogue/links.py: "kpi:unemployment_rate", "gold.fact_prices_monthly". */
  name: string;
  /** Called with the name of the step that was opened. */
  onOpen?: (name: string) => void;
}): JSX.Element;
