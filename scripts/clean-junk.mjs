#!/usr/bin/env node
// Cleans macOS AppleDouble (._*), .DS_Store, Thumbs.db, stale temp/log/archive folders,
// duplicate root WebGL.zip, Python/Blender backup artifacts, and orphaned Unity .meta files.

import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, rmSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');

let removedFiles = 0;
let removedDirs = 0;
let reclaimedBytes = 0;

function dirSize(p) {
  let sum = 0;
  try {
    const st = statSync(p);
    if (!st.isDirectory()) return st.size;
    for (const ent of readdirSync(p, { withFileTypes: true })) {
      sum += dirSize(join(p, ent.name));
    }
  } catch {
    // ignore transient FS errors
  }
  return sum;
}

function removePath(p, isDir = false) {
  if (!existsSync(p)) return;
  try {
    reclaimedBytes += dirSize(p);
    rmSync(p, { recursive: true, force: true });
    if (isDir) removedDirs++;
    else removedFiles++;
  } catch (err) {
    console.warn(`[clean] Could not remove ${p}: ${err.message}`);
  }
}

// 1. Remove known stale root/temp/log directories & duplicate root archive
// Guard unity/Temp & unity/Logs if Unity Editor currently has the project open
const editorOpen = existsSync(join(rootDir, 'unity', 'Temp', 'UnityLockfile'));
const staleTargets = [
  { path: join(rootDir, 'Library'), isDir: true },        // stray root Library (actual Unity cache is unity/Library)
  { path: join(rootDir, '.nr-archive'), isDir: true },    // legacy Oct baseline snapshot
  ...(!editorOpen
    ? [
        { path: join(rootDir, 'unity', 'Temp'), isDir: true }, // temporary compile/lock artifacts
        { path: join(rootDir, 'unity', 'Logs'), isDir: true }, // old editor & build logs
      ]
    : []),
];
for (const t of staleTargets) {
  if (existsSync(t.path)) {
    console.log(`[clean] Removing stale path: ${t.path.slice(rootDir.length + 1)}`);
    removePath(t.path, t.isDir);
  }
}

// Remove duplicate root WebGL.zip if unity/Builds/WebGL.zip already exists
const rootZip = join(rootDir, 'WebGL.zip');
const buildsZip = join(rootDir, 'unity', 'Builds', 'WebGL.zip');
if (existsSync(rootZip) && existsSync(buildsZip)) {
  console.log('[clean] Removing duplicate root WebGL.zip (canonical archive kept in unity/Builds/WebGL.zip)');
  removePath(rootZip, false);
}

// 2. Recursively sweep AppleDouble (._*), .DS_Store, Thumbs.db, __pycache__, *.pyc, *.blend1, *.swp, *.tmp
function sweepDir(dir) {
  let entries;
  try {
    entries = readdirSync(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const ent of entries) {
    const full = join(dir, ent.name);
    if (ent.name === '._.git') continue;
    if (ent.name.startsWith('._') || ent.name === '.DS_Store' || ent.name === 'Thumbs.db') {
      removePath(full, ent.isDirectory());
      continue;
    }
    if (ent.isDirectory()) {
      if (ent.name === '__pycache__') {
        removePath(full, true);
        continue;
      }
      if (ent.name === 'node_modules' || ent.name === '.git') continue;
      // Skip deep Unity Library internal caches (tens of thousands of Bee/Burst files on ExFAT)
      if (ent.name === 'Library' && dir.endsWith('unity')) continue;
      sweepDir(full);
    } else if (
      ent.name.endsWith('.pyc') ||
      ent.name.endsWith('.blend1') ||
      ent.name.endsWith('.swp') ||
      ent.name.endsWith('.tmp') ||
      ent.name.startsWith('npm-debug.log')
    ) {
      removePath(full, false);
    }
  }
}

sweepDir(rootDir);

// 2b. Fast native macOS dot_clean + AppleDouble (._* incl. com.apple.provenance) + .DS_Store purge
// inside unity/Library (prevents Unity 6 C++ AssetDatabase stoull & Mono.Cecil crashes on ExFAT volumes)
const unityLibDir = join(rootDir, 'unity', 'Library');
if (process.platform === 'darwin') {
  rmSync('/tmp/rise-unity-apfs', { recursive: true, force: true });
  try {
    execFileSync('/usr/sbin/dot_clean', ['-m', rootDir], { stdio: 'ignore' });
  } catch {
    // ignore transient dot_clean warnings on locked files
  }
  if (existsSync(unityLibDir)) {
    try {
      const out = execFileSync(
        '/usr/bin/find',
        [unityLibDir, '(', '-name', '._*', '-o', '-name', '.DS_Store', ')', '-print', '-exec', 'rm', '-f', '{}', '+'],
        { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 }
      );
      const libCleaned = out.split('\n').filter(Boolean).length;
      if (libCleaned > 0) {
        removedFiles += libCleaned;
        reclaimedBytes += libCleaned * 4096;
        console.log(`[clean] Purged ${libCleaned} AppleDouble/.DS_Store files inside unity/Library.`);
      }
    } catch (err) {
      console.warn(`[clean] Warning sweeping unity/Library: ${err.message}`);
    }
  }
}

// 3. Sweep orphaned Unity .meta files under unity/Assets (where the target asset/folder was deleted)
function sweepOrphanedMetas(dir) {
  if (!existsSync(dir)) return;
  for (const ent of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, ent.name);
    if (ent.isDirectory()) {
      sweepOrphanedMetas(full);
    } else if (ent.name.endsWith('.meta')) {
      const target = full.slice(0, -5);
      if (!existsSync(target)) {
        console.log(`[clean] Removing orphaned meta: ${full.slice(rootDir.length + 1)}`);
        removePath(full, false);
      }
    }
  }
}

sweepOrphanedMetas(join(rootDir, 'unity', 'Assets'));

const mb = (reclaimedBytes / (1024 * 1024)).toFixed(2);
console.log(`[clean] Done: removed ${removedFiles} junk files and ${removedDirs} stale directories (${mb} MB reclaimed).`);
