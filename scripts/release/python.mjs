/*
 * The program itself is made with Python. This finds Python on your computer
 * and keeps the packages from requirements.txt in a folder of their own (.venv):
 *
 *   npm run dev      starts HiveHub from the source files
 *   npm run build    makes dist/HiveHub.exe
 *
 * You don't need Python for npm run deploy: GitHub looks for mistakes in the
 * code, tries all parts, makes the program and tries that too, before it
 * publishes anything. That never happens on your own computer, because it
 * opens HiveHub over and over.
 */
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const WINDOWS = process.platform === 'win32';
const VENV = join(ROOT, '.venv');
const VENV_PYTHON = join(VENV, WINDOWS ? 'Scripts/python.exe' : 'bin/python');
const LISTS = ['requirements.txt', 'requirements-dev.txt'];
const VERSIONS = ['3.13', '3.12', '3.11']; // the packages exist for these

function run(program, args, options = {}) {
  return spawnSync(program, args, { cwd: ROOT, stdio: 'inherit', windowsHide: true, ...options });
}

function versionOf(program, args = []) {
  const code = 'import sys; print("%d.%d" % sys.version_info[:2])';
  const found = run(program, [...args, '-c', code], { stdio: ['ignore', 'pipe', 'ignore'], encoding: 'utf8' });
  return found.status === 0 ? found.stdout.trim() : null;
}

/** The first Python on this computer that can be used, as [program, arguments]. */
function findPython() {
  const options = [
    ...(WINDOWS ? VERSIONS.map((version) => ['py', [`-${version}`]]) : []),
    ...VERSIONS.map((version) => [`python${version}`, []]),
    ['python', []],
    ['python3', []],
  ];
  return options.find(([program, args]) => VERSIONS.includes(versionOf(program, args))) ?? null;
}

/** Python with everything the program needs. Installs that when it's missing or changed. */
function preparePython() {
  const lists = LISTS.map((name) => readFileSync(join(ROOT, name), 'utf8').replaceAll('\r\n', '\n'));
  const wanted = createHash('sha256').update(lists.join('\0')).digest('hex');
  const mark = join(VENV, 'installed.txt');
  if (existsSync(VENV_PYTHON) && existsSync(mark) && readFileSync(mark, 'utf8') === wanted) return VENV_PYTHON;
  const python = existsSync(VENV_PYTHON) ? [VENV_PYTHON, []] : findPython();
  if (!python) {
    throw new Error(`Install Python ${VERSIONS[0]} from python.org first, and tick "Add python.exe to PATH".`);
  }
  console.log('Getting the packages for HiveHub (only the first time, and when they change)...');
  const steps = [
    existsSync(VENV_PYTHON) ? null : [python[0], [...python[1], '-m', 'venv', VENV]],
    // --no-deps: the lists have everything in them, so nothing else comes along.
    ...LISTS.map((name) => [VENV_PYTHON, ['-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--no-deps', '-r', name]]),
  ];
  for (const step of steps.filter(Boolean)) {
    if (run(...step).status !== 0) throw new Error('The packages could not be installed.');
  }
  writeFileSync(mark, wanted);
  return VENV_PYTHON;
}

const TASKS = {
  dev: [['-m', 'hivehub']],
  build: [['build/build.py']],
  lint: [['-m', 'ruff', 'check', 'hivehub', 'build', 'tests']],
  test: [['-m', 'pytest', '-q', 'tests']],
};
/** The computer of GitHub can be so busy that a test goes wrong by that. So what went wrong gets one more try, and only when it goes
 * wrong again there is a mistake. */
const FAILED = 1; // what pytest says then. With anything else it couldn't even try them
const ONCE_MORE = { test: ['-m', 'pytest', '-q', '--last-failed', '--last-failed-no-failures', 'none', 'tests'] };

function main() {
  const task = process.argv[2];
  if (!TASKS[task]) throw new Error(`Use: node scripts/release/python.mjs ${Object.keys(TASKS).join(' | ')}`);
  if (!process.env.GITHUB_ACTIONS && (task === 'lint' || task === 'test')) {
    console.log(`GitHub does "${task}" for the Python files, before it publishes.`);
    return;
  }
  const python = process.env.GITHUB_ACTIONS ? 'python' : preparePython(); // on GitHub everything is installed already
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1', ...(task === 'test' && !WINDOWS ? { QT_QPA_PLATFORM: 'offscreen' } : {}) };
  for (const args of TASKS[task]) {
    let { status } = run(python, args, { env });
    if (status === FAILED && ONCE_MORE[task]) {
      console.log('\nTrying once more what went wrong:');
      ({ status } = run(python, ONCE_MORE[task], { env }));
    }
    if (status !== 0) {
      process.exitCode = status || 1;
      return;
    }
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    main();
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
