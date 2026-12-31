/*
 * GitHub runs this after npm run deploy, when HiveHub.exe is made and works
 * (.github/workflows/publish.yml). It puts the program on the releases page,
 * together with version.json. Every HiveHub reads that file to see whether
 * there is something newer (hivehub/update.py). After that Cloudflare tells it
 * to everybody who has HiveHub open (worker/updates.js).
 *
 * The version tag comes last, so a version with a tag is always complete.
 */
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PROJECT_ROOT, getAppVersion } from './app-version.mjs';
import { pendingDeployVersion } from './deploy.mjs';

const FOLDER = join(PROJECT_ROOT, 'dist');

/** What version.json says about the program. */
export function describe(program, { version, updatedAt }) {
  return {
    version,
    updatedAt,
    size: program.length,
    sha256: createHash('sha256').update(program).digest('hex'),
  };
}

/**
 * Says it to Cloudflare, that looks here whether it's true. GitHub can need a
 * moment before the files are there. Without Cloudflare the version is still
 * published, and then every HiveHub finds it a bit later by itself.
 */
export async function tellCloudflare(address, version, { tries = 6, pause = 5000 } = {}) {
  let why;
  for (let i = 0; i < tries; i++) {
    if (i) await new Promise((done) => setTimeout(done, pause));
    try {
      const said = await fetch(`${address}/newest`, { method: 'POST', body: JSON.stringify({ version }), signal: AbortSignal.timeout(10_000) });
      if (said.ok) return true;
      why = `${said.status} ${await said.text()}`;
    } catch (error) {
      why = error.message;
    }
  }
  console.warn(`Cloudflare couldn't tell everybody about it: ${why}`);
  return false;
}

function run(program, args, { allowFailure = false } = {}) {
  const result = spawnSync(program, args, { cwd: PROJECT_ROOT, encoding: 'utf8', windowsHide: true });
  if (result.error) throw result.error;
  if (result.status !== 0 && !allowFailure) {
    throw new Error(`${program} ${args.slice(0, 3).join(' ')} failed: ${(result.stderr || '').trim()}`);
  }
  return { ok: result.status === 0, text: (result.stdout || '').trim() };
}

async function main() {
  const about = await getAppVersion();
  const tag = `v${about.version}`;
  if (!pendingDeployVersion(run('git', ['log', '-1', '--format=%s']).text, about.version)) {
    throw new Error(`The last commit isn't "Deploy ${tag}". Use npm run deploy.`);
  }
  const program = await readFile(join(FOLDER, 'HiveHub.exe'));
  await writeFile(join(FOLDER, 'version.json'), `${JSON.stringify(describe(program, about), null, 2)}\n`);

  // An earlier try can have left a release behind that never got published.
  const earlier = run('gh', ['release', 'view', tag, '--json', 'isDraft', '--jq', '.isDraft'], { allowFailure: true });
  if (earlier.ok && earlier.text === 'true') run('gh', ['release', 'delete', tag, '--yes']);

  // gh uploads the files first, and only then shows the release and makes the tag.
  run('gh', [
    'release',
    'create',
    tag,
    'dist/HiveHub.zip',
    'dist/HiveHub.exe',
    'dist/version.json',
    '--title',
    `HiveHub ${tag}`,
    '--notes',
    'New here? Download **HiveHub.zip**, open it and start HiveHub.exe.\n\nDo you have HiveHub already? Then it finds this version by itself.',
    '--target',
    run('git', ['rev-parse', 'HEAD']).text,
    '--latest',
  ]);
  const { address } = JSON.parse(await readFile(join(PROJECT_ROOT, 'hivehub/cloud.json'), 'utf8'));
  const told = await tellCloudflare(address, about.version);
  console.log(`Published ${tag} with HiveHub.exe (${(program.length / 1e6).toFixed(0)} MB)${told ? ', and told it to everybody who has it open' : ''}`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    await main();
  } catch (error) {
    console.error(`Publishing stopped: ${error.message}`);
    process.exitCode = 1;
  }
}
