/*
 * Structure gate for the HarmonyOS module.
 * Checks: page registration, forbidden require(), file length, ASCII file names.
 * Usage: node scripts/check-structure.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const MAX_LINES = 400;
const SKIP_DIRS = new Set(['.hvigor', 'oh_modules', 'build', 'node_modules']);
const failures = [];
const stats = { ets: 0, pages: 0 };

function walk(dir, files) {
  for (const name of fs.readdirSync(dir)) {
    if (SKIP_DIRS.has(name)) {
      continue;
    }
    const full = path.join(dir, name);
    const stat = fs.statSync(full);
    if (stat.isDirectory()) {
      walk(full, files);
    } else {
      files.push(full);
    }
  }
  return files;
}

function fail(message) {
  failures.push(message);
}

const files = walk(ROOT, []);

for (const file of files) {
  const rel = path.relative(ROOT, file).replace(/\\/g, '/');
  if (!/^[\x20-\x7E]*$/.test(rel)) {
    fail(`non-ASCII path: ${rel}`);
  }
  if (!file.endsWith('.ets')) {
    continue;
  }
  stats.ets += 1;
  const text = fs.readFileSync(file, 'utf8');
  const lines = text.split(/\r?\n/).length;
  if (lines > MAX_LINES) {
    fail(`${rel} has ${lines} lines (> ${MAX_LINES})`);
  }
  if (/(^|[^.\w])require\s*\(/.test(text)) {
    fail(`${rel} uses CommonJS require()`);
  }
  if (/\bany\b\s*[;,)=]/.test(text) && /:\s*any\b/.test(text)) {
    fail(`${rel} declares an any type`);
  }
}

const pagesProfile = path.join(ROOT, 'entry/src/main/resources/base/profile/main_pages.json');
const registered = JSON.parse(fs.readFileSync(pagesProfile, 'utf8')).src;
stats.pages = registered.length;
for (const page of registered) {
  const target = path.join(ROOT, 'entry/src/main/ets', `${page}.ets`);
  if (!fs.existsSync(target)) {
    fail(`registered page missing: ${page}`);
  }
}

const pagesDir = path.join(ROOT, 'entry/src/main/ets/pages');
for (const name of fs.readdirSync(pagesDir)) {
  if (!name.endsWith('.ets')) {
    continue;
  }
  const pageName = `pages/${name.replace(/\.ets$/, '')}`;
  const text = fs.readFileSync(path.join(pagesDir, name), 'utf8');
  if (text.includes('@Entry') && registered.indexOf(pageName) < 0) {
    fail(`@Entry page not registered: ${pageName}`);
  }
}

console.log(`checked ${stats.ets} .ets files, ${stats.pages} registered pages`);
if (failures.length > 0) {
  for (const item of failures) {
    console.log(`FAIL ${item}`);
  }
  console.log(`RESULT: ${failures.length} failed`);
  process.exit(1);
}
console.log('RESULT: 0 failed');