/*
 * The part of HiveHub that runs on Cloudflare. hivehub/cloud.py in the app asks it these things:
 *
 *   POST   /login    {token}                    What Roblox says about you (worker/roblox.js). Gives {key}
 *   POST   /logout                              The key doesn't work anymore
 *   GET    /mine?after=1798570000               What you collected the last time
 *   PUT    /mine     {age, hive, book ...}      What you collected just now, or `age` seconds ago
 *   GET    /market?after=1012                   What everybody sells and wants, as far as that is different since version 1012
 *   POST   /market   {item, amount, signs ...}  Sell or want something, or change that (worker/market.js). Gives {id, left}
 *   POST   /market   {again}                    Something of yours that is out comes back in the Market
 *   DELETE /market?id=12                        Unlist it
 *   GET    /prices?item=Moai                    What people really paid for something (worker/prices.js)
 *   POST   /trades   {offer, signs, wants ...}  You buy or sell that, for this price (worker/trades.js). Gives {id}
 *   POST   /trades   {trade, say, server}       Say yes, no, join, again, meet, here, done, not done, stop or seen. Gives {server}
 *   POST   /trades   {say}                      Say that you're away or back
 *   GET    /account?after=1798570000            Since when you are here, and what you sold and bought after that moment
 *   GET    /line?version=0.39                   A line over which the app hears everything that is new (worker/switchboard.js)
 *   POST   /newest   {version}                  GitHub published this version of the app (worker/updates.js)
 *
 * Everybody can log in and look at the Market. The rest needs that key: "Authorization: Bearer <key>". The answer to both ways
 * of /mine is {collected, mine}: when the newest of what you collected is from, and that itself when the app doesn't have it yet.
 * That is {hive, book, stack, case, storage, buffs, items, vouchers, badges, stats}: your bees, your Sticker Book and Sticker Stack, the
 * beequips that no bee wears, and what is in the tab Equipment.
 *
 * People can have an older app for a while. So this always has to work with those too.
 */
import { forgetOldLogins, logIn, logOut, now, personOf } from './logins.js';
import { forgetOldChanges, forgetOldSellers, look, offer, onlyWhatIsThere, stillHere, takeOut, unlistOld } from './market.js';
import { prices } from './prices.js';
import { whoIs } from './roblox.js';
import { forgetOldFaults } from './rules.js';
import { answer, isObject, no, sent, switchboard, tell, tooOften } from './talk.js';
import { forgetOldTrades, history, offersGone, trade } from './trades.js';
import { published } from './updates.js';

export { Switchboard } from './switchboard.js';

const LONG_AGO = 10 * 365 * 24 * 3600;
const PLACES = ['case', 'storage']; // where the beequips are that no bee wears. Apps before 0.28 don't know those
const ABOUT_YOU = ['items', 'vouchers', 'badges', 'stats']; // what you wear and so on, as lists of texts and numbers. Apps before 0.41 don't know those
/** Something extra for the Market. When that has a problem, the rest goes on. */
const extra = (what) => what.catch((problem) => console.error(problem));

async function login(request, env) {
  const person = await whoIs((await sent(request))?.token, env);
  if (person.wrong) {
    console.warn(`Somebody couldn't log in: ${person.wrong}`);
    return no(403, person.wrong);
  }
  const key = await logIn(env, person);
  await extra(stillHere(env, person.id, person));
  return answer({ key });
}

/** The newest that this person has, when the app has something older. `has` is what the app has, when that is known. */
async function newest(env, person, after, has = null) {
  const found = await env.USERDATA.prepare('SELECT collected, CASE WHEN collected > ?2 AND mine IS NOT ?3 THEN mine END AS mine FROM people WHERE id = ?1')
    .bind(person, after, has)
    .first();
  // mine is already JSON
  return answer(`{"collected":${found.collected ?? 0}${found.mine ? `,"mine":${found.mine}` : ''}}`);
}

async function give(request, env, person, { collected }) {
  const after = Number(new URL(request.url).searchParams.get('after')) || 0;
  return collected > after ? newest(env, person, after) : answer({ collected: collected ?? 0 });
}

/** The same things always become the same text, in whatever order they were read. */
const inOrder = (one) => {
  if (Array.isArray(one)) return one.map(inOrder);
  return isObject(one) ? Object.fromEntries(Object.keys(one).sort().map((name) => [name, inOrder(one[name])])) : one;
};

const isRow = (one) => Array.isArray(one) && one.length <= 40 && one.every((part) => ['string', 'number'].includes(typeof part));

/** Writing costs a thousand times as much as reading. So when it's the same as what is there already, nothing is written. */
async function take(request, env, person) {
  const letter = await sent(request);
  const right =
    letter &&
    Number.isFinite(letter.age) &&
    Array.isArray(letter.hive) &&
    letter.hive.length <= 50 &&
    letter.hive.every(isObject) &&
    [letter.book, letter.stack].every((one) => one === null || isObject(one)) &&
    PLACES.every((name) => letter[name] == null || (Array.isArray(letter[name]) && letter[name].length <= 250 && letter[name].every(isObject))) &&
    ABOUT_YOU.every((name) => letter[name] == null || (Array.isArray(letter[name]) && letter[name].length <= 250 && letter[name].every(isRow))) &&
    (letter.buffs == null || (isObject(letter.buffs) && isRow(Object.values(letter.buffs))));
  if (!right) return no(400, 'this is not a hive');
  // The clock of a computer can be wrong, so the app says how long ago it was.
  const collected = now() - Math.round(Math.min(Math.max(letter.age, 0), LONG_AGO));
  const hive = letter.hive.toSorted((one, other) => one.Column - other.Column || one.Row - other.Row);
  const kept = Object.fromEntries([...PLACES, 'buffs', ...ABOUT_YOU].filter((name) => letter[name]).map((name) => [name, letter[name]]));
  const mine = JSON.stringify(inOrder({ hive, book: letter.book, stack: letter.stack, ...kept }));
  const saved = await env.USERDATA.prepare(
    'UPDATE people SET collected = ?2, mine = ?3 WHERE id = ?1 AND (collected IS NULL OR collected <= ?2) AND mine IS NOT ?3',
  )
    .bind(person, collected, mine)
    .run();
  if (!saved.meta.changes) return newest(env, person, 0, mine); // it's the same, or another computer has something newer
  await extra(onlyWhatIsThere(env, person, letter).then((gone) => tellGone(env, person, gone)));
  return answer({ collected });
}

/** These listings of this person are gone. */
const tellGone = async (env, person, gone) => gone.length && tell(env, [person, ...(await offersGone(env, gone))]);

async function without(request, env, person) {
  const gone = await takeOut(request, env, person);
  if (!gone) return no(400, 'this is not an offer');
  await extra(tellGone(env, person, gone));
  return answer({});
}

/** What is in the tab Account: {since, trades, done}. Who has most of it already says `after`, and then it's only what is new. */
async function account(request, env, person, { since }) {
  const after = Number(new URL(request.url).searchParams.get('after')) || 0;
  return answer({ since, ...(await history(env, person, after)) });
}

async function line(request, env, person, { collected }) {
  if (request.headers.get('Upgrade') !== 'websocket') return no(426, 'this is only for a line');
  const said = new URL(request.url).searchParams;
  const about = new URLSearchParams({ person, collected: collected ?? 0, version: said.get('version') ?? '', market: said.get('market') ?? '' });
  return switchboard(env, `/line?${about}`, request);
}

async function logout(request, env) {
  await logOut(request, env);
  return answer({});
}

/** Also for who has no key, so this counts by where they are on the internet. */
const forEverybody = (limit, what) => async (request, env) => {
  if (await tooOften(env[limit], request.headers.get('CF-Connecting-IP'))) return no(429, 'too often');
  return what(request, env);
};

/** Only for who shows a key that works. */
const withKey = (what) => async (request, env) => {
  const me = await personOf(request, env, (somebody) => extra(stillHere(env, somebody)));
  if (me === null) return no(401, 'log in again');
  if (await tooOften(env.MINE_RATE_LIMIT, me.id)) return no(429, 'too often');
  return what(request, env, me.id, me);
};

const WAYS = {
  'GET /': async () => answer({ hello: 'This is HiveHub.' }),
  'POST /login': forEverybody('LOGIN_RATE_LIMIT', login),
  'POST /logout': logout,
  'GET /mine': withKey(give),
  'PUT /mine': withKey(take),
  'GET /market': forEverybody('MARKET_RATE_LIMIT', look),
  'POST /market': withKey(offer),
  'DELETE /market': withKey(without),
  'GET /prices': forEverybody('MARKET_RATE_LIMIT', prices),
  'POST /trades': withKey(trade),
  'GET /account': withKey(account),
  'GET /line': withKey(line),
  'POST /newest': forEverybody('LOGIN_RATE_LIMIT', published),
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
    await forgetOldSellers(env);
    const heard = [...(await offersGone(env, null, false)), ...(await forgetOldTrades(env))];
    await forgetOldFaults(env);
    heard.push(...(await unlistOld(env)));
    await forgetOldChanges(env);
    await tell(env, heard);
  },
};
