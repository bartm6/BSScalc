/* The readable version of the program, and a fingerprint of everything it is made of. */
import { createHash } from 'node:crypto';
import { readFile, readdir } from 'node:fs/promises';
import { join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

export const PROJECT_ROOT = fileURLToPath(new URL('../../', import.meta.url));
export const VERSION_FILE = 'app-version.json';
const directoryRoots = ['hivehub', 'macros', 'build', 'scripts'];
const rootFiles = [VERSION_FILE, 'package.json', 'requirements.txt'];

/** "0.01" becomes [0, 1], so that 0.10 comes after 0.09 and 0.100 after 0.99. */
export function parts(version) {
  const match = /^v?(\d+)\.(\d+)$/.exec(String(version ?? '').trim());
  return match ? [Number(match[1]), Number(match[2])] : null;
}

/** The version after this one: 0.01, 0.02 ... 0.99, 0.100. It never becomes 1 by itself. */
export function nextVersion(version) {
  const found = parts(version);
  if (!found) throw new Error('Expected a version such as 0.01');
  return `${found[0]}.${String(found[1] + 1).padStart(2, '0')}`;
}

async function collectFiles(base, folder, output) {
  let entries;
  try {
    entries = await readdir(join(base, folder), { withFileTypes: true });
  } catch (error) {
    if (error?.code === 'ENOENT') return;
    throw error;
  }
  for (const entry of entries) {
    const path = `${folder}/${entry.name}`;
    if (entry.isDirectory()) {
      if (entry.name !== '__pycache__') await collectFiles(base, path, output);
    } else if (entry.isFile()) output.push(path);
  }
}

export async function getAppVersion(root = PROJECT_ROOT) {
  const config = JSON.parse(await readFile(join(root, VERSION_FILE), 'utf8'));
  if (typeof config.version !== 'string' || !parts(config.version)) {
    throw new Error(`${VERSION_FILE} must contain a version such as "0.01".`);
  }
  const files = [];
  await Promise.all(directoryRoots.map((directory) => collectFiles(root, directory, files)));
  for (const file of rootFiles) {
    try {
      await readFile(join(root, file));
      files.push(file);
    } catch (error) {
      if (error?.code !== 'ENOENT') throw error;
    }
  }
  files.sort();
  const digest = createHash('sha256');
  for (const file of files) {
    // Git can store text with other line ends on Windows; that isn't a change.
    const text = (await readFile(join(root, file))).toString('latin1').replaceAll('\r\n', '\n');
    digest.update(file.split(sep).join('/')).update('\0').update(createHash('sha256').update(text, 'latin1').digest());
  }
  return {
    version: config.version,
    updatedAt: config.updatedAt ?? '',
    revision: digest.digest('hex').slice(0, 8),
    fileCount: files.length,
  };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { version, revision, fileCount } = await getAppVersion();
  console.log(`App version: v${version} · ${revision} (${fileCount} files in ${relative('.', PROJECT_ROOT) || 'this folder'})`);
}
