// Follow what is on one line to everything it could affect, using TypeScript's own "find references".
//
// Usage: node ripple.js <typescript folder> <repo>, with {file, line, links} as JSON on stdin.
"use strict";
const fs = require("fs");
const path = require("path");
const ts = require(path.resolve(process.argv[2]));
const { projectOf } = require("./project.js");
const repo = fs.realpathSync(process.argv[3]);
const question = JSON.parse(fs.readFileSync(0, "utf8"));

const MAX_EFFECTS = 300;
const TEST_FILE = /(^|\/)(tests?|__tests__)\/|\.(test|spec)\.[jt]sx?$/;

const start = path.join(repo, question.file);
const project = projectOf(ts, repo, question.file);
const files = [...new Set([start, ...project.files])];
const service = ts.createLanguageService({
  getCompilationSettings: () => project.options,
  getScriptFileNames: () => files,
  getScriptVersion: () => "1",
  getScriptSnapshot: (f) => (ts.sys.fileExists(f) ? ts.ScriptSnapshot.fromString(ts.sys.readFile(f)) : undefined),
  getCurrentDirectory: () => repo,
  getDefaultLibFileName: ts.getDefaultLibFilePath,
  fileExists: ts.sys.fileExists,
  readFile: ts.sys.readFile,
  readDirectory: ts.sys.readDirectory,
  directoryExists: ts.sys.directoryExists,
  getDirectories: ts.sys.getDirectories,
});
const program = service.getProgram();
const checker = program.getTypeChecker();
const convexCalls = findConvexCalls();

const effects = new Map(); // "file:line" -> effect
const followed = new Set();
const queue = [];
let complete = true;

const { names, node } = onLine();
for (const name of names) {
  const isField = ts.isPropertySignature(name.parent) || ts.isPropertyDeclaration(name.parent) || tableOfField(name);
  follow(name, null, 1, "proven", Boolean(isField));
}
// A line that names nothing, such as `return x`, or a field inside a larger value, changes what surrounds it.
if (node) for (const next of climb(node).follow) follow(next, null, 1, "proven");
while (queue.length) spread(queue.shift());

const sorted = [...effects.values()].sort((a, b) => a.distance - b.distance);
const targets = names.length ? names.map(label) : node ? [node.getText().split("\n")[0].trim()] : [];
process.stdout.write(JSON.stringify({ targets, effects: sorted, complete }));

// ---- What is on the line ----

function onLine() {
  const source = program.getSourceFile(start);
  const nothing = { names: [], node: null };
  if (!source || question.line < 1 || question.line > source.getLineStarts().length) return nothing;
  const from = source.getLineStarts()[question.line - 1];
  const text = source.text.slice(from).split("\n")[0];
  const first = from + text.length - text.trimStart().length;
  if (!text.trim()) return nothing;
  let outermost = null;
  (function look(n) {
    if (outermost || n.end <= first) return;
    if (n.getStart(source) === first && !ts.isSourceFile(n) && n.kind !== ts.SyntaxKind.SyntaxList) outermost = n;
    else ts.forEachChild(n, look);
  })(source);
  if (!outermost) return nothing;

  let n = outermost;
  if (ts.isVariableStatement(n)) return { names: n.declarationList.declarations.flatMap((d) => bound(d.name)), node: null };
  if (ts.isImportDeclaration(n)) return { names: imported(n), node: null };
  if (ts.isExpressionStatement(n) && isAssignment(n.expression)) return { names: [nameOf(n.expression.left)].filter(Boolean), node: null };
  if (ts.isParameter(n) || ts.isBindingElement(n)) return { names: bound(n.name), node: null };
  if (ts.isPropertyAssignment(n) || ts.isShorthandPropertyAssignment(n)) return { names: [n.name], node: n };
  if (ts.isMethodDeclaration(n) && ts.isObjectLiteralExpression(n.parent)) return { names: [], node: n };
  if (n.name && ts.isIdentifier(n.name) && isDeclaration(n)) return { names: [n.name], node: null };
  return { names: [], node: n };
}

function isDeclaration(n) {
  return (
    ts.isFunctionLike(n) || ts.isClassLike(n) || ts.isInterfaceDeclaration(n) || ts.isTypeAliasDeclaration(n) ||
    ts.isEnumDeclaration(n) || ts.isEnumMember(n) || ts.isPropertySignature(n) || ts.isPropertyDeclaration(n) ||
    ts.isVariableDeclaration(n)
  );
}

function bound(pattern) {
  if (ts.isIdentifier(pattern)) return [pattern];
  return pattern.elements.filter(ts.isBindingElement).flatMap((e) => bound(e.name));
}

function imported(declaration) {
  const clause = declaration.importClause;
  const named = clause?.namedBindings;
  const listed = !named ? [] : ts.isNamespaceImport(named) ? [named.name] : named.elements.map((e) => e.name);
  return [clause?.name, ...listed].filter(Boolean);
}

function isAssignment(n) {
  return (
    ts.isBinaryExpression(n) &&
    n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment &&
    n.operatorToken.kind <= ts.SyntaxKind.LastAssignment
  );
}

function nameOf(n) {
  return ts.isIdentifier(n) ? n : ts.isPropertyAccessExpression(n) ? n.name : null;
}

function label(name) {
  return name.text ?? name.getText();
}

// ---- Following ----

// *setters*: also report the places that give a field its value, for a change to the field itself.
function follow(name, because, distance, confidence, setters = false) {
  const key = name.getSourceFile().fileName + ":" + name.getStart();
  if (followed.has(key)) return;
  followed.add(key);
  queue.push({ name, because, distance, confidence, setters });
}

function spread({ name, because, distance, confidence, setters }) {
  const fileName = name.getSourceFile().fileName;
  for (const group of service.findReferences(fileName, name.getStart()) || []) {
    for (const reference of group.references) {
      const used = nodeAt(reference.fileName, reference.textSpan.start);
      if (used && used !== name && (setters || !isSetter(used))) reach(used, name, because, distance, confidence);
    }
  }
  if (setters) for (const used of schemaFieldUses(name)) reach(used, name, because, distance, confidence);
  const owner = path.relative(repo, fileName).split(path.sep).join("/");
  if (!isTopLevel(name)) return;
  for (const call of convexCalls.get(`${owner}#${label(name)}`) || []) {
    reach(call, name, because, distance, confidence, `${label(name)} is called here through Convex`);
  }
  for (const link of question.links) {
    if (link.handler.file !== owner || link.handler.name !== label(name)) continue;
    const call = callAt(link.site);
    if (call) reach(call, name, because, distance, link.confidence === "likely" ? "likely" : confidence, link.reason);
  }
}

// *used* is one place that depends on *name*: record it, then follow whatever it changes in turn.
function reach(used, name, because, distance, confidence, why) {
  const parent = used.parent;
  if (ts.isImportSpecifier(parent) || ts.isImportClause(parent) || ts.isNamespaceImport(parent)) return;
  if (ts.isExportSpecifier(parent) || ts.isExportAssignment(parent)) return;
  if (ts.isBindingElement(parent) && (parent.name === used || parent.propertyName === used)) {
    for (const local of bound(parent.name)) follow(local, because, distance, confidence);
    return;
  }
  if (isAssignment(parent) && parent.left === used && parent.operatorToken.kind === ts.SyntaxKind.EqualsToken) return;
  const sets = isSetter(used);
  if (!sets && parent.name === used && isDeclaration(parent)) return;

  const next = sets ? { text: "is set", follow: [] } : climb(used);
  const site = siteOf(used);
  const here = record(site, {
    site,
    function: enclosingName(used),
    distance,
    confidence,
    reason: why || `${label(name)} ${next.text}`,
    because,
    test: TEST_FILE.test(site.file),
  });
  if (here) for (const n of next.follow) follow(n, here, distance + 1, confidence);
}

// The `x` in `{ x: 1 }`, `{ x }` or `<Card x={1} />` when reached as a field rather than as a variable.
function isSetter(n) {
  const parent = n.parent;
  return (ts.isPropertyAssignment(parent) || ts.isJsxAttribute(parent)) && parent.name === n;
}

// Adds an effect unless its line is already listed; returns the site later effects should point back to.
function record(site, effect) {
  if (site.file === question.file && site.line === question.line) return site;
  const key = `${site.file}:${site.line}`;
  if (effects.has(key)) return site;
  if (effects.size >= MAX_EFFECTS) {
    complete = false;
    return null;
  }
  effects.set(key, effect);
  return site;
}

// Walk outwards from an expression to the first thing its value or behaviour changes.
function climb(from) {
  let n = from;
  let key = null; // The field holding the value, while it is still inside a plain object.
  let index = null; // Its place in a list, while it is still inside a plain list.
  while (n.parent) {
    const parent = n.parent;
    if (ts.isPropertyAssignment(parent) || ts.isShorthandPropertyAssignment(parent)) {
      if (ts.isIdentifier(parent.name)) key ??= parent.name;
    } else if (ts.isArrayLiteralExpression(parent)) {
      index = parent.elements.indexOf(n);
      key = null;
    } else if (!isTransparent(parent)) {
      key = null;
      if (!isPromiseAll(parent)) index = null;
    }
    const state = ts.isCallExpression(parent) && parent.expression !== n && reactState(parent.expression);
    if (state) return { text: `is stored in ${label(state)}`, follow: [state] };
    if (ts.isVariableDeclaration(parent) && parent.initializer === n) {
      const part = index !== null && ts.isArrayBindingPattern(parent.name) ? parent.name.elements[index] : null;
      const names = part && ts.isBindingElement(part) ? bound(part.name) : key ? [key] : bound(parent.name);
      return { text: `is used to work out ${names.map(label).join(", ")}`, follow: names };
    }
    if (isAssignment(parent) && parent.right === n) {
      const target = nameOf(parent.left);
      return { text: `is stored in ${parent.left.getText()}`, follow: target ? [target] : [] };
    }
    if (ts.isJsxAttribute(parent)) {
      const tag = parent.parent.parent.tagName;
      if (/^[a-z]/.test(tag.getText())) return { text: "is used on screen", follow: [] };
      return { text: `is passed to ${tag.getText()}`, follow: [parent.name] };
    }
    const child = ts.isJsxExpression(parent) && !ts.isJsxAttribute(parent.parent);
    if (child || ts.isJsxSpreadAttribute(parent)) return { text: "is used on screen", follow: [] };
    if (ts.isJsxOpeningLikeElement(parent) && parent.tagName === n) return { text: "is shown here", follow: [] };
    if (ts.isJsxClosingElement(parent)) return { text: "is shown here", follow: [] };
    if (ts.isInterfaceDeclaration(parent) || ts.isTypeAliasDeclaration(parent)) {
      return { text: `is part of the type ${label(parent.name)}`, follow: [parent.name] };
    }
    if (ts.isTypeNode(parent) && !ts.isExpressionWithTypeArguments(parent)) {
      const holder = ts.findAncestor(parent, (a) => ts.isInterfaceDeclaration(a) || ts.isTypeAliasDeclaration(a));
      if (holder) return { text: `is part of the type ${label(holder.name)}`, follow: [holder.name] };
      return { text: "is used as a type", follow: [] };
    }
    const returned = ts.isReturnStatement(parent) || (ts.isArrowFunction(parent) && parent.body === n);
    if (returned || (ts.isStatement(parent) && !ts.isBlock(parent)) || ts.isStatement(n)) {
      const inside = ts.findAncestor(returned && ts.isArrowFunction(parent) ? parent : n.parent, ts.isFunctionLike);
      if (!inside) return { text: "is used here", follow: [] };
      const name = functionName(inside);
      const verb = returned ? "is returned by" : "is used inside";
      if (name) return { text: `${verb} ${label(name)}`, follow: [(returned && key) || name] };
      key = index = null;
      n = inside; // An unnamed callback: carry on from wherever it is passed.
      continue;
    }
    n = parent;
  }
  return { text: "is used here", follow: [] };
}

// Wrappers that leave an object or list as it is, plus the places a value can end up.
function isTransparent(n) {
  return (
    ts.isObjectLiteralExpression(n) || ts.isParenthesizedExpression(n) || ts.isAsExpression(n) ||
    ts.isSatisfiesExpression(n) || ts.isAwaitExpression(n) || ts.isVariableDeclaration(n) ||
    ts.isReturnStatement(n) || ts.isArrowFunction(n)
  );
}

function isPromiseAll(n) {
  return ts.isCallExpression(n) && n.expression.getText() === "Promise.all";
}

// `items` for the `setItems` in `const [items, setItems] = useState(...)`.
function reactState(callee) {
  if (!ts.isIdentifier(callee)) return null;
  const element = checker.getSymbolAtLocation(callee)?.valueDeclaration;
  if (!element || !ts.isBindingElement(element) || !ts.isArrayBindingPattern(element.parent)) return null;
  const pattern = element.parent;
  const made = pattern.parent.initializer;
  const isState = made && ts.isCallExpression(made) && /(^|\.)useState$/.test(made.expression.getText());
  const [value] = pattern.elements;
  return isState && pattern.elements[1] === element && ts.isBindingElement(value) && ts.isIdentifier(value.name)
    ? value.name
    : null;
}

// ---- Convex schema fields ----

// "goals" for a field directly inside `goals: defineTable({ ... })`.
function tableOfField(name) {
  const call = name.parent.parent?.parent;
  if (!ts.isPropertyAssignment(name.parent) || !call || !ts.isCallExpression(call)) return null;
  if (call.expression.getText() !== "defineTable") return null;
  const table = ts.findAncestor(call, ts.isPropertyAssignment);
  return table ? table.name.text : null;
}

// Convex builds document types in a way that loses the link to the schema, so match on the table instead.
function schemaFieldUses(name) {
  const table = tableOfField(name);
  const uses = [];
  if (!table) return uses;
  for (const source of program.getSourceFiles()) {
    if (!isOurs(source.fileName) || !source.text.includes(label(name))) continue;
    (function look(n) {
      if (ts.isPropertyAccessExpression(n) && n.name.text === label(name)) {
        if (isDocumentOf(checker.getTypeAtLocation(n.expression), table, n)) uses.push(n.name);
      } else if (ts.isBindingElement(n) && ts.isObjectBindingPattern(n.parent)) {
        const field = n.propertyName || n.name;
        if (field.text === label(name) && isDocumentOf(checker.getTypeAtLocation(n.parent), table, n)) uses.push(field);
      } else if (ts.isCallExpression(n) && /(^|\.)db\.(insert|patch|replace)$/.test(n.expression.getText())) {
        const [first] = n.arguments;
        const value = n.arguments.at(-1);
        const isTable = first && ((ts.isStringLiteralLike(first) && first.text === table) || isIdOf(checker.getTypeAtLocation(first), table, n));
        if (isTable && ts.isObjectLiteralExpression(value)) {
          for (const p of value.properties) if (p.name?.text === label(name)) uses.push(p.name);
        }
      }
      ts.forEachChild(n, look);
    })(source);
  }
  return uses;
}

function isDocumentOf(type, table, at) {
  return [checker.getNonNullableType(type)].flatMap((t) => (t.isUnion() ? t.types : [t])).some((t) => {
    const id = checker.getPropertyOfType(t, "_id");
    return id && isIdOf(checker.getTypeOfSymbolAtLocation(id, at), table, at);
  });
}

function isIdOf(type, table, at) {
  const tag = checker.getPropertyOfType(checker.getNonNullableType(type), "__tableName");
  const name = tag && checker.getTypeOfSymbolAtLocation(tag, at);
  return Boolean(name) && (name.isUnion() ? name.types : [name]).some((t) => t.isStringLiteral() && t.value === table);
}

function functionName(fn) {
  if (fn.name && ts.isIdentifier(fn.name) && !ts.isObjectLiteralExpression(fn.parent)) return fn.name;
  const holder = fn.parent;
  return ts.isVariableDeclaration(holder) && ts.isIdentifier(holder.name) ? holder.name : null;
}

// ---- Finding nodes ----

function siteOf(n) {
  const source = n.getSourceFile();
  return {
    file: path.relative(repo, source.fileName).split(path.sep).join("/"),
    line: source.getLineAndCharacterOfPosition(n.getStart()).line + 1,
  };
}

function enclosingName(n) {
  for (let up = n.parent; up; up = up.parent) {
    if (ts.isFunctionLike(up) && functionName(up)) return label(functionName(up));
    if (ts.isVariableDeclaration(up) && ts.isSourceFile(up.parent.parent.parent)) return up.name.getText();
  }
  return null;
}

function isOurs(fileName) {
  return fileName.startsWith(repo + path.sep) && !fileName.includes("/node_modules/") && !fileName.includes("/_generated/");
}

function nodeAt(fileName, position) {
  const source = isOurs(fileName) ? program.getSourceFile(fileName) : null;
  if (!source) return null;
  let n = source;
  for (;;) {
    const child = ts.forEachChild(n, (c) => (c.getStart(source) <= position && position < c.end ? c : undefined));
    if (!child) return n === source ? null : n;
    n = child;
  }
}

function isTopLevel(name) {
  return !ts.findAncestor(name.parent.parent, (n) => ts.isFunctionLike(n) || ts.isObjectLiteralExpression(n));
}

function callAt(site) {
  const source = program.getSourceFile(path.join(repo, site.file));
  if (!source) return null;
  const position = source.getLineStarts()[site.line - 1] + site.column - 1;
  const at = nodeAt(source.fileName, position);
  return at && ts.findAncestor(at, (n) => ts.isCallExpression(n) && position < n.expression.end);
}

// `api.goals.create` -> "convex/goals.ts#create", for every use in the repo.
function findConvexCalls() {
  const calls = new Map();
  for (const source of program.getSourceFiles()) {
    if (!isOurs(source.fileName) || !/_generated\/api/.test(source.text)) continue;
    const roots = new Set();
    for (const statement of source.statements) {
      if (!ts.isImportDeclaration(statement) || !/_generated\/api(\.js)?$/.test(statement.moduleSpecifier.text)) continue;
      for (const name of imported(statement)) {
        let symbol = checker.getSymbolAtLocation(name);
        if (symbol && symbol.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
        const home = symbol?.declarations?.[0]?.getSourceFile().fileName;
        if (home) roots.add(`${label(name)}\0${path.dirname(path.dirname(home))}`);
      }
    }
    const folders = new Map([...roots].map((r) => r.split("\0")));
    (function look(n) {
      const parts = [];
      let inner = n;
      while (ts.isPropertyAccessExpression(inner)) {
        parts.unshift(inner.name.text);
        inner = inner.expression;
      }
      if (parts.length > 1 && ts.isIdentifier(inner) && folders.has(inner.text)) {
        const file = path.join(folders.get(inner.text), ...parts.slice(0, -1));
        const key = `${path.relative(repo, file).split(path.sep).join("/")}.ts#${parts.at(-1)}`;
        calls.set(key, [...(calls.get(key) || []), n]);
        return;
      }
      ts.forEachChild(n, look);
    })(source);
  }
  return calls;
}
