// Shared by the scripts that use TypeScript. The analysed repo is only ever read, never run.
"use strict";
const path = require("path");

// The compiler options and files of the tsconfig that covers *file*, staying inside *repo*.
exports.projectOf = function (ts, repo, file) {
  const defaults = { allowJs: true, jsx: ts.JsxEmit.Preserve, noEmit: true, skipLibCheck: true };
  const config = ts.findConfigFile(path.dirname(path.join(repo, file)), ts.sys.fileExists) || "";
  if (!config.startsWith(repo + path.sep)) {
    const guess = { moduleResolution: ts.ModuleResolutionKind.Bundler, module: ts.ModuleKind.ESNext };
    return { config: "", options: { ...defaults, ...guess }, files: [] };
  }
  const read = ts.readConfigFile(config, ts.sys.readFile).config || {};
  const parsed = ts.parseJsonConfigFileContent(read, ts.sys, path.dirname(config));
  return { config, options: { ...parsed.options, ...defaults }, files: parsed.fileNames };
};
