/* How the app and this part talk to each other: letters and answers in JSON. */
const MOST = 200_000; // letters. A full hive with all stickers is about 25 thousand, and 100 beequips 30 more

/** `seconds` is how long Cloudflare keeps an answer that is the same for everybody. As long as it has that, this code and the
 * databases have nothing to do ("cache" in wrangler.jsonc). */
export const answer = (what, status = 200, seconds = 0) =>
  new Response(typeof what === 'string' ? what : JSON.stringify(what), {
    status,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': seconds ? `public, max-age=${seconds}` : 'no-store', 'X-Content-Type-Options': 'nosniff' },
  });
export const no = (status, error) => answer({ error }, status);

export const isObject = (one) => one !== null && typeof one === 'object' && !Array.isArray(one);

/** After something of your own the app asks with its key, although everybody can ask this. Then it gets a new answer. */
export const lasts = (request, seconds) => (request.headers.has('Authorization') ? 0 : seconds);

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

/** Asks something of the switchboard (worker/switchboard.js). */
export const switchboard = (env, path, more) => env.SWITCHBOARD.get(env.SWITCHBOARD.idFromName('everybody')).fetch(new Request(`https://switchboard${path}`, more));

/** Something changed in the trades of these people. When their apps can't hear that now, they get it with their next line. */
export async function tell(env, people) {
  try {
    await switchboard(env, '/tell', { method: 'POST', body: JSON.stringify(people) });
  } catch (problem) {
    console.error(problem);
  }
}

/** Whether somebody does this too often. When the counting itself has a problem, everything is fine. */
export async function tooOften(limiter, who) {
  try {
    return limiter && who ? !(await limiter.limit({ key: String(who) })).success : false;
  } catch {
    return false;
  }
}
