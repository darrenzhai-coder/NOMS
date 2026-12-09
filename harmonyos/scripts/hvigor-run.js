/*
 * NOM HarmonyOS ASCII build runner.
 * hvigor 6.22.3 rejects non-ASCII project paths, so the repo (Chinese path) is
 * mirrored to an ASCII directory first, then this script invokes hvigor there.
 *
 * Usage: node scripts/hvigor-run.js [assembleHap|clean|...]
 */
const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const DEVECO = process.env.DEVECO_STUDIO_HOME || 'D:\\ruanjian\\DevEco Studio';
const WORK = process.env.NOM_ASCII_DIR || 'D:\\nom-harmony-work';
const TASK = process.argv[2] || 'assembleHap';

function mirror(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const name of fs.readdirSync(src)) {
    if (name === '.hvigor' || name === 'oh_modules' || name === 'build') continue;
    const from = path.join(src, name);
    const to = path.join(dst, name);
    const stat = fs.statSync(from);
    if (stat.isDirectory()) {
      mirror(from, to);
    } else {
      fs.copyFileSync(from, to);
    }
  }
}

const repoRoot = path.resolve(__dirname, '..');
if (path.resolve(repoRoot) !== path.resolve(WORK)) {
  mirror(repoRoot, WORK);
}

const env = { ...process.env };
env.PATH = [
  path.join(DEVECO, 'jbr', 'bin'),
  path.join(DEVECO, 'tools', 'node'),
  path.join(DEVECO, 'tools', 'ohpm', 'bin'),
  'C:\\Windows\\System32',
  'C:\\Windows'
].join(';');
env.JAVA_HOME = path.join(DEVECO, 'jbr');
env.NODE_HOME = path.join(DEVECO, 'tools', 'node');
env.DEVECO_SDK_HOME = path.join(DEVECO, 'sdk');

const nodeExe = path.join(DEVECO, 'tools', 'node', 'node.exe');
const hvigorEntry = path.join(DEVECO, 'tools', 'hvigor', 'bin', 'hvigorw.js');

const result = spawnSync(nodeExe, [hvigorEntry, TASK, '--no-daemon'], {
  cwd: WORK,
  env,
  stdio: 'inherit'
});
process.exit(result.status === null ? 1 : result.status);