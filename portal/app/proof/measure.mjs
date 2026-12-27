/*
Opens one page of the built portal many times, as on a line of 50 Mbit/s, and prints the times in seconds as a JSON list.

  node portal/app/proof/measure.mjs <address> <how often> <folder with the files that the page reads, by their address>

A time ends with the last larger thing that the page painted. Each visit begins with an empty memory.
*/
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { Cases, portal } from "./browser.mjs";

const [address, count, folder] = [process.argv[2], Number(process.argv[3]), process.argv[4]];
const names = readdirSync(folder, { recursive: true }).filter((name) => statSync(join(folder, name)).isFile());
const files = Object.fromEntries(names.map((name) => [name, readFileSync(join(folder, name))]));
const BYTES = (50 * 1_000_000) / 8;

const first = await portal({ files, visit: address });
const times = [];
for (let i = 0; i < count; i++) {
  const { page, context } = await first.again({ visit: "/robots.txt" });
  page.setDefaultTimeout(60_000);
  const line = await context.newCDPSession(page);
  await line.send("Network.enable");
  await line.send("Network.emulateNetworkConditions", { offline: false, latency: 20, downloadThroughput: BYTES, uploadThroughput: BYTES });
  await line.send("Network.setCacheDisabled", { cacheDisabled: true });
  await page.goto(new URL(address, page.url()).href, { waitUntil: "networkidle" });
  times.push(await page.evaluate(() => new Promise((done) => new PerformanceObserver((all) => done(all.getEntries().at(-1).startTime / 1000)).observe({ type: "largest-contentful-paint", buffered: true }))));
  await context.close();
}
console.log(JSON.stringify(times));
await new Cases().close();
