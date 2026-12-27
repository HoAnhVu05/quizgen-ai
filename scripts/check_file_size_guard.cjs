#!/usr/bin/env node
/**
 * 400-line file size ratchet guard.
 * - Fails if any non-exempt file NOT in scripts/file_size_baseline.json exceeds 400 lines.
 * - Fails if any file IN the baseline grows beyond its recorded line count.
 * - Supports --init (one-time baseline creation) and --ratchet-down (only lowers or removes entries).
 */

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const BASELINE_PATH = path.join(__dirname, 'file_size_baseline.json');
const MAX_LINES = 400;

const EXEMPT_FILES = new Set([
  'services/document-service/src/worker_kit/quizgen_worker.py',
]);

const SKIP_DIRS = new Set(['node_modules', '__pycache__', '.venv', 'venv', 'dist']);

const SCAN_ROOTS = [
  { dir: 'services', exts: new Set(['.py']) },
  { dir: 'api-gateway', exts: new Set(['.py']) },
  { dir: 'src', exts: new Set(['.ts', '.tsx']) },
];

function toPosix(relPath) {
  return relPath.split(path.sep).join('/');
}

function countLines(absPath) {
  const raw = fs.readFileSync(absPath, 'utf8');
  if (raw.length === 0) return 0;
  return raw.replace(/\r?\n$/, '').split(/\r?\n/).length;
}

function walkFiles(absDir, exts, out) {
  if (!fs.existsSync(absDir)) return;
  const entries = fs.readdirSync(absDir, { withFileTypes: true });
  for (const entry of entries) {
    if (SKIP_DIRS.has(entry.name)) continue;
    const fullPath = path.join(absDir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(fullPath, exts, out);
    } else if (entry.isFile()) {
      const ext = path.extname(entry.name);
      if (exts.has(ext)) {
        out.push(fullPath);
      }
    }
  }
}

function scanAll() {
  const counts = {};
  for (const spec of SCAN_ROOTS) {
    const files = [];
    walkFiles(path.join(ROOT, spec.dir), spec.exts, files);
    for (const f of files) {
      const rel = toPosix(path.relative(ROOT, f));
      if (EXEMPT_FILES.has(rel)) continue;
      counts[rel] = countLines(f);
    }
  }
  return counts;
}

function sortObject(obj) {
  const out = {};
  for (const k of Object.keys(obj).sort((a, b) => a.localeCompare(b))) {
    out[k] = obj[k];
  }
  return out;
}

function readBaseline() {
  if (!fs.existsSync(BASELINE_PATH)) {
    return null;
  }
  return JSON.parse(fs.readFileSync(BASELINE_PATH, 'utf8'));
}

function writeBaseline(data) {
  const sorted = sortObject(data);
  fs.writeFileSync(BASELINE_PATH, JSON.stringify(sorted, null, 2) + '\n', 'utf8');
}

function main() {
  const args = new Set(process.argv.slice(2));
  const isInit = args.has('--init');
  const isRatchetDown = args.has('--ratchet-down');

  const counts = scanAll();
  const totalScanned = Object.keys(counts).length;

  if (isInit) {
    if (fs.existsSync(BASELINE_PATH)) {
      console.error('[file-size] Baseline already exists. Use --ratchet-down instead of --init.');
      process.exit(1);
    }
    const baseline = {};
    for (const [rel, lines] of Object.entries(counts)) {
      if (lines > MAX_LINES) baseline[rel] = lines;
    }
    writeBaseline(baseline);
    console.log(
      `[file-size] Initialized baseline: ${Object.keys(baseline).length} files > ${MAX_LINES} lines (scanned ${totalScanned}).`
    );
    return;
  }

  const baseline = readBaseline();
  if (!baseline) {
    console.error('[file-size] Missing scripts/file_size_baseline.json. Run with --init once.');
    process.exit(1);
  }

  const violations = [];
  const shrunk = [];
  const removed = [];

  for (const [rel, lines] of Object.entries(counts)) {
    const limit = Object.prototype.hasOwnProperty.call(baseline, rel) ? baseline[rel] : MAX_LINES;
    if (lines > limit) {
      violations.push({ rel, lines, limit, isNew: !Object.prototype.hasOwnProperty.call(baseline, rel) });
    } else if (Object.prototype.hasOwnProperty.call(baseline, rel) && lines < baseline[rel]) {
      if (lines <= MAX_LINES) {
        removed.push({ rel, prev: baseline[rel], now: lines });
      } else {
        shrunk.push({ rel, prev: baseline[rel], now: lines });
      }
    }
  }

  // Also drop deleted files during ratchet-down
  const deleted = Object.keys(baseline).filter((rel) => !Object.prototype.hasOwnProperty.call(counts, rel));

  if (isRatchetDown) {
    if (violations.length > 0) {
      console.error('[file-size] Cannot ratchet down while violations exist:');
      for (const v of violations.sort((a, b) => a.rel.localeCompare(b.rel))) {
        console.error(`  - ${v.rel}: ${v.lines} > ${v.limit}${v.isNew ? ' (new/unlisted)' : ' (grew)'}`);
      }
      process.exit(1);
    }
    const next = { ...baseline };
    for (const r of removed) delete next[r.rel];
    for (const d of deleted) delete next[d];
    for (const s of shrunk) next[s.rel] = s.now;
    writeBaseline(next);
    console.log(
      `[file-size] Ratcheted down: removed=${removed.length}, deleted=${deleted.length}, shrunk=${shrunk.length}, remaining=${Object.keys(next).length}.`
    );
    return;
  }

  console.log(
    `[file-size] Scanned ${totalScanned} files | baseline=${Object.keys(baseline).length} | exempt=${EXEMPT_FILES.size}`
  );
  if (shrunk.length + removed.length > 0) {
    console.log(
      `[file-size] Info: ${removed.length} file(s) dropped <= ${MAX_LINES}L and ${shrunk.length} shrank. Run with --ratchet-down to tighten baseline.`
    );
  }
  if (violations.length > 0) {
    console.error(`[file-size] FAILED: ${violations.length} violation(s):`);
    for (const v of violations.sort((a, b) => a.rel.localeCompare(b.rel))) {
      console.error(
        `  - ${v.rel}: ${v.lines} lines (limit ${v.limit}${v.isNew ? ', new/unlisted > 400' : ', grew past baseline'})`
      );
    }
    process.exit(1);
  }
  console.log('[file-size] PASSED: 0 violations.');
}

main();
