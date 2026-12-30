// What Ripple and Trace both need: the repo opened in TypeScript, and ways to find things in it.
"use strict";
const fs = require("fs");
const path = require("path");
const { projectOf } = require("./project.js");

// *lines*: questions about many files, so *file* only says which project to open.
exports.openRepo = function (ts, repo, file, lines = []) {
  const start = path.join(repo, file);
  const isMixed = lines.some(([other]) => other !== file);
  const project = projectOf(ts, repo, file);
  const files = [...new Set([...(isMixed ? [] : [start]), ...project.files])];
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
  return { service, program, checker, label, imported, functionName, siteOf, isOurs, nodeAt, callAt, convexRefs, answerEach, ourSources };

  // Sorted, because TypeScript lists the file asked about first, and answers should not depend on that.
  function ourSources() {
    const ours = program.getSourceFiles().filter((source) => isOurs(source.fileName));
    return ours.sort((a, b) => (a.fileName < b.fileName ? -1 : 1));
  }

  // Answers many questions with the repo opened once. `null` for a file outside this project: asked about on its own,
  // that file would be added to the project, which could change the answer.
  function answerEach(lines, answer) {
    const known = new Set(files);
    for (const [file, line] of lines) {
      const inside = known.has(path.join(repo, file));
      // Not process.stdout: when the reader is slow, that keeps every answer in memory until the end.
      fs.writeSync(1, JSON.stringify(inside ? answer(file, line) : null) + "\n");
    }
  }

  function imported(declaration) {
    const clause = declaration.importClause;
    const named = clause?.namedBindings;
    const listed = !named ? [] : ts.isNamespaceImport(named) ? [named.name] : named.elements.map((e) => e.name);
    return [clause?.name, ...listed].filter(Boolean);
  }

  function label(name) {
    return name.text ?? name.getText();
  }

  function functionName(fn) {
    if (fn.name && ts.isIdentifier(fn.name) && !ts.isObjectLiteralExpression(fn.parent)) return fn.name;
    const holder = fn.parent;
    return ts.isVariableDeclaration(holder) && ts.isIdentifier(holder.name) ? holder.name : null;
  }

  function siteOf(n) {
    const source = n.getSourceFile();
    return {
      file: path.relative(repo, source.fileName).split(path.sep).join("/"),
      line: source.getLineAndCharacterOfPosition(n.getStart()).line + 1,
    };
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

  function callAt(site) {
    const source = program.getSourceFile(path.join(repo, site.file));
    if (!source) return null;
    const position = source.getLineStarts()[site.line - 1] + site.column - 1;
    const at = nodeAt(source.fileName, position);
    return at && ts.findAncestor(at, (n) => ts.isCallExpression(n) && position < n.expression.end);
  }

  // Every `api.goals.create` in the repo, with what it names: "convex/goals.ts#create".
  function convexRefs() {
    const calls = new Map();
    for (const source of ourSources()) {
      if (!/_generated\/api/.test(source.text)) continue;
      (function look(n) {
        const parts = [];
        let inner = n;
        while (ts.isPropertyAccessExpression(inner)) {
          parts.unshift(inner.name.text);
          inner = unwrap(inner.expression);
        }
        const folder = parts.length > 1 && ts.isIdentifier(inner) && convexFolder(inner);
        if (folder) {
          const file = path.join(folder, ...parts.slice(0, -1));
          const key = `${path.relative(repo, file).split(path.sep).join("/")}.ts#${parts.at(-1)}`;
          calls.set(n, key);
          return;
        }
        ts.forEachChild(n, look);
      })(source);
    }
    return calls;
  }

  // The Convex folder, when *name* is the generated `api` or `internal`, or a variable set to it.
  function convexFolder(name) {
    let symbol = checker.getSymbolAtLocation(name);
    for (let hops = 0; symbol && hops < 5; hops++) {
      if (symbol.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
      const declaration = symbol.declarations?.[0];
      const home = declaration?.getSourceFile().fileName || "";
      if (/[\\/]_generated[\\/]api\.(d\.ts|js|ts)$/.test(home)) return path.dirname(path.dirname(home));
      const value = declaration && ts.isVariableDeclaration(declaration) && unwrap(declaration.initializer);
      symbol = value && ts.isIdentifier(value) ? checker.getSymbolAtLocation(value) : null;
    }
    return null;
  }

  function unwrap(n) {
    while (n && (ts.isParenthesizedExpression(n) || ts.isAsExpression(n) || ts.isNonNullExpression(n))) n = n.expression;
    return n;
  }
};
