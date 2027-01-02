/*
 * npm run return <version>   puts the code of a version that was deployed to
 * GitHub back into your folder, for example: npm run return 0.05
 *   npm run return            lists the versions you can go back to
 *   npm run return last       the newest deployed version
 *   npm run return previous   the one before that
 *
 * Nothing is committed, pushed or deployed. Your folder just gets that
 * version's files (files that did not exist then are removed), so you can try
 * it with npm run dev. npm run deploy then publishes it as a new version.
 * Changes you had not saved to Git are put aside first (git stash), so
 * nothing is lost. app-version.json keeps its current number, so the next
 * deploy always counts upwards.
 *
 * The part that runs on Cloudflare stays the newest one. Its tables can't go
 * back, and that part works with every version of the app. How a version is
 * published belongs to that, so that stays the newest one too.
 */
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const VERSION_TAG = /^v(\d+)\.(\d+)$/;
const SCRIPT_FILE = 'scripts/release/return-version.mjs';
const SCRIPT_COMMAND = 'node scripts/release/return-version.mjs';
/** Everything that stays the newest one, with its own tests. */
export const NEWEST = [
  'worker',
  'migrations',
  'wrangler.jsonc',
  'scripts',
  'package.json',
  '.github',
  'tests/cloudflare.mjs',
  'tests/needs.json',
  'tests/people.mjs',
  ...['worker', 'market', 'trades', 'rules', 'line', 'release'].map((name) => `tests/${name}.test.mjs`),
];

function run(args, { allowFailure = false } = {}) {
  const result = spawnSync('git', args, { cwd: ROOT, encoding: 'utf8', windowsHide: true });
  if (result.error) throw result.error;
  if (result.status !== 0 && !allowFailure) {
    throw new Error(`git ${args.join(' ')} failed: ${(result.stderr || '').trim()}`);
  }
  return { ok: result.status === 0, text: (result.stdout || '').trim() };
}

/** "0.05" or "v0.05" becomes "v0.05"; anything else is null. */
function tagForVersion(value) {
  const match = /^v?(\d+\.\d+)$/i.exec(String(value ?? '').trim());
  return match ? `v${match[1]}` : null;
}

/** Version tags, newest first (numerically, so v0.10 comes after v0.09). */
export function sortedVersionTags(tags) {
  return tags
    .filter((tag) => VERSION_TAG.test(tag))
    .sort((a, b) => {
      const [, majorA, minorA] = VERSION_TAG.exec(a);
      const [, majorB, minorB] = VERSION_TAG.exec(b);
      return Number(majorB) - Number(majorA) || Number(minorB) - Number(minorA);
    });
}

/** Which tag an argument means: a version number, "last" or "previous". */
export function chooseTag(argument, tags) {
  const newest = sortedVersionTags(tags);
  const word = String(argument ?? '')
    .trim()
    .toLowerCase();
  if (word === 'last') return newest[0] ?? null;
  if (word === 'previous' || word === 'prev') return newest[1] ?? null;
  return tagForVersion(word);
}

/** package.json without the "return" command, which this script keeps in every version. */
function packageWithoutReturn(text) {
  try {
    const data = JSON.parse(text);
    if (data.scripts) delete data.scripts.return;
    return JSON.stringify(data);
  } catch {
    return text;
  }
}

/** The restored files must not take this command away: put it back if they did. */
function keepReturnCommand(ownSource) {
  mkdirSync(dirname(resolve(ROOT, SCRIPT_FILE)), { recursive: true });
  writeFileSync(resolve(ROOT, SCRIPT_FILE), ownSource);
  const path = resolve(ROOT, 'package.json');
  const text = readFileSync(path, 'utf8');
  const data = JSON.parse(text);
  if (data.scripts?.return === SCRIPT_COMMAND) return;
  data.scripts = { ...data.scripts, return: SCRIPT_COMMAND };
  const indent = /^\{\n(\s+)"/.exec(text)?.[1] ?? '  ';
  writeFileSync(path, `${JSON.stringify(data, null, indent)}\n`);
}

function listVersions(tags) {
  const newest = sortedVersionTags(tags).slice(0, 15);
  if (!newest.length) {
    console.log('No deployed versions found on GitHub yet.');
    return;
  }
  console.log('Versions you can go back to (newest first):\n');
  for (const tag of newest) {
    const date = run(['log', '-1', '--format=%cd', '--date=short', tag], { allowFailure: true });
    console.log(`  ${tag.slice(1).padEnd(8)} ${date.text}`);
  }
  console.log(
    '\nUse: npm run return <version>   (for example: npm run return ' + newest[0].slice(1) + ')',
  );
  console.log('     npm run return last | previous');
}

function main() {
  if (run(['rev-parse', '--is-inside-work-tree'], { allowFailure: true }).text !== 'true') {
    throw new Error('This folder is not a Git repository.');
  }

  // GitHub is the source of truth: fetch its version tags first.
  const fetched = run(['fetch', 'origin', '--tags', '--force'], { allowFailure: true });
  if (!fetched.ok)
    console.log('Could not reach GitHub; using the versions already on this computer.\n');

  const tags = run(['tag', '--list', 'v*']).text.split('\n').filter(Boolean);
  const argument = process.argv[2];
  if (!argument) return listVersions(tags);

  const tag = chooseTag(argument, tags);
  if (!tag)
    throw new Error(`"${argument}" is not a version. Use for example: npm run return 0.05`);
  if (!tags.includes(tag)) {
    throw new Error(
      `Version ${tag.slice(1)} is not on GitHub. Run npm run return to see the list.`,
    );
  }

  const target = run(['rev-list', '-n', '1', tag]).text;
  // Before 0.14 there was no such part.
  const hasCloudflare = run(['cat-file', '-e', `${tag}:wrangler.jsonc`], { allowFailure: true }).ok;
  const kept = hasCloudflare
    ? run(['ls-tree', '--name-only', 'HEAD', '--', ...NEWEST]).text.split('\n').filter(Boolean)
    : [];
  const sameCode =
    run(
      [
        'diff',
        '--quiet',
        tag,
        '--',
        '.',
        ':!app-version.json',
        ':!package.json',
        `:!${SCRIPT_FILE}`,
        ...kept.map((path) => `:!${path}`),
      ],
      { allowFailure: true },
    ).ok &&
    packageWithoutReturn(run(['show', `${tag}:package.json`]).text) ===
      packageWithoutReturn(readFileSync(resolve(ROOT, 'package.json'), 'utf8'));
  const newFiles = run(['ls-files', '--others', '--exclude-standard']).text;
  if (sameCode && !newFiles) {
    console.log(`Your folder already has the code of ${tag}. Nothing to do.`);
    return;
  }
  const dirty = Boolean(run(['status', '--porcelain']).text);

  if (dirty) {
    const stamp = new Date().toISOString().slice(0, 16).replace('T', ' ');
    run(['stash', 'push', '--include-untracked', '-m', `Before return to ${tag} (${stamp})`]);
    console.log('Your unsaved changes are put aside (git stash), nothing is lost.');
    console.log('Get them back later with: git stash pop\n');
  }

  const ownSource = readFileSync(resolve(ROOT, SCRIPT_FILE), 'utf8');
  // Every file as it was in that version; files that did not exist then go.
  run(['restore', `--source=${tag}`, '--staged', '--worktree', '--', ':/']);
  // Keep the current version number so the next deploy counts upwards.
  run(['restore', '--source=HEAD', '--staged', '--worktree', '--', 'app-version.json', ...kept]);
  keepReturnCommand(ownSource);
  run(['add', '--', SCRIPT_FILE, 'package.json']);

  const summary = run(['diff', '--cached', '--stat', 'HEAD'], { allowFailure: true })
    .text.split('\n')
    .pop();
  console.log(`Your folder now has the code of ${tag} (${target.slice(0, 8)}).`);
  if (summary) console.log(summary.trim());
  console.log('\nNothing is committed or deployed yet.');
  console.log('  Try it:            npm run dev');
  console.log(`  Publish it:        npm run deploy   (as a new version, with the code of ${tag})`);
  console.log(
    '  Go back to now:    npm run return last   or   git stash pop (for your own changes)',
  );
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    main();
  } catch (error) {
    console.error(`\nReturn stopped: ${error.message}`);
    process.exitCode = 1;
  }
}
