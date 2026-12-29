/*
 * The part of HiveHub that runs on Cloudflare. hivehub/cloud.py in the app asks it these things:
 *
 *   POST /login    {token}                    What Roblox says about you (worker/roblox.js). Gives {key}
 *   GET  /mine?after=1798570000               What you collected the last time
 *   PUT  /mine     {age, hive, book, stack}   What you collected just now, or `age` seconds ago
 *   POST /logout                              The key doesn't work anymore
 *
 * All but the first need that key: "Authorization: Bearer <key>". The answer to both ways of /mine is {collected, mine}: when
 * the newest of what you collected is from, and that itself when the app doesn't have it yet.
 *
 * People can have an older app for a while. So this always has to work with those too.
 */
import { forgetOldLogins, logIn, logOut, now, personOf } from './logins.js';
import { whoIs } from './roblox.js';

const MOST = 200_000; // letters. A full hive with all stickers is about 25 thousand
const LONG_AGO = 10 * 365 * 24 * 3600;

const answer = (what, status = 200) =>
  new Response(typeof what === 'string' ? what : JSON.stringify(what), {
    status,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' },
  });
const no = (status, error) => answer({ error }, status);

/** What the app sent, or null when that isn't something it would send. */
async function sent(request) {
  if (!(Number(request.headers.get('Content-Length')) <= MOST)) return null;
  const text = await request.text();
  if (text.length > MOST) return null;
  try {
    const letter = JSON.parse(text);
    return letter && typeof letter === 'object' ? letter : null;
  } catch {
    return null;
  }
}

/** Whether somebody does this too often. When the counting itself has a problem, everything is fine. */
async function tooOften(limiter, who) {
  try {
    return limiter && who ? !(await limiter.limit({ key: String(who) })).success : false;
  } catch {
    return false;
  }
}

async function login(request, env) {
  if (await tooOften(env.LOGIN_RATE_LIMIT, request.headers.get('CF-Connecting-IP'))) return no(429, 'too often');
  const person = await whoIs((await sent(request))?.token, env);
  if (person.wrong) {
    console.warn(`Somebody couldn't log in: ${person.wrong}`);
    return no(403, person.wrong);
  }
  return answer({ key: await logIn(env, person) });
}

/** The newest that this person has, when the app has something older. */
async function newest(env, person, after) {
  const found = await env.USERDATA.prepare('SELECT collected, CASE WHEN collected > ?2 THEN mine END AS mine FROM people WHERE id = ?1')
    .bind(person, after)
    .first();
  // mine is already JSON
  return answer(`{"collected":${found.collected ?? 0}${found.mine ? `,"mine":${found.mine}` : ''}}`);
}

async function give(request, env, person) {
  return newest(env, person, Number(new URL(request.url).searchParams.get('after')) || 0);
}

const isObject = (one) => one !== null && typeof one === 'object' && !Array.isArray(one);

async function take(request, env, person) {
  const letter = await sent(request);
  const right =
    letter &&
    Number.isFinite(letter.age) &&
    Array.isArray(letter.hive) &&
    letter.hive.length <= 50 &&
    letter.hive.every(isObject) &&
    [letter.book, letter.stack].every((one) => one === null || isObject(one));
  if (!right) return no(400, 'this is not a hive');
  // The clock of a computer can be wrong, so the app says how long ago it was.
  const collected = now() - Math.round(Math.min(Math.max(letter.age, 0), LONG_AGO));
  const mine = JSON.stringify({ hive: letter.hive, book: letter.book, stack: letter.stack });
  const saved = await env.USERDATA.prepare('UPDATE people SET collected = ?2, mine = ?3 WHERE id = ?1 AND (collected IS NULL OR collected <= ?2)')
    .bind(person, collected, mine)
    .run();
  if (saved.meta.changes) return answer({ collected });
  return newest(env, person, 0); // another computer has something newer
}

async function logout(request, env) {
  await logOut(request, env);
  return answer({});
}

/** Only for who shows a key that works. */
const withKey = (what) => async (request, env) => {
  const person = await personOf(request, env);
  if (person === null) return no(401, 'log in again');
  if (await tooOften(env.MINE_RATE_LIMIT, person)) return no(429, 'too often');
  return what(request, env, person);
};

const WAYS = {
  'GET /': async () => answer({ hello: 'This is HiveHub.' }),
  'POST /login': login,
  'POST /logout': logout,
  'GET /mine': withKey(give),
  'PUT /mine': withKey(take),
};

export default {
  async fetch(request, env) {
    const what = WAYS[`${request.method} ${new URL(request.url).pathname}`];
    if (!what) return no(404, 'there is nothing here');
    try {
      return await what(request, env);
    } catch (problem) {
      console.error(problem);
      return no(500, 'something went wrong');
    }
  },
  async scheduled(_, env) {
    await forgetOldLogins(env);
  },
};
