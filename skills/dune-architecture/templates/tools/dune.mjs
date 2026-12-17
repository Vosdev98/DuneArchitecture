#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const USAGE = `Architecture checker for JavaScript and TypeScript projects.

  dune.mjs check [files...]   check the whole project, or just these files
  dune.mjs check --hook       check the file named in a PostToolUse event on stdin
  dune.mjs check --stop       check the whole project from a Stop event on stdin
  dune.mjs new <name>         create a feature from the project's template

Exit codes: 0 clean, 2 violations found (Claude Code feeds stderr back to the agent).`;

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = fs.realpathSync(path.dirname(HERE));
const RULES = JSON.parse(fs.readFileSync(path.join(HERE, 'dune-rules.json'), 'utf8'));
const TEMPLATE = path.join(ROOT, '.claude', 'skills', 'new-feature', 'template');
const SOURCE = /\.(?:[cm]?[jt]s|[jt]sx)$/;
const SKIP_DIRS = new Set(['node_modules', 'dist', 'build', 'out', 'coverage', 'release', 'scripts']);
const PROCESSES = new Set(['electron-main', 'electron-preload', 'electron-renderer', 'shared']);
const MAX_REPORTED = 40;

const EFFECTS = new Set(['useEffect', 'useLayoutEffect', 'useInsertionEffect']);
const TIMERS = new Set(['setTimeout', 'setInterval', 'setImmediate', 'requestAnimationFrame', 'requestIdleCallback']);
const GLOBALS = new Set(['window', 'globalThis', 'self', 'global']);
const STORAGE = new Set(['localStorage', 'sessionStorage', 'indexedDB']);
const DATABASES = new Set(['better-sqlite3', 'sqlite3', 'node:sqlite', 'electron-store', 'idb', 'localforage']);
const FILE_WRITES = /^(?:writeFile|appendFile|createWriteStream|write|rm|unlink|rename|copyFile)(?:Sync)?$/;
const FILE_MODULES = new Set(['fs', 'node:fs', 'fs/promises', 'node:fs/promises']);

const ts = loadParser();

function loadParser() {
  const require = createRequire(path.join(ROOT, 'package.json'));
  for (const name of ['dune-parser', 'typescript']) {
    try {
      const candidate = require(name);
      if (typeof candidate.createSourceFile === 'function' && candidate.SyntaxKind) return candidate;
    } catch (error) {
      if (!['MODULE_NOT_FOUND', 'ERR_PACKAGE_PATH_NOT_EXPORTED'].includes(error.code)) throw error;
    }
  }
  return null;
}

function classify(parts) {
  let rest = parts[0] === 'src' ? parts.slice(1) : parts;
  const process = PROCESSES.has(rest[0]) ? rest[0] : null;
  if (process) rest = rest.slice(1);
  if (rest[0] === 'features') return { process, zone: 'feature', feature: rest[1] ?? null, rest: rest.slice(2) };
  if (rest[0] === 'core') return { process, zone: 'core', feature: null, rest: rest.slice(1) };
  return { process, zone: process ? 'core' : 'outside', feature: null, rest };
}

const isClient = (place) => place.zone === 'core' && place.rest[0] === 'client';
const isPrivate = (place) =>
  place.zone === 'core' && place.rest.some((part) => part === 'internal' || /^_(?!_)/.test(part));
const isTest = (rel) => /\.(?:test|spec)\.[cm]?[jt]sx?$/.test(rel) || rel.split('/').includes('__tests__');
const toPosix = (file) => file.split(path.sep).join('/');

function resolveTarget(fromRel, specifier) {
  if (specifier.startsWith('.')) {
    const joined = path.posix.normalize(path.posix.join(path.posix.dirname(fromRel), specifier));
    return joined.startsWith('..') ? null : classify(joined.split('/'));
  }
  const bare = specifier.replace(/^(?:@\/|~\/|#)/, '');
  const place = classify(bare.split('/'));
  return place.zone === 'outside' && !place.process ? null : place;
}

function importViolation(source, target, shown) {
  if (source.process && target.process && source.process !== target.process && target.process !== 'shared') {
    return ['process-boundary', `${source.process} imports ${shown}`];
  }
  if (target.zone === 'feature' && target.feature) {
    if (source.zone === 'core') return ['core-imports-feature', `core imports ${shown}`];
    if (source.zone === 'feature' && source.feature !== target.feature) {
      return ['feature-isolation', `feature '${source.feature}' imports ${shown}`];
    }
    const entry = target.rest[0]?.split('.')[0];
    if (source.zone === 'outside' && entry !== 'entrypoint') {
      return ['entrypoint-only', `imports ${shown}`];
    }
  }
  if (isPrivate(target) && source.zone !== 'core') return ['core-internal', `imports ${shown}`];
  return null;
}

function commentRule(text, line, place) {
  const body = text.replace(/^\/[/*]+!?|\*+\/$/g, '').trim();
  if (line <= 10 && /SPDX-|Copyright|@license/.test(body)) return null;
  if (/^\/\/\/\s*<(?:reference|amd)/.test(text)) return null;
  if (/^(?:@vite-ignore|webpack[A-Z]|[#@]__PURE__|turbopackIgnore)/.test(body)) return null;
  if (/^(?:eslint|@ts-|biome-ignore|prettier-ignore|istanbul|v8 ignore|c8 ignore|oxlint)/.test(body)) {
    return place.zone === 'feature' ? ['suppression', body] : null;
  }
  if (text.startsWith('/**') && place.zone === 'core') return null;
  return ['comment', body.split('\n')[0]];
}

function checkSource(rel, place, source) {
  const kind = /\.[jt]sx$/.test(rel) || /\.js$/.test(rel) ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const file = ts.createSourceFile(rel, source, ts.ScriptTarget.Latest, true, kind);
  const found = [];
  const lineAt = (position) => file.getLineAndCharacterOfPosition(position).line + 1;
  const add = (node, rule, detail) => found.push([lineAt(node.getStart(file)), rule, detail]);

  if (file.parseDiagnostics?.length) {
    const first = file.parseDiagnostics[0];
    return [[lineAt(first.start), 'syntax', ts.flattenDiagnosticMessageText(first.messageText, ' ')]];
  }

  const managed = place.zone !== 'outside';
  const inFeature = place.zone === 'feature';
  const test = isTest(rel);
  const guardsState = managed && !isClient(place) && !test;
  const reactNames = new Set(['React']);
  const jsxText = [];
  const comments = new Map();

  function checkImport(node, specifier) {
    const target = resolveTarget(rel, specifier);
    const problem = target && importViolation(place, target, specifier);
    if (problem) add(node, ...problem);
    const native = specifier === 'electron' || specifier.startsWith('node:') || FILE_MODULES.has(specifier);
    if (place.process === 'electron-renderer' && native && !test) {
      add(node, 'process-boundary', `renderer imports ${specifier}`);
    } else if (guardsState && (DATABASES.has(specifier) || (inFeature && FILE_MODULES.has(specifier)))) {
      add(node, 'state-writer', `imports ${specifier}`);
    }
    if (inFeature && /^(?:node:)?timers(?:\/promises)?$/.test(specifier)) add(node, 'timer', `imports ${specifier}`);
  }

  function checkCall(node) {
    const callee = node.expression;
    const isDynamicImport = callee.kind === ts.SyntaxKind.ImportKeyword;
    const isRequire = ts.isIdentifier(callee) && callee.text === 'require';
    const [first] = node.arguments;
    if ((isDynamicImport || isRequire) && first && ts.isStringLiteralLike(first)) checkImport(node, first.text);

    const member = ts.isPropertyAccessExpression(callee) ? callee : null;
    const owner = member && ts.isIdentifier(member.expression) ? member.expression.text : null;
    const name = ts.isIdentifier(callee) ? callee.text : member?.name.text;
    if (inFeature && TIMERS.has(name) && (!member || GLOBALS.has(owner))) add(node, 'timer', `${name}()`);
    const fileCall = !member || /^(?:fs|fsp|promises)$/.test(owner ?? '');
    if (guardsState && place.zone === 'core' && name && name !== 'write' && fileCall && FILE_WRITES.test(name)) {
      add(node, 'state-writer', `${name}() writes to disk`);
    }
  }

  function checkModuleState(statement) {
    if (!ts.isVariableStatement(statement)) return;
    const constant = (statement.declarationList.flags & ts.NodeFlags.Const) !== 0;
    for (const declaration of statement.declarationList.declarations) {
      const value = declaration.initializer;
      const cache =
        value && ts.isNewExpression(value) && /^(?:Weak)?(?:Map|Set)$/.test(value.expression.getText(file));
      if (!constant || cache) add(declaration, 'global-state', `module-level '${declaration.name.getText(file)}'`);
    }
  }

  function checkNode(node) {
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier) {
      checkImport(node, node.moduleSpecifier.text);
      const clause = node.importClause;
      if (clause && node.moduleSpecifier.text === 'react') {
        if (clause.name) reactNames.add(clause.name.text);
        const bindings = clause.namedBindings;
        if (bindings && ts.isNamespaceImport(bindings)) reactNames.add(bindings.name.text);
        if (bindings && ts.isNamedImports(bindings) && place.zone !== 'core') {
          for (const item of bindings.elements) {
            const name = (item.propertyName ?? item.name).text;
            if (EFFECTS.has(name)) add(item, 'effect', name);
          }
        }
      }
    } else if (ts.isImportTypeNode(node) && ts.isLiteralTypeNode(node.argument)) {
      checkImport(node, node.argument.literal.text);
    } else if (ts.isCallExpression(node)) {
      checkCall(node);
    } else if (ts.isPropertyAccessExpression(node)) {
      const owner = ts.isIdentifier(node.expression) ? node.expression.text : null;
      if (place.zone !== 'core' && EFFECTS.has(node.name.text) && reactNames.has(owner)) {
        add(node, 'effect', `${owner}.${node.name.text}`);
      }
      if (guardsState && GLOBALS.has(owner) && STORAGE.has(node.name.text)) add(node, 'state-writer', node.name.text);
      if (guardsState && owner === 'document' && node.name.text === 'cookie') add(node, 'state-writer', 'document.cookie');
    } else if (ts.isIdentifier(node) && STORAGE.has(node.text) && guardsState) {
      const parent = node.parent;
      const isMemberName = ts.isPropertyAccessExpression(parent) && parent.name === node;
      const isKey = ts.isPropertyAssignment(parent) && parent.name === node;
      if (!isMemberName && !isKey) add(node, 'state-writer', node.text);
    } else if (node.kind === ts.SyntaxKind.AnyKeyword && managed && !test) {
      add(node, 'any-type', 'any');
    } else if (ts.isAsExpression(node) && ts.isAsExpression(node.expression) && managed && !test) {
      if (node.expression.type.kind === ts.SyntaxKind.UnknownKeyword) add(node, 'any-type', 'as unknown as');
    } else if (ts.isCatchClause(node) && managed && node.block.statements.length === 0) {
      add(node, 'swallowed-error', 'empty catch block');
    }
  }

  function collectComments(node) {
    if (node.kind === ts.SyntaxKind.JsxText) {
      jsxText.push([node.pos, node.end]);
      return;
    }
    const keep = (pos, end) => void comments.set(pos, end);
    ts.forEachLeadingCommentRange(source, node.pos === 0 ? (ts.getShebang?.(source)?.length ?? 0) : node.pos, keep);
    ts.forEachTrailingCommentRange(source, node.end, keep);
  }

  (function walk(node) {
    if (ts.isJSDoc(node)) return;
    checkNode(node);
    const children = node.getChildren(file);
    if (children.length === 0) collectComments(node);
    children.forEach(walk);
  })(file);

  if (inFeature && !test) file.statements.forEach(checkModuleState);

  if (managed) {
    for (const [pos, end] of comments) {
      if (jsxText.some(([start, stop]) => pos >= start && pos < stop)) continue;
      const line = lineAt(pos);
      const problem = commentRule(source.slice(pos, end), line, place);
      if (problem) found.push([line, problem[0], `// ${problem[1].slice(0, 60)}`]);
    }
  }
  return found;
}

function checkFile(absolute) {
  const rel = toPosix(path.relative(ROOT, absolute));
  if (rel.startsWith('..') || path.isAbsolute(rel) || !SOURCE.test(rel) || !fs.existsSync(absolute)) return [];
  const parts = rel.split('/');
  if (parts.some((part) => SKIP_DIRS.has(part) || (part.startsWith('.') && part.length > 1))) return [];
  const place = classify(parts);
  const source = fs.readFileSync(absolute, 'utf8').replace(/^﻿/, '');
  const found = checkSource(rel, place, source);
  const lines = source.split(/\r?\n/);
  if (place.zone !== 'outside' && lines.length > RULES.maxLines) {
    found.push([1, 'file-too-big', `${lines.length} lines, limit ${RULES.maxLines}`]);
  }
  for (const rule of RULES.custom) {
    if (!(rule.in ?? ['feature', 'core']).includes(place.zone)) continue;
    const pattern = new RegExp(rule.pattern);
    lines.forEach((text, index) => {
      if (pattern.test(text)) found.push([index + 1, rule.id, text.trim().slice(0, 60)]);
    });
  }
  return found.map(([line, rule, detail]) => ({ path: rel, line, rule, detail }));
}

function featureRoots() {
  const bases = ['', 'src', ...[...PROCESSES].flatMap((name) => [name, `src/${name}`])];
  return bases.map((base) => path.join(ROOT, base, 'features')).filter((dir) => fs.existsSync(dir));
}

function checkShape() {
  const found = [];
  for (const base of featureRoots()) {
    for (const item of fs.readdirSync(base, { withFileTypes: true })) {
      if (item.name.startsWith('.')) continue;
      const name = toPosix(path.relative(ROOT, path.join(base, item.name)));
      if (!item.isDirectory()) {
        found.push({ path: name, line: 1, rule: 'feature-shape', detail: 'loose file' });
      } else if (!fs.readdirSync(path.join(base, item.name)).some((file) => /^entrypoint\.[cm]?[jt]sx?$/.test(file))) {
        found.push({ path: name, line: 1, rule: 'feature-shape', detail: 'no entrypoint file' });
      }
    }
  }
  return found;
}

function* projectFiles(dir = ROOT) {
  for (const item of fs.readdirSync(dir, { withFileTypes: true })) {
    if (item.name.startsWith('.') || SKIP_DIRS.has(item.name)) continue;
    const full = path.join(dir, item.name);
    if (item.isDirectory()) yield* projectFiles(full);
    else yield full;
  }
}

const checkAll = () => [...checkShape(), ...[...projectFiles()].flatMap(checkFile)];

function report(found) {
  if (found.length === 0) return 0;
  const unique = [...new Map(found.map((item) => [JSON.stringify(item), item])).values()].sort(
    (a, b) => a.path.localeCompare(b.path) || a.line - b.line || a.rule.localeCompare(b.rule),
  );
  const fixes = { ...RULES.fixes, ...Object.fromEntries(RULES.custom.map((rule) => [rule.id, rule.fix])) };
  const shown = unique.slice(0, MAX_REPORTED);
  const out = [`Architecture check failed: ${unique.length} violation(s).`];
  for (const item of shown) out.push(`  ${item.path}:${item.line} [${item.rule}] ${item.detail}`);
  if (unique.length > shown.length) out.push(`  ...and ${unique.length - shown.length} more`);
  out.push('How to fix:');
  for (const rule of [...new Set(shown.map((item) => item.rule))].sort()) out.push(`  [${rule}] ${fixes[rule] ?? ''}`);
  fs.writeSync(2, `${out.join('\n')}\n`);
  return 2;
}

function readEvent() {
  try {
    return JSON.parse(fs.readFileSync(0, 'utf8')) ?? {};
  } catch {
    return {};
  }
}

function checkHook() {
  const edited = readEvent().tool_input?.file_path;
  if (typeof edited !== 'string') return 0;
  const absolute = path.resolve(ROOT, edited);
  return fs.existsSync(absolute) ? report(checkFile(fs.realpathSync(absolute))) : 0;
}

function checkStop() {
  const alreadyRetried = readEvent().stop_hook_active === true;
  const result = report(checkAll());
  return result && alreadyRetried ? 1 : result;
}

function newFeature(raw) {
  const words = raw.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase().match(/[a-z0-9]+/g) ?? [];
  if (!/^[a-z]/.test(words[0] ?? '')) {
    console.error('Give the feature a name that starts with a letter, e.g. billing.');
    return 1;
  }
  const title = words.join(' ');
  const tokens = {
    '__snake__': words.join('_'),
    '__kebab__': words.join('-'),
    '__pascal__': words.map((word) => word[0].toUpperCase() + word.slice(1)).join(''),
    '__title__': title[0].toUpperCase() + title.slice(1),
  };
  const fill = (text) => Object.entries(tokens).reduce((out, [token, value]) => out.replaceAll(token, value), text);
  const sources = fs.existsSync(TEMPLATE)
    ? fs.readdirSync(TEMPLATE, { recursive: true }).filter((name) => name.endsWith('.tmpl')).sort()
    : [];
  if (sources.length === 0) {
    console.error(`No template files in ${TEMPLATE}`);
    return 1;
  }
  const planned = sources.map((name) => [path.join(ROOT, fill(name.slice(0, -5))), path.join(TEMPLATE, name)]);
  const existing = planned.find(([target]) => fs.existsSync(target));
  if (existing) {
    console.error(`Already exists: ${toPosix(path.relative(ROOT, existing[0]))}`);
    return 1;
  }
  for (const [target, source] of planned) {
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, fill(fs.readFileSync(source, 'utf8')));
    console.log(`created ${toPosix(path.relative(ROOT, target))}`);
  }
  return 0;
}

function main([command, ...args]) {
  if (command === 'new' && args.length === 1) return newFeature(args[0]);
  if (command !== 'check') {
    console.log(USAGE);
    return 1;
  }
  if (!ts) {
    console.error('dune: no parser found, so the architecture checks did not run. Run: npm i -D dune-parser@npm:typescript@6');
    return 1;
  }
  if (args[0] === '--hook') return checkHook();
  if (args[0] === '--stop') return checkStop();
  if (args.length) return report(args.flatMap((name) => checkFile(path.resolve(name))));
  const result = report(checkAll());
  if (!result) console.log('Architecture check passed.');
  return result;
}

process.exitCode = main(process.argv.slice(2));
