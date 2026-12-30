/*
 * The Market: what people offer, in the database hivehub-market. You can only offer what you have, going by what Collect data
 * found the last time. What you don't have anymore the next time goes out by itself, and so does everything of somebody who
 * didn't use HiveHub for two weeks.
 *
 * A price is a number of Star Signs and a few items. The names of all items come from the same lists as in the app, and what is
 * on a beequip is written again with the words of those lists. So nobody can put a text of their own in the Market.
 */
import beequips from '../hivehub/beequips.json' with { type: 'json' };
import stickers from '../hivehub/stickers.json' with { type: 'json' };
import { DAY, now } from './logins.js';
import { answer, isObject, no, sent, switchboard, tooOften } from './talk.js';

const MOST = 60; // offers of one person
const ITEMS = 4; // different ones in a price
const SHOWN = 1000; // of all offers, the newest ones
const LASTS = 14 * DAY;
const WAXES = new Set(['Soft Wax', 'Hard Wax', 'Swirled Wax', 'Caustic Wax'].flatMap((wax) => [wax, `${wax}, failed`]));

const AMOUNT = /\d[\d,]*(?:\.\d+)?/;
const STICKERS = new Set(stickers.map((one) => one.name));
/** A bonus without its amount, to compare two of them. The game writes "(28+1)" behind one with wax on it. */
const letters = (text) =>
  text.replace(/\([^a-z]*\)$/, '').replaceAll(/[+-]?\d[\d,]*(?:\.\d+)?/g, '').replaceAll(' ', '').toLowerCase().replace('beeattack', 'attack');
const BONUSES = new Map(
  beequips.map((one) => {
    const texts = one.bonuses.flatMap((bonus) => bonus.one_of?.map((ability) => `+Ability: ${ability}`) ?? [bonus.text]);
    return [one.name, new Map(texts.map((text) => [letters(text.replace('{}', '1')), text]))];
  }),
);
const isItem = (name) => STICKERS.has(name) || BONUSES.has(name);
const isCount = (number, most, least = 1) => Number.isInteger(number) && number >= least && number <= most;

/** How many letters are different, up to 3. */
function apart(one, other) {
  if (Math.abs(one.length - other.length) > 2) return 3;
  let above = Array.from({ length: other.length + 1 }, (_, i) => i);
  for (let i = 1; i <= one.length; i++) {
    const row = [i];
    for (let j = 1; j <= other.length; j++) row.push(Math.min(row[j - 1] + 1, above[j] + 1, above[j - 1] + (one[i - 1] !== other[j - 1])));
    above = row;
  }
  return Math.min(3, above.at(-1));
}

/** The same bonus in the words of the list, or null when this beequip can't have it. The app can misread a letter or two. */
export function bonusOf(beequip, text) {
  const known = BONUSES.get(beequip);
  if (!known || typeof text !== 'string' || text.length > 120) return null;
  const said = letters(text);
  const near = [...known.keys()].map((one) => [apart(one, said), one]).sort((a, b) => a[0] - b[0])[0];
  if (!near || near[0] > 2 || near[0] * 6 > said.length) return null;
  const right = known.get(near[1]);
  if (!right.includes('{}')) return right;
  const amount = AMOUNT.exec(text);
  if (!amount) return null;
  const minus = text[amount.index - 1] === '-';
  const wax = /\((\d[\d,.]*)\+(\d[\d,.]*)\)$/.exec(text);
  return right.replace(/\+?\{\}/, (place) => (minus && place[0] === '+' ? '-' : place.slice(0, -2)) + amount[0]) + (wax ? ` ${wax[0]}` : '');
}

/** What is on the beequip of this bee, or null when that isn't something that can be sold. */
function aboutBeequip(bee) {
  const bonuses = Array.isArray(bee.Modifiers) ? bee.Modifiers.slice(0, 15).map((text) => bonusOf(bee.Beequip, text)) : [null];
  if (bonuses.includes(null)) return null;
  const about = { Potential: /^[0-5]\/5$/.test(bee.Potential) ? bee.Potential : '', Modifiers: bonuses };
  if (isCount(bee.Waxes, 5, 0)) {
    about.Waxes = bee.Waxes;
    about.WaxKinds = Array.isArray(bee.WaxKinds) ? bee.WaxKinds.filter((wax) => WAXES.has(wax)).slice(0, 5) : [];
  }
  return JSON.stringify(about);
}

/** How many of everything there is in what somebody collected, as [name, what is on it] and how many. Without the kinds of
 * things that weren't in there at all, because then nobody knows. */
function having(mine) {
  const has = new Map();
  const count = (key, amount) => has.set(key, (has.get(key) ?? 0) + amount);
  const hive = Array.isArray(mine?.hive) ? mine.hive.filter(isObject) : [];
  for (const [name, amount] of Object.entries(isObject(mine?.book) ? mine.book : {})) {
    if (STICKERS.has(name) && isCount(amount, 1e6)) count(name, amount);
  }
  for (const bee of hive) {
    const about = BONUSES.has(bee.Beequip) ? aboutBeequip(bee) : null;
    if (about) count(`${bee.Beequip} ${about}`, 1);
  }
  return { has, book: isObject(mine?.book), hive: hive.length > 0 };
}
const keyOf = (item, about) => (about ? `${item} ${about}` : item);

function priceIn({ signs, wants }) {
  const right =
    isCount(signs, 9999, 0) &&
    Array.isArray(wants) &&
    wants.length <= ITEMS &&
    wants.every((one) => Array.isArray(one) && one.length === 2 && isItem(one[0]) && isCount(one[1], 99)) &&
    new Set(wants.map(([name]) => name)).size === wants.length;
  return right && (signs || wants.length) ? { signs, wants: JSON.stringify(wants) } : null;
}

export const newVersion = (env) => env.MARKET.prepare('UPDATE changes SET version = version + 1');

/** Which sellers have HiveHub open now. */
async function sellersThere(env) {
  try {
    const there = new Set(await (await switchboard(env, '/there')).json());
    if (!there.size) return [];
    const { results } = await env.MARKET.prepare('SELECT DISTINCT seller FROM offers').all();
    return results.map(({ seller }) => seller).filter((seller) => there.has(seller));
  } catch (problem) {
    console.error(problem);
    return [];
  }
}

/** GET /market?version=12. Everybody can look, also without logging in. */
export async function look(request, env) {
  if (await tooOften(env.MARKET_RATE_LIMIT, request.headers.get('CF-Connecting-IP'))) return no(429, 'too often');
  const online = await sellersThere(env);
  const { version } = await env.MARKET.prepare('SELECT version FROM changes').first();
  if (version === Number(new URL(request.url).searchParams.get('version'))) return answer({ version, online });
  const { results } = await env.MARKET.prepare(
    `SELECT offers.id, item, about, amount, signs, wants, ?1 - since AS age, seller, name, username
       FROM offers JOIN sellers ON sellers.id = seller ORDER BY offers.id DESC LIMIT ?2`,
  )
    .bind(now(), SHOWN)
    .all();
  return answer({ version, online, offers: results.map((one) => ({ ...one, about: JSON.parse(one.about), wants: JSON.parse(one.wants) })) });
}

/** POST /market {item, bee, amount, signs, wants, instead}. `bee` is [column, row] of who wears the beequip, and `instead` the
 * number of the offer that gets this price now. */
export async function offer(request, env, person) {
  const letter = await sent(request);
  const price = letter && priceIn(letter);
  if (!price || !isItem(letter.item) || !isCount(letter.amount, 999)) return no(400, 'this is not an offer');
  const who = await env.USERDATA.prepare('SELECT username, name, mine FROM people WHERE id = ?1').bind(person).first();
  const mine = JSON.parse(who.mine ?? 'null');
  let about = null;
  if (BONUSES.has(letter.item)) {
    const bee = Array.isArray(mine?.hive) && mine.hive.find((one) => one?.Beequip === letter.item && one.Column === letter.bee?.[0] && one.Row === letter.bee?.[1]);
    about = bee ? aboutBeequip(bee) : null;
    if (!about) return no(409, bee ? 'unknown' : 'gone');
  }
  const has = having(mine).has.get(keyOf(letter.item, about)) ?? 0;
  const db = env.MARKET;
  const others = `(SELECT COALESCE(SUM(amount), 0) FROM offers WHERE seller = ?1 AND item = ?2 AND about IS ?3 AND id <> ?4) + ?5 <= ?6`;
  const values = [person, letter.item, about, letter.instead ?? 0, letter.amount, has, price.signs, price.wants];
  if (letter.instead) {
    const [changed] = await db.batch([
      db.prepare(`UPDATE offers SET amount = ?5, signs = ?7, wants = ?8 WHERE id = ?4 AND seller = ?1 AND item = ?2 AND about IS ?3 AND ${others}`).bind(...values),
      newVersion(env),
    ]);
    return changed.meta.changes ? answer({ id: letter.instead }) : no(409, 'gone');
  }
  const [, added] = await db.batch([
    db
      .prepare(
        `INSERT INTO sellers (id, username, name, seen) VALUES (?1, ?2, ?3, ?4)
           ON CONFLICT (id) DO UPDATE SET username = ?2, name = ?3, seen = ?4`,
      )
      .bind(person, who.username, who.name, now()),
    db
      .prepare(
        `INSERT INTO offers (seller, item, about, amount, signs, wants, since)
           SELECT ?1, ?2, ?3, ?5, ?7, ?8, ?9 WHERE ${others} AND (SELECT COUNT(*) FROM offers WHERE seller = ?1) < ?10`,
      )
      .bind(...values, now(), MOST),
    newVersion(env),
  ]);
  if (added.meta.changes) return answer({ id: added.meta.last_row_id });
  const { count } = await db.prepare('SELECT COUNT(*) AS count FROM offers WHERE seller = ?1').bind(person).first();
  return no(409, count < MOST ? 'gone' : 'too many');
}

/** DELETE /market?id=12. Only your own. */
export async function takeOut(request, env, person) {
  const id = Number(new URL(request.url).searchParams.get('id'));
  if (!isCount(id, Number.MAX_SAFE_INTEGER)) return no(400, 'this is not an offer');
  await env.MARKET.batch([env.MARKET.prepare('DELETE FROM offers WHERE id = ?1 AND seller = ?2').bind(id, person), newVersion(env)]);
  return answer({});
}

/** Somebody collected their data again, so what they don't have anymore goes out. The newest offers first. */
export async function onlyWhatIsThere(env, person, mine) {
  const db = env.MARKET;
  const { results } = await db.prepare('SELECT id, item, about, amount FROM offers WHERE seller = ?1 ORDER BY id').bind(person).all();
  if (!results.length) return;
  const { has, book, hive } = having(mine);
  const gone = results.filter(({ item, about, amount }) => {
    if (about ? !hive : !book) return false;
    const left = (has.get(keyOf(item, about)) ?? 0) - amount;
    if (left >= 0) has.set(keyOf(item, about), left);
    return left < 0;
  });
  if (!gone.length) return;
  await db.batch([...gone.map(({ id }) => db.prepare('DELETE FROM offers WHERE id = ?1').bind(id)), newVersion(env)]);
}

/** Somebody uses HiveHub today, and can have another name now. */
export async function stillHere(env, person, names) {
  const db = env.MARKET;
  await db.prepare('UPDATE sellers SET seen = ?2 WHERE id = ?1').bind(person, now()).run();
  if (!names) return;
  const other = await db
    .prepare('UPDATE sellers SET username = ?2, name = ?3 WHERE id = ?1 AND (username <> ?2 OR name <> ?3)')
    .bind(person, names.username, names.name)
    .run();
  if (other.meta.changes) await newVersion(env).run();
}

/** Everybody who is gone, together with what they offer. */
export async function forgetOldSellers(env) {
  const old = await env.MARKET.prepare('DELETE FROM sellers WHERE seen < ?1').bind(now() - LASTS).run();
  if (old.meta.changes) await newVersion(env).run();
}
