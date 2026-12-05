"use strict";

const fs = require("node:fs");
const Module = require("node:module");
const path = require("node:path");

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const FRONTEND_DIR = path.join(REPO_ROOT, "frontend");
const FRONTEND_SRC = path.join(FRONTEND_DIR, "src");
const FRONTEND_NODE_MODULES = path.join(FRONTEND_DIR, "node_modules");

const ts = require(path.join(FRONTEND_NODE_MODULES, "typescript"));

const originalResolveFilename = Module._resolveFilename;
Module._resolveFilename = function resolveWithAlias(request, parent, isMain, options) {
  let mapped = request;
  if (mapped.startsWith("@/")) {
    mapped = path.join(FRONTEND_SRC, mapped.slice(2));
  }
  try {
    return originalResolveFilename.call(this, mapped, parent, isMain, options);
  } catch (err) {
    if (!mapped.startsWith(".") && !path.isAbsolute(mapped)) {
      const nextOptions = {
        ...(options || {}),
        paths: [
          ...(options && Array.isArray(options.paths) ? options.paths : []),
          FRONTEND_NODE_MODULES,
        ],
      };
      return originalResolveFilename.call(this, mapped, parent, isMain, nextOptions);
    }
    throw err;
  }
};

function registerTsExtension(ext) {
  require.extensions[ext] = function compileTs(mod, filename) {
    const source = fs.readFileSync(filename, "utf8");
    const result = ts.transpileModule(source, {
      fileName: filename,
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2020,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
        moduleResolution: ts.ModuleResolutionKind.Node10,
      },
    });
    return mod._compile(result.outputText, filename);
  };
}

registerTsExtension(".ts");
registerTsExtension(".tsx");

require(path.join(__dirname, "phase2b_regression.test.tsx"));
