import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { PROJECT_ROOT, VERSION_FILE, getAppVersion, nextVersion } from './app-version.mjs';

// "npm run version:next" counts the version up. With "same" it keeps the
// number and only writes down the time, for the very first version on GitHub.
const path = join(PROJECT_ROOT, VERSION_FILE);
const config = JSON.parse(await readFile(path, 'utf8'));
if (process.argv[2] !== 'same') config.version = nextVersion(config.version);
// A timezone-independent instant; the app shows the date in the bottom right corner.
config.updatedAt = new Date().toISOString();
await writeFile(path, `${JSON.stringify(config, null, 2)}\n`);
const { version, revision } = await getAppVersion();
console.log(`BBScalc is now v${version} · ${revision}`);
