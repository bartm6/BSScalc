/*
 * The Market: what people want to sell and what they want to buy, in the database hivehub-market. You can only sell what you
 * have, and only give what you have, going by what Inspect hive found the last time. What you don't have anymore the next time
 * goes away by itself, and so does everything of somebody who didn't use HiveHub for two weeks. What nobody wanted for a month is
 * out until you list it again, and so is something that you don't want to trade for your own price (worker/rules.js).
 *
 * A price is a number of Star Signs and a few items, such as [["Moai", 2], ["Kazoo", 1, {Potential, Modifiers}]]. What it says
 * about a beequip is what is on it. Or what it needs to have at least, when it's one that somebody wants.
 *
 * The names of all items come from the same lists as in the app, and a bonus is written again with the words of those lists. So
 * nobody can put a text of their own in the Market.
 */
import beequips from '../hivehub/beequips.json' with { type: 'json' };
import stickers from '../hivehub/stickers.json' with { type: 'json' };
import { DAY, now } from './logins.js';
import { answer, isObject, lasts, no, sent, switchboard, tell } from './talk.js';

const MOST = 60; // listings of one person
const ITEMS = 4; // different ones in a price
const SHOWN = 1000; // of all listings, the newest ones
const SAME = 10; // so many seconds everybody gets the same answer
const LASTS = 14 * DAY;
export const MONTH = 30 * DAY;
export const OUT = 15 * 60; // so many seconds something is out when a trade of it went wrong
const WAXES = new Set(['Soft Wax', 'Hard Wax', 'Swirled Wax', 'Caustic Wax'].flatMap((wax) => [wax, `${wax}, failed`]));

const AMOUNT = /\d[\d,]*(?:\.\d+)?/;
const STICKERS = new Set(stickers.map((one) => one.name));
export const isSign = (name) => name.endsWith(' Star Sign');
/** A bonus without its amount, to compare two of them. The game writes "(28+1)" behind one with wax on it, and for one bee it
 * writes "Attack" and "Convert At Hive". The app does the same: without_amount() in facts.py. */
const letters = (text) => {
  const all = text.replace(/\([^a-z]*\)$/, '').replaceAll(/[+-]?\d[\d,]*(?:\.\d+)?/g, '').replaceAll(' ', '').toLowerCase();
  return all.replace('beeattack', 'attack').replace('convertathive', 'convertrateathive');
};
const BONUSES = new Map(
  beequips.map((one) => {
    const texts = one.bonuses.flatMap((bonus) => bonus.one_of?.map((ability) => `+Ability: ${ability}`) ?? [bonus.text]);
    return [one.name, new Map(texts.map((text) => [letters(text.replace('{}', '1')), text]))];
  }),
);
/** The bonuses that are better when they are lower. Wax never makes something worse. */
const LOWER = new Set(beequips.flatMap((one) => one.bonuses.filter(({ wax }) => wax?.[0] < 0).map(({ text }) => letters(text.replace('{}', '1')))));
export const isItem = (name) => STICKERS.has(name) || BONUSES.has(name);
const isCount = (number, most, least = 1) => Number.isInteger(number) && number >= least && number <= most;
/** Where a beequip is: the [column, row] of who wears it, or [0, number] when no bee does. */
export const isPlace = (one) => Array.isArray(one) && one.length === 2 && isCount(one[0], 50, 0) && isCount(one[1], 500);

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
  if (!amount || amount[0].length > 9) return null;
  const sign = text[amount.index - 1];
  const wax = /\((\d[\d,.]{0,8})\+(\d[\d,.]{0,8})\)$/.exec(text);
  return right.replace(/([+-]?)\{\}/, (_, usual) => (usual && '+-'.includes(sign) ? sign : usual) + amount[0]) + (wax ? ` ${wax[0]}` : '');
}

/** What a beequip needs to have, in the words of the lists: {Potential, Modifiers}, or null when any one is fine. Gives undefined
 * when that isn't something that it can have. */
function wishOf(beequip, about) {
  if (about === null) return null;
  const { Potential = '0/5', Modifiers = [] } = isObject(about) ? about : { Potential: 'wrong' };
  if (!/^[0-5]\/5$/.test(Potential) || !Array.isArray(Modifiers) || Modifiers.length > 20) return undefined;
  const bonuses = Modifiers.map((text) => bonusOf(beequip, text));
  if (bonuses.includes(null) || new Set(bonuses.map(letters)).size < bonuses.length) return undefined;
  if (Potential === '0/5' && !bonuses.length) return null;
  return { ...(Potential !== '0/5' && { Potential }), ...(bonuses.length && { Modifiers: bonuses }) };
}

export const starsIn = (about) => Number(about?.Potential?.[0] ?? 0);
/** The amount of a bonus, below 0 with a minus. An ability has none. */
function amountIn(text) {
  const amount = AMOUNT.exec(text);
  return amount && Number(amount[0].replaceAll(',', '')) * (text[amount.index - 1] === '-' ? -1 : 1);
}
/** Whether a beequip with this on it is what somebody wants. The app looks at that in the same way: Beequip.meets() in facts.py. */
function meets(wish, about) {
  const has = new Map(about.Modifiers.map((text) => [letters(text), amountIn(text)]));
  return (
    starsIn(about) >= starsIn(wish) &&
    (wish?.Modifiers ?? []).every((text) => {
      const [kind, least] = [letters(text), amountIn(text)];
      if (least === null) return has.has(kind);
      const [own, better] = [has.get(kind) ?? (/x\d/.test(text) ? 1 : 0), LOWER.has(kind) ? -1 : 1];
      return own * better >= least * better;
    })
  );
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

/** What somebody collected: how many they have of every sticker, and their bees. The beequips that no bee wears come after those, in
 * the same order as in the app: beequips_of() in mine.py. */
const bookOf = (mine) => new Map(Object.entries(isObject(mine?.book) ? mine.book : {}).filter(([name, amount]) => STICKERS.has(name) && isCount(amount, 1e6)));
const hiveOf = (mine) => {
  const all = (name) => (Array.isArray(mine?.[name]) ? mine[name].filter(isObject) : []);
  return [...all('hive'), ...[...all('case'), ...all('storage')].map((one, i) => ({ ...one, Column: 0, Row: i + 1 }))];
};

/** How many of everything there is in that, by keyOf(). Without the kinds of things that weren't in there at all, because then
 * nobody knows. */
function having(mine) {
  const [has, hive] = [bookOf(mine), hiveOf(mine)];
  for (const bee of hive) {
    const about = BONUSES.has(bee.Beequip) ? aboutBeequip(bee) : null;
    if (about) has.set(keyOf(bee.Beequip, about), (has.get(keyOf(bee.Beequip, about)) ?? 0) + 1);
  }
  return { has, book: isObject(mine?.book), hive: hive.some(({ Column }) => Column) };
}
const keyOf = (item, about) => (about ? `${item} ${about}` : item);

/** What is the same thing of somebody: every sticker of a kind, exactly that beequip, or everything of a kind that they want to
 * have. The first one is for in the database, where `buying` is the column that says that they want it. */
export const THING = (buying) => `CASE ${buying} WHEN 1 THEN 'wanted ' || item ELSE item || COALESCE(' ' || about, '') END`;
export const thingOf = (buying, item, about) => (buying ? `wanted ${item}` : keyOf(item, about));

const isThere = (bee, place) => bee.Column === place[0] && bee.Row === place[1];

/** The beequip in this place: what is on it, or why it can't be sold. */
function beequipOf(mine, item, place) {
  const bee = isPlace(place) && hiveOf(mine).find((one) => one.Beequip === item && isThere(one, place));
  const about = bee ? aboutBeequip(bee) : null;
  return about ? { about } : { why: bee ? 'unknown' : 'gone' };
}

/** Somebody answers a listing of something that is wanted, with what they have. Gives what is on that, or why it can't be. */
export function answerWith(mine, { item, amount, about }, place) {
  if (!BONUSES.has(item)) return (having(mine).has.get(item) ?? 0) >= amount ? { about: null } : { why: 'gone' };
  const found = beequipOf(mine, item, place);
  return found.about && !meets(JSON.parse(about ?? 'null'), JSON.parse(found.about)) ? { why: 'too few stars' } : found;
}

/** The price in a letter, or null when it isn't right. `about` reads what it says about a beequip. */
function priceIn(letter, about) {
  const { signs, wants } = isObject(letter) ? letter : {};
  if (!isCount(signs, 9999, 0) || !Array.isArray(wants) || wants.length > ITEMS || !(signs || wants.length)) return null;
  const items = [];
  for (const one of wants) {
    const [name, amount, more] = Array.isArray(one) ? one : [];
    if (!isItem(name) || !isCount(amount, 99)) return null;
    const read = more === undefined ? null : BONUSES.has(name) && amount === 1 ? about(name, more) : undefined;
    if (read === undefined) return null;
    items.push(read ? [name, 1, read] : [name, amount]);
  }
  const named = items.map(([name]) => name).filter((name) => STICKERS.has(name)); // no two beequips are the same, but these are
  return new Set(named).size === named.length ? { signs, wants: items } : null;
}
/** Of what somebody asks for, it says what a beequip needs to have. And of what they give, it says the place of a beequip. */
export const askedIn = (letter) => priceIn(letter, wishOf);
export const givenIn = (letter) => priceIn(letter, (_, place) => (isPlace(place) ? place : undefined));

/** Takes this out of what somebody has, and gives the price with what is on their beequips. Or `why` they can't give it. Every item
 * is [name, how many, which ones]. That last one says of a beequip whether it can be this one, by its place and what is on it. */
function taken(mine, signs, items) {
  const [book, names, wants] = [bookOf(mine), new Set(items.map(([name]) => name)), []];
  const worn = hiveOf(mine)
    .filter((bee) => names.has(bee.Beequip))
    .map((bee) => ({ bee, about: JSON.parse(aboutBeequip(bee)) }));
  for (const [name, amount, fits] of items) {
    if (STICKERS.has(name)) {
      if (!(book.get(name) >= amount)) return { why: 'gone' };
      book.set(name, book.get(name) - amount);
      wants.push([name, amount]);
      continue;
    }
    for (let i = 0; i < amount; i++) {
      const at = worn.findIndex(({ bee, about }) => bee.Beequip === name && fits(bee, about));
      if (at < 0) return { why: 'gone' };
      const [{ about }] = worn.splice(at, 1);
      if (!about) return { why: 'unknown' };
      wants.push([name, 1, about]);
    }
  }
  const left = [...book].reduce((sum, [name, amount]) => sum + (isSign(name) ? amount : 0), 0);
  return left >= signs ? { signs, wants } : { why: 'gone' };
}

/** What somebody gives, with the beequips that they chose for that. */
export function given(mine, { signs, wants }) {
  const which = (place) => (bee, about) => (place ? isThere(bee, place) : about);
  return taken(mine, signs, wants.map(([name, amount, place]) => [name, amount, which(place)]));
}

/** What somebody gives who pays what is asked. `places` are of the beequips that they chose, and without those it's the first one
 * that is good enough. */
export function paid(mine, { signs, wants }, places = []) {
  const all = wants.flatMap(([name, amount, wish]) => (BONUSES.has(name) ? Array(amount).fill([name, 1, wish ?? null]) : [[name, amount]]));
  let next = 0;
  const which = (wish, place) => (bee, about) => about && (!place || isThere(bee, place)) && meets(wish, about);
  return taken(mine, signs, all.map(([name, amount, wish]) => (BONUSES.has(name) ? [name, 1, which(wish, places[next++])] : [name, amount])));
}

export const newVersion = (env) => env.MARKET.prepare('UPDATE changes SET version = version + 1');
/** To how many different people ?1 sold something. */
const REP = `(SELECT COUNT(DISTINCT buyer) FROM trades WHERE seller = ?1 AND buyer <> ?1 AND state = 'done')`;
export const newRep = (env, person) => env.MARKET.prepare(`UPDATE sellers SET rep = ${REP} WHERE id = ?1`).bind(person);

/** Somebody sells something or answers a listing, so from now on they're in the table sellers. */
export const isHere = (env, { id, username, name }) =>
  env.MARKET.prepare(
    `INSERT INTO sellers (id, username, name, seen, rep) VALUES (?1, ?2, ?3, ?4, ${REP})
       ON CONFLICT (id) DO UPDATE SET username = ?2, name = ?3, seen = ?4`,
  ).bind(id, username, name, now());

const isLocked = async (env, person) => (await env.MARKET.prepare('SELECT locked FROM sellers WHERE id = ?1').bind(person).first())?.locked > now();

/** When a trade of this thing just went wrong, a new listing of it isn't in the Market right away either. Gives from when it is, and
 * why. */
async function waits(env, person, thing) {
  const found = await env.MARKET.prepare(`SELECT at + ${OUT} AS shows, why FROM faults WHERE person = ?1 AND thing = ?2 AND at > ?3 ORDER BY id DESC LIMIT 1`)
    .bind(person, thing, now() - OUT)
    .first();
  return found ?? { shows: 0, why: null };
}

/** Who of these people has HiveHub open now. */
async function whoIsThere(env, people) {
  try {
    const there = new Set(await (await switchboard(env, '/there')).json());
    return [...new Set(people)].filter((person) => there.has(person));
  } catch (problem) {
    console.error(problem);
    return [];
  }
}

/** GET /market?version=12. Everybody can look, also without logging in. What people want to buy is apart from the rest, because
 * apps before 0.19 don't know that. */
export async function look(request, env) {
  const db = env.MARKET;
  const { version } = await db.prepare('SELECT version FROM changes').first();
  const known = version === Number(new URL(request.url).searchParams.get('version'));
  const { results } = await db
    .prepare(
      `SELECT seller, away${known ? '' : ', offers.id, item, about, amount, signs, wants, buying, ?2 - since AS age, name, username, rep'}
         FROM offers JOIN sellers ON sellers.id = seller WHERE shows <= ?2 ORDER BY offers.id DESC LIMIT ?1`,
    )
    .bind(SHOWN, now())
    .all();
  const online = await whoIsThere(env, results.filter(({ away }) => !away).map(({ seller }) => seller));
  const listed = (kind) =>
    results.filter((one) => one.buying === kind).map(({ buying, away, ...one }) => ({ ...one, about: JSON.parse(one.about), wants: JSON.parse(one.wants) }));
  return answer(known ? { version, online } : { version, online, offers: listed(0), wanted: listed(1) }, 200, lasts(request, SAME));
}

/** POST /market {item, bee, amount, signs, wants, instead}. `bee` is the place of the beequip, and `instead` the number of the
 * listing that you change. For something that you want to buy it's {item, buying, about, amount, ...}, and then the price is what
 * you give. (Until version 0.19 it says `stars` in place of `about`.) With only {again: 12} something of yours that is out comes
 * back. Gives {id, left}, and `left` is how many seconds that still takes, see waits(). */
export async function offer(request, env, person) {
  const letter = (await sent(request)) ?? {};
  if (letter.again !== undefined && !isCount(letter.again, Number.MAX_SAFE_INTEGER)) return no(400, 'this is not an offer');
  if (await isLocked(env, person)) return no(409, 'locked');
  if (letter.again) return listAgain(env, person, letter.again);
  const [buying, beequip] = [letter.buying ? 1 : 0, BONUSES.has(letter.item)];
  const wish = buying && beequip ? wishOf(letter.item, letter.about ?? { Potential: `${letter.stars ?? 0}/5` }) : null;
  let price = buying ? givenIn(letter) : askedIn(letter);
  if (!price || wish === undefined || !isItem(letter.item) || !isCount(letter.amount, buying && beequip ? 1 : 999)) return no(400, 'this is not an offer');
  const who = await env.USERDATA.prepare('SELECT username, name, mine FROM people WHERE id = ?1').bind(person).first();
  const mine = JSON.parse(who.mine ?? 'null');
  let about = wish && JSON.stringify(wish);
  if (buying) {
    price = given(mine, price);
    if (price.why) return no(409, price.why);
  } else if (beequip) {
    const found = beequipOf(mine, letter.item, letter.bee);
    if (found.why) return no(409, found.why);
    about = found.about;
  }
  const has = having(mine).has.get(keyOf(letter.item, about)) ?? 0;
  const values = [person, letter.item, about, letter.instead ?? 0, letter.amount, has, price.signs, JSON.stringify(price.wants), buying];
  // You can't sell more than you have, and you can want exactly the same only once.
  const others = `FROM offers WHERE seller = ?1 AND item = ?2 AND about IS ?3 AND buying = ?9 AND id <> ?4`;
  const room = buying ? `NOT EXISTS (SELECT 1 ${others})` : `(SELECT COALESCE(SUM(amount), 0) ${others}) + ?5 <= ?6`;
  const db = env.MARKET;
  if (letter.instead) {
    const same = `id = ?4 AND seller = ?1 AND item = ?2 AND buying = ?9 ${buying ? '' : 'AND about IS ?3'}`;
    const [changed] = await db.batch([
      db.prepare(`UPDATE offers SET about = ?3, amount = ?5, signs = ?7, wants = ?8 WHERE ${same} AND ${room}`).bind(...values),
      newVersion(env),
    ]);
    if (changed.meta.changes) return answer({ id: letter.instead });
    const there = await db.prepare('SELECT id FROM offers WHERE id = ?1 AND seller = ?2 AND item = ?3 AND buying').bind(letter.instead, person, letter.item).first();
    return no(409, buying && there ? 'already' : 'gone');
  }
  const { shows, why } = await waits(env, person, thingOf(buying, letter.item, about));
  const [, added] = await db.batch([
    isHere(env, { ...who, id: person }),
    db
      .prepare(
        `INSERT INTO offers (seller, item, about, amount, signs, wants, buying, since, shows, why)
           SELECT ?1, ?2, ?3, ?5, ?7, ?8, ?9, ?10, ?11, ?12 WHERE ${room} AND (SELECT COUNT(*) FROM offers WHERE seller = ?1) < ${MOST}`,
      )
      .bind(...values, now(), shows, why),
    newVersion(env),
  ]);
  if (added.meta.changes) return isListed(env, person, added.meta.last_row_id, shows);
  const { count } = await db.prepare('SELECT COUNT(*) AS count FROM offers WHERE seller = ?1').bind(person).first();
  return no(409, count >= MOST ? 'too many' : buying ? 'already' : 'gone');
}

async function listAgain(env, person, id) {
  const db = env.MARKET;
  const one = await db.prepare('SELECT item, about, buying FROM offers WHERE id = ?1 AND seller = ?2 AND shows IS NULL').bind(id, person).first();
  if (!one) return no(409, 'gone');
  const { shows, why } = await waits(env, person, thingOf(one.buying, one.item, one.about));
  await db.batch([db.prepare('UPDATE offers SET shows = ?2, why = ?3, since = ?4 WHERE id = ?1').bind(id, shows, why, now()), newVersion(env)]);
  return isListed(env, person, id, shows);
}

/** What is out isn't in what everybody sees, so that comes over your own line. */
async function isListed(env, person, id, shows) {
  if (shows) await tell(env, [person]);
  return answer({ id, left: Math.max(0, shows - now()) });
}

/** What nobody wanted for a month. */
export async function unlistOld(env) {
  const { results } = await env.MARKET.prepare(`UPDATE offers SET shows = NULL, why = 'month' WHERE shows IS NOT NULL AND since < ?1 RETURNING seller`)
    .bind(now() - MONTH)
    .all();
  if (!results.length) return;
  await newVersion(env).run();
  await tell(env, results.map(({ seller }) => seller));
}

/** DELETE /market?id=12. Only your own. */
export async function takeOut(request, env, person) {
  const id = Number(new URL(request.url).searchParams.get('id'));
  if (!isCount(id, Number.MAX_SAFE_INTEGER)) return no(400, 'this is not an offer');
  await env.MARKET.batch([env.MARKET.prepare('DELETE FROM offers WHERE id = ?1 AND seller = ?2').bind(id, person), newVersion(env)]);
  return answer({});
}

/** Whether somebody still has what they give for something. When it isn't known, they do. */
function stillGives(mine, signs, wants, book, hive) {
  const [beequips, others] = [wants.some(([name]) => BONUSES.has(name)), signs || wants.some(([name]) => STICKERS.has(name))];
  if ((beequips && !hive) || (others && !book)) return true;
  const same = (about) => (_, other) => other && (!about || JSON.stringify(about) === JSON.stringify(other));
  return !taken(mine, signs, wants.map(([name, amount, about]) => [name, amount, same(about)])).why;
}

/** Somebody collected their data again, so what they don't have anymore goes out. The newest offers first. */
export async function onlyWhatIsThere(env, person, mine) {
  const db = env.MARKET;
  const { results } = await db.prepare('SELECT id, item, about, amount, signs, wants, buying FROM offers WHERE seller = ?1 ORDER BY id').bind(person).all();
  if (!results.length) return;
  const { has, book, hive } = having(mine);
  const gone = results.filter(({ item, about, amount, signs, wants, buying }) => {
    if (buying) return !stillGives(mine, signs, JSON.parse(wants), book, hive);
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

/** Everybody who is gone, together with what they offer. But not who can't use the Market now, because then they could again. */
export async function forgetOldSellers(env) {
  const old = await env.MARKET.prepare('DELETE FROM sellers WHERE seen < ?1 AND locked < ?2').bind(now() - LASTS, now()).run();
  if (old.meta.changes) await newVersion(env).run();
}
