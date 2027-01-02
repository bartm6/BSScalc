/*
 * The keys of who is logged in, in the table logins. The app gets one when you log in, and shows it every time that it asks
 * something. The table only has the SHA-256 of it. A key works until you log out, or until it wasn't used for 90 days.
 */
export const DAY = 24 * 3600;
const [LASTS, YEAR] = [90 * DAY, 365 * DAY];
const KEY = /^Bearer ([0-9a-f]{64})$/;

export const now = () => Math.floor(Date.now() / 1000);
const hex = (raw) => [...new Uint8Array(raw)].map((byte) => byte.toString(16).padStart(2, '0')).join('');
const hashed = async (key) => hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(key)));
const shown = (request) => KEY.exec(request.headers.get('Authorization') ?? '')?.[1];

/** A new key for this person, who can be here for the first time. */
export async function logIn(env, { id, username, name }) {
  const key = hex(crypto.getRandomValues(new Uint8Array(32)));
  const db = env.USERDATA;
  await db.batch([
    db
      .prepare(
        `INSERT INTO people (id, username, name, since) VALUES (?1, ?2, ?3, ?4)
           ON CONFLICT (id) DO UPDATE SET username = ?2, name = ?3`,
      )
      .bind(id, username, name, now()),
    db.prepare('INSERT INTO logins (key_hash, person, used) VALUES (?1, ?2, ?3)').bind(await hashed(key), id, now()),
  ]);
  return key;
}

/** Who asks: {id, since, collected} and what is in the columns `more`, or null when that key doesn't work. So everything about them is read
 * together. firstToday() gets the number of this person once a day. */
export async function personOf(request, env, firstToday, more = []) {
  const key = shown(request);
  if (!key) return null;
  const hash = await hashed(key);
  const ask = env.USERDATA.prepare(`SELECT ${['id', 'since', 'collected', 'used', ...more]} FROM logins JOIN people ON id = person WHERE key_hash = ?1`);
  const { used, ...person } = (await ask.bind(hash).first()) ?? {};
  if (!used || used < now() - LASTS) return null;
  if (used < now() - DAY) {
    await env.USERDATA.prepare('UPDATE logins SET used = ?2 WHERE key_hash = ?1').bind(hash, now()).run();
    await firstToday(person.id);
  }
  return person;
}

export async function logOut(request, env) {
  const key = shown(request);
  if (key) await env.USERDATA.prepare('DELETE FROM logins WHERE key_hash = ?1').bind(await hashed(key)).run();
}

export async function forgetOldLogins(env) {
  await env.USERDATA.prepare('DELETE FROM logins WHERE used < ?1').bind(now() - LASTS).run();
}

/** Who didn't collect anything for a year and isn't logged in anywhere anymore, is gone. So what they collected goes away. Their own computer
 * still has that, and it's back as soon as they log in again. */
export async function forgetOldThings(env) {
  const who = 'collected < ?1 AND id NOT IN (SELECT person FROM logins)';
  await env.USERDATA.prepare(`UPDATE people SET collected = NULL, mine = NULL WHERE ${who}`).bind(now() - YEAR).run();
}
