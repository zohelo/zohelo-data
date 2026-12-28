/*
One proof for every part of the explorer that is made to speak Polish and English (src/explorer/language/words.ts).

  import { unspoken } from "../spoken.mjs";
  unspoken("src/explorer/table/Choice.tsx")     []     every text of the file goes through say()

Read from the program itself. A list of faults comes back:

  line 12: "Show" is not given to say()        a text between tags, or in label, title, placeholder, alt, aria-label, aria-description or what
  line 14: say("Show") has no Polish words     the text does not stand in the file's own  const WORDS = { "Show": "Pokaż" }
  "Show": no Polish words                      empty, or the same words again without being in SAME
  the file does not take useWords
*/
import { createRequire } from "node:module";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { APP, packages } from "./browser.mjs";

packages(); // a proof that only reads programs may be the first one that needs them
const ts = createRequire(join(APP, "package.json"))("typescript");
const SPOKEN = new Set(["label", "title", "placeholder", "alt", "aria-label", "aria-description", "what", "empty"]);
/** Words that are the same in both languages. */
const SAME = new Set(["CSV", "Excel", "PNG", "SQL", "Parquet"]);
const words = (text) => /[A-Za-z]{2}/.test(text);

/** The texts of an expression that are shown as they stand, not those that go into a call or a comparison. */
function shown(node, found = []) {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) found.push([node, node.text]);
  else if (ts.isTemplateExpression(node)) {
    for (const part of [node.head, ...node.templateSpans.map((s) => s.literal)]) found.push([part, part.text]);
  } else if (ts.isConditionalExpression(node)) [node.whenTrue, node.whenFalse].forEach((n) => shown(n, found));
  else if (ts.isParenthesizedExpression(node) || ts.isJsxExpression(node)) node.expression && shown(node.expression, found);
  else if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.PlusToken) [node.left, node.right].forEach((n) => shown(n, found));
  else if (ts.isBinaryExpression(node) && [ts.SyntaxKind.AmpersandAmpersandToken, ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken].includes(node.operatorToken.kind)) shown(node.right, found);
  return found;
}

/** The faults of a program text. */
export function faultsOf(text, path = "part.tsx") {
  const source = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const at = (node) => `line ${source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1}`;
  const own = new Map();
  const faults = [];
  const said = [];
  const visit = (node) => {
    if (ts.isVariableDeclaration(node) && node.name.getText(source) === "WORDS") {
      let list = node.initializer;
      while (list && !ts.isObjectLiteralExpression(list)) list = list.expression;
      for (const p of list?.properties ?? []) if (ts.isPropertyAssignment(p) && ts.isStringLiteralLike(p.initializer)) own.set(p.name.text, p.initializer.text);
      return;
    }
    if (ts.isCallExpression(node) && node.expression.getText(source) === "say" && node.arguments[0]) {
      for (const [n, words_] of shown(node.arguments[0])) said.push([n, words_]);
    }
    if (ts.isJsxText(node) && words(node.text)) faults.push(`${at(node)}: ${JSON.stringify(node.text.trim())} is not given to say()`);
    const attribute = ts.isJsxAttribute(node) && SPOKEN.has(node.name.getText(source)) && node.initializer;
    const child = ts.isJsxExpression(node) && !ts.isJsxAttribute(node.parent) && node;
    for (const [n, text_] of attribute || child ? shown(attribute || child) : []) if (words(text_)) faults.push(`${at(n)}: ${JSON.stringify(text_)} is not given to say()`);
    ts.forEachChild(node, visit);
  };
  visit(source);
  for (const [n, text_] of said) if (!own.has(text_)) faults.push(`${at(n)}: say(${JSON.stringify(text_)}) has no Polish words`);
  for (const [english, polish] of own) if (!polish.trim() || (polish === english && !SAME.has(english))) faults.push(`${JSON.stringify(english)}: no Polish words`);
  if (!/\buseWords\s*(<[^>]*>)?\(\s*WORDS\s*\)/.test(text)) faults.push("the file does not take useWords(WORDS)");
  return faults;
}

/** The faults of a file of the portal. */
export function unspoken(path) {
  if (!existsSync(join(APP, path))) return [`portal/app/${path} is missing`];
  return faultsOf(readFileSync(join(APP, path), "utf8"), path);
}
