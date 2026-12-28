/*
One proof for every issue that only divides a TypeScript file: nothing it does changes.

  import { division } from "../divided.mjs";
  const { differences, lost, long, unused } = division("src/services/a.ts", ["src/services/b.ts"]);

Read from Git, so that it stays true after later changes: the file before the commit that added the first new file, and
all files in that commit (or as they are now, when they are not committed yet).

  differences   parts of the program that are missing, stand twice, changed, or are new. Comments, line breaks and the word
                export do not count; lines of import and lines that pass a name on may be new.
  lost          names that other programs took from the file and that are not found there any more
  long          files with more than 500 lines
  unused        new files that are missing, hold nothing, or from which the old file takes nothing
*/
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { existsSync, readFileSync } from "node:fs";
import { basename, join } from "node:path";
import { APP, packages } from "./browser.mjs";

packages(); // a proof that only reads programs may be the first one that needs them
const ts = createRequire(join(APP, "package.json"))("typescript");
const LONGEST = 500;

function git(...command) {
  try {
    return execFileSync("git", command, { cwd: APP, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], maxBuffer: 1 << 26 });
  } catch {
    return undefined;
  }
}

/** What a file is made of: its statements by their words, and the names it gives to others. */
function read(text, path) {
  const source = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, path.endsWith("x") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const printer = ts.createPrinter({ removeComments: true });
  const parts = [];
  const names = new Set();
  const all = [];
  const taken = [];
  for (const s of source.statements) {
    if (ts.isImportDeclaration(s) || (ts.isExportDeclaration(s) && s.moduleSpecifier)) taken.push(s.moduleSpecifier.text);
    if (ts.isExportDeclaration(s)) {
      if (!s.exportClause) all.push(s.moduleSpecifier.text);
      else if (ts.isNamedExports(s.exportClause)) for (const e of s.exportClause.elements) names.add(e.name.text);
      continue;
    }
    if (ts.isImportDeclaration(s) || ts.isEmptyStatement(s)) continue;
    const given = ts.canHaveModifiers(s) && ts.getModifiers(s)?.some((m) => m.kind === ts.SyntaxKind.ExportKeyword);
    const named = ts.isVariableStatement(s) ? s.declarationList.declarations.map((d) => d.name.getText(source)) : s.name ? [s.name.text] : [];
    if (given) for (const n of named) names.add(n);
    const words = printer.printNode(ts.EmitHint.Unspecified, s, source).replace(/^export (default )?/, "").replace(/\s+/g, " ").trim();
    parts.push({ name: named.join(", ") || words.slice(0, 60), words });
  }
  return { parts, names, all, taken };
}

export function division(first, news) {
  const added = git("log", "--diff-filter=A", "--format=%H", "-1", "--", news[0])?.trim();
  const now = (path) => (added ? git("show", `${added}:./${path}`) : existsSync(join(APP, path)) ? readFileSync(join(APP, path), "utf8") : undefined);
  const before = read(git("show", `${added ? `${added}~1` : "HEAD"}:./${first}`) ?? "", first);
  const texts = Object.fromEntries([first, ...news].map((path) => [path, now(path)]));
  const after = Object.fromEntries(Object.entries(texts).filter(([, t]) => t !== undefined).map(([path, text]) => [path, read(text, path)]));
  // The old file was removed by another issue that came in the same commit: nothing is left to compare.
  if (added && texts[first] === undefined) return { differences: [], lost: [], long: [], unused: [] };
  const parts = Object.values(after).flatMap((f) => f.parts);
  const differences = [];
  for (const { name, words } of before.parts) {
    const count = parts.filter((p) => p.words === words).length;
    const meant = before.parts.filter((p) => p.words === words).length;
    if (count !== meant) differences.push(`${name}: ${count ? `stands ${count} times` : parts.some((p) => p.name === name) ? "changed" : "missing"}`);
  }
  for (const { name, words } of parts) if (!before.parts.some((p) => p.words === words || p.name === name)) differences.push(`${name}: new`);
  const file = after[first];
  const given = new Set([...(file?.names ?? []), ...(file?.all ?? []).flatMap((from) => [...(after[news.find((n) => basename(n).replace(/\.tsx?$/, "") === basename(from))]?.names ?? [])])]);
  const uses = (from) => Object.values(after).some((f) => f.taken.some((t) => basename(t) === basename(from).replace(/\.tsx?$/, "")));
  return {
    differences,
    lost: [...before.names].filter((n) => !given.has(n)),
    long: Object.entries(texts).map(([path, text]) => [basename(path), text?.trimEnd().split("\n").length]).filter(([, lines]) => lines === undefined || lines > LONGEST).map(([path, lines]) => `${path}: ${lines ?? "missing"}`),
    unused: news.filter((n) => !after[n]?.parts.length || !uses(n)).map((n) => basename(n)),
  };
}
