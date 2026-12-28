/*
What the checks of TOPIC-002 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once } from "../browser.mjs";

export const headline = (n) => ({ title: `Headline ${n}`, url: `https://news.example.com/${n}`, outlet: "Bankier.pl", lang: "pl", published_at: `2026-12-20T0${9 - n}:00:00Z` });
export const topic = (key, rank, heat, more = {}) => ({ topic_key: key, name_pl: `${key} po polsku`, name_en: key, rank, heat, trend: "up", kpi_keys: ["cpi"], headlines: [1, 2, 3, 4, 5].map(headline), next_release: null, signals: { news: heat, volume: 0.9, attention: null }, ...more });
export const others = ["housing", "wages", "energy", "budget", "trade", "zloty", "rates", "farming"].map((key, n) => topic(key, n + 3, 1.6 - n / 20, { trend: "flat" }));
export const week = [topic("inflation", 1, 1.8, { kpi_keys: ["cpi", "without_value", "core"] }), topic("tariffs", 2, 1.7, { kpi_keys: [], trend: "down", headlines: [{ ...headline(1), url: "javascript:alert(1)" }] }), ...others, topic("quiet", 11, 0.8)];
export const review = (topics) => ({ version: 2, generated_at: "2026-12-21T03:00:00Z", periods: Object.fromEntries(["day", "week", "month", "quarter", "year"].map((p) => [p, { window: { from: "2026-12-14", to: "2026-12-20" }, topics: topics[p] ?? [] }])) });
export const newest = (kpi_key, geography, value, period) => ({ kpi_key, geography, source_key: "gus", unit_key: "percent", period, value });
export const REVIEW = "06_published/v1/review/topics.json";
export const storage = (topics = { week: week, day: [topic("quiet", 1, 1)], year: [topic("housing", 1, 1.2)] }) => ({
  [REVIEW]: review(topics),
  "06_published/v2/latest.json": { version: 2, values: [newest("cpi", "EU27", 2.2, "2026-11"), newest("cpi", "PL", 2.5, "2026-11"), newest("core", "PL", 3, "2026-11")] },
  "06_published/v2/catalog.json": { version: 2, units: [{ unit_key: "percent", name_en: "percent", name_pl: "procent" }], kpis: [["cpi", "Consumer prices"], ["core", "Core inflation"], ["without_value", "Nothing yet"]].map(([kpi_key, name_en]) => ({ kpi_key, name_en, name_pl: `${name_en} (PL)`, unit_key: "percent" })) },
});
export const first = once(() => mount({ page: "src/topics/page.tsx", files: storage(), visit: "/topics" }));
export const visit = async (files) => (await first()).again({ files, visit: "/topics" });
export const rows = async (screen) => {
  await screen.page.locator("table tbody tr").first().waitFor();
  return screen.page.locator("table tbody tr");
};
