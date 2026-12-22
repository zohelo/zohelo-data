// data.zohelo.com settings for the accessibility check (a11y/a11y.mjs, the runner shared with zohelo and
// zohelo-bi; #2499). The portal build is served alone (SPA fallback): the R2 read API sits behind
// Cloudflare Access, so /api answers 503 and those responses are expected; the scan sees the app with
// its empty and error states. The DuckDB engine loads from jsDelivr as in production.
export default {
  // A11Y_ROOT: another build, e.g. one with the bundled DuckDB engines where jsDelivr is unreachable.
  root: process.env.A11Y_ROOT ?? "dist",
  spa: true,
  api: "/api/",
  ignoreResponses: ["/api/"],
  ready: "main",
  pages: [{ path: "/" }],
  // Wait until the app has booted and DuckDB has started (desktop: data explorer; mobile: home).
  async prepare(page) {
    await page.waitForFunction(
      () =>
        document.querySelector("main") !== null &&
        !document.body.innerText.includes("Initializing DuckDB"),
      null,
      {
        timeout: 90_000,
      }
    );
    // The start-up error toast (no R2 API here) fades after 2 s: scan once it is gone, not mid-fade.
    await page.waitForTimeout(3_000);
    await page.waitForFunction(() => !document.querySelector("[data-sonner-toast]"), null, {
      timeout: 30_000,
    });
  },
};
