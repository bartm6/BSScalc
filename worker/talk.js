/* How the app and this part talk to each other: letters and answers in JSON. */
const MOST = 200_000; // letters. A full hive with all stickers is about 25 thousand, 100 beequips 30 more, and what you wear 6

/** `seconds` is how long Cloudflare keeps an answer that is the same for everybody. As long as it has that, this code and the
 * databases have nothing to do ("cache" in wrangler.jsonc). */
export const answer = (what, status = 200, seconds = 0) =>
  new Response(typeof what === 'string' ? what : JSON.stringify(what), {
    status,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': seconds ? `public, max-age=${seconds}` : 'no-store', 'X-Content-Type-Options': 'nosniff' },
  });
export const no = (status, error) => answer({ error }, status);

export const isObject = (one) => one !== null && typeof one === 'object' && !Array.isArray(one);

/** What the app sent, or null when that isn't something it would send. */
export async function sent(request) {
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

/** Goes to the switchboard (worker/switchboard.js). There is only one of it, and that has the Market. */
export const switchboard = async (env, path, more) => env.SWITCHBOARD.get(env.SWITCHBOARD.idFromName('everybody')).fetch(new Request(`https://switchboard${path}`, more));

/** Asks the Market something. What it can tell and do is in `TELLS` and `DOES` in worker/switchboard.js. */
export const askMarket = (env, what, letter = {}) => switchboard(env, `/${what}`, { method: 'POST', body: JSON.stringify(letter) });

/** For a list that goes to the database as one value, in JSON. */
export const IN = (value) => `IN (SELECT value FROM json_each(${value}))`;

/** Whether somebody does this too often. When the counting itself has a problem, everything is fine. */
export async function tooOften(limiter, who) {
  try {
    return limiter && who ? !(await limiter.limit({ key: String(who) })).success : false;
  } catch {
    return false;
  }
}
