/*
 * Trades: somebody answers a listing in the Market. That is the buyer when it's for sale, and the seller when somebody wants to
 * have it. They are in the table trades of hivehub-market, and what the states mean is in migrations/market/ (0002 and 0006):
 *
 *   asked -> yes -> meeting -> done        or it ends with no, late, stopped, gone, missed or failed
 *
 * After the yes both have to click Join, within two minutes from when they are both there. Then it's a meeting: the buyer goes to
 * the seller, or the other way around, or both go to a server that is almost empty. When they don't both click it in time, the
 * trade is on hold. That isn't a state of its own: it's a yes where that time is over. One of them can click it again then. And from
 * a meeting they can go back to that yes, to try it in another server.
 *
 * What happens when somebody says no to their own price, or doesn't come, is in rules.js. The switchboard sleeps until the next
 * time is over, and then it calls settle(). So nobody has to have HiveHub open for that.
 *
 * After every change the apps of both people get all of their open ones, over their line (worker/switchboard.js). What the functions
 * here give is who has to hear something because of that.
 */
import { DAY, now } from './logins.js';
import { THING, answerWith, different, given, givenIn, isHere, isPlace, newRep, paid, thingOf, unlist } from './market.js';
import { counted } from './prices.js';
import { ANSWER, BOTH, NOBODY_KNOWS, TOGETHER, TRADE, blame, wentWell, whyNot } from './rules.js';
import { IN, answer, atOnce, no, sent, tell } from './talk.js';

const MOST = 10; // listings that one person answers at the same time
const NOS = 3; // so often somebody can say no to what you offer for the same thing, and then you have to wait for a day
const [STOPS, SOON] = [3, 15 * 60]; // so often you can ask the same thing and take that back, in so many seconds
const LASTS = 3 * DAY; // without an answer
const PAST = 200; // so many trades that are done somebody can see, the newest ones
const SERVER = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const GOES_ON = ['asked', 'yes', 'meeting'];
// These are written like in the indexes, so that those are used
const OPEN = `state IN ('${GOES_ON.join(`', '`)}')`;
const NOW = `(state <> 'done' OR tell IS NOT NULL)`; // the open ones, and what just ended
const IN_TIME = '(until IS NOT NULL OR ends IS NOT NULL)'; // the ones with a clock that runs
/** The trades of somebody, out of these. To use an index, all of that has to be said for both of the sides. */
const withThem = (who, which) => `((${which} AND seller ${who}) OR (${which} AND buyer ${who}))`;
/** Who answered the listing, and who put it there. That one says yes or no. */
const [ASKER, ASKED] = [`CASE by_seller WHEN 1 THEN seller ELSE buyer END`, `CASE by_seller WHEN 1 THEN buyer ELSE seller END`];
/** For when it's over. Where they were is nobody's business anymore. */
const WIPED = 'server = NULL, stuck = NULL, until = NULL, ends = NULL, said = NULL, seller_at = NULL, buyer_at = NULL';
/** By who it is that they didn't both click Join in time. */
const NOT_READY = `CASE WHEN seller_at IS NULL AND buyer_at IS NULL THEN ${BOTH} WHEN seller_at IS NULL THEN seller ELSE buyer END`;
const both = (trades) => trades.flatMap(({ seller, buyer }) => [seller, buyer]);

/** The open trades of these people, and the ones that they still have to hear about. It's a question for atOnce(), and the answer is a Map
 * by their numbers. What it says about each trade:
 *
 *   left, ends           how many seconds there are for what has to be done now, and for the whole trade
 *   joined, ready, here  whether this one clicked Join, whether the other one did, and whether that one is in the server where they meet
 *   again                whether they try it in another server
 *   said                 who said that it's done: me or other
 *   fault                by who it went wrong: me, other, both or nobody
 *   times                so many times in a row it went wrong with this thing of yours
 */
export function tradesOf(env, people) {
  const time = now();
  const about = (who) => ['rep', 'away'].map((what) => `(SELECT ${what} FROM sellers WHERE id = ${who}) AS ${who}_${what}`).join(', ');
  const ask = env.MARKET.prepare(
    `SELECT *, ?2 - changed AS age, ${about('seller')}, ${about('buyer')},
            (SELECT COUNT(*) FROM faults WHERE person = ${ASKED} AND thing = ${THING('by_seller')} AND warning IS NULL) AS times,
            CASE offered WHEN 1 THEN (SELECT json_object('signs', offers.signs, 'wants', json(offers.wants)) FROM offers WHERE offers.id = trades.offer) END AS asks
       FROM trades WHERE ${withThem(IN('?1'), NOW)} ORDER BY id`,
  ).bind(JSON.stringify(people), time);
  const seenBy = (one, me, other) => {
    const { id, offer, item, amount, signs, state, server, age, [`${me}_at`]: mine, [`${other}_at`]: theirs } = one;
    const [name, username, rep, away] = ['name', 'username', 'rep', 'away'].map((what) => one[`${other}_${what}`]);
    const asked = me === (one.by_seller ? 'seller' : 'buyer'); // whether it's me who answered the listing
    const goods = { offer, item, about: JSON.parse(one.about), amount, signs, wants: JSON.parse(one.wants), offered: Boolean(one.offered) };
    const asks = JSON.parse(one.asks ?? 'null'); // the price in the Market, when they offer something else
    const [left, ends] = [one.until, one.ends].map((at) => (at === null ? null : at - time));
    const together = { left, ends, joined: mine !== null, ready: theirs !== null, here: Boolean(server) && theirs === server, again: one.stuck !== null };
    const names = { [NOBODY_KNOWS]: 'nobody', [BOTH]: 'both', [one[other]]: 'other', [one[me]]: 'me' };
    const how = { said: names[one.said] ?? null, fault: names[one.fault] ?? null, times: asked ? 0 : one.times };
    return { id, me, asked, state, server, age, ...together, ...how, other: one[other], name, username, rep: rep ?? 0, away: Boolean(away), asks, ...goods };
  };
  const of = (rows, person) =>
    rows
      .filter(({ state, tell: who }) => GOES_ON.includes(state) || who === 0 || who === person)
      .flatMap((one) => [
        ...(one.seller === person ? [seenBy(one, 'seller', 'buyer')] : []),
        ...(one.buyer === person ? [seenBy(one, 'buyer', 'seller')] : []),
      ]);
  return [ask, (rows) => new Map(people.map((person) => [person, of(rows, person)]))];
}

const DONE = `state = 'done'`;
/** How many trades somebody did. That is enough to know whether an app has all of them. This is a question for atOnce(). */
export const howMany = (env, person) => [
  env.MARKET.prepare(`SELECT COUNT(*) AS done FROM trades WHERE ${withThem('= ?1', DONE)}`).bind(person),
  ([{ done }]) => done,
];

/** What one of the two sees of a trade that is done. `at` is when that was. */
export function asPast(one, person) {
  const [me, other] = one.seller === person ? ['seller', 'buyer'] : ['buyer', 'seller'];
  const { id, changed: at, item, amount, signs, [other]: number, [`${other}_name`]: name, [`${other}_username`]: username } = one;
  return { id, me, at, other: number, name, username, item, about: JSON.parse(one.about), amount, signs, wants: JSON.parse(one.wants) };
}

/** Everything that somebody sold and bought, the newest first, and how many that are. With `after` it's only what they did since that
 * moment. */
export async function history(env, person, after) {
  const which = withThem('= ?1 AND changed >= ?2', DONE);
  const past = env.MARKET.prepare(`SELECT * FROM trades WHERE ${which} ORDER BY changed DESC, id DESC LIMIT ${PAST}`).bind(person, after);
  const [trades, done] = await atOnce(env.MARKET, [[past, (rows) => rows.map((one) => asPast(one, person))], howMany(env, person)]);
  return { trades, done };
}

/** POST /trades {offer, amount, signs, wants, ...}, or {trade, say, server, was}. With only {say} it's `away` or `back`. */
export async function trade(request, env, person) {
  const letter = await sent(request);
  if (Number.isSafeInteger(letter?.offer)) return askFor(env, person, letter);
  if (Number.isSafeInteger(letter?.trade)) {
    if (letter.say === 'join') return join(env, person, letter);
    if (letter.say === 'again') return again(env, person, letter);
    if (Object.hasOwn(SAYS, letter.say)) return say(env, person, letter);
  }
  if (letter?.trade !== undefined || !['away', 'back'].includes(letter?.say)) return no(400, 'this is not a trade');
  // The app says that nobody sees its messages for a while, because the macro plays. What has to be done in time already, goes on.
  if (await setAway(env, person, letter.say === 'away' ? 1 : 0)) await tell(env, [], { moved: [person] });
  return answer({});
}

// ---------------------------------------------------------- who is there

/** Gives whether that is different now. */
export async function setAway(env, person, is) {
  const { meta } = await env.MARKET.prepare('UPDATE sellers SET away = ?2 WHERE id = ?1 AND away <> ?2').bind(person, is).run();
  return Boolean(meta.changes);
}

/** Somebody missed something, so they aren't there. What they have to do in time waits until they're back. */
async function isAway(env, person) {
  const db = env.MARKET;
  await db.batch([
    db.prepare('UPDATE sellers SET away = 1 WHERE id = ?1').bind(person),
    db
      .prepare(
        `UPDATE trades SET until = NULL, ends = NULL, seller_at = NULL, buyer_at = NULL
           WHERE ${IN_TIME} AND state <> 'meeting' AND until IS NOT NULL AND ?1 IN (seller, buyer)`,
      )
      .bind(person),
  ]);
}

// ---------------------------------------------------------- asking somebody

/** You answer a listing. The app says what it shows as the price, because that can be a minute old. There are three ways:
 *
 *   you press Buy                 `bees` are the places of the beequips that you give, when they ask for those
 *   you make an offer             `gives` is what you give, as {signs, wants}
 *   you sell what somebody wants  `bee` is its place, when it's a beequip
 */
async function askFor(env, person, { offer: number, amount, signs, wants, bee, bees, gives }) {
  const other = gives === undefined ? null : givenIn(gives);
  if ((gives !== undefined && !other) || !(bees === undefined || (Array.isArray(bees) && bees.every(isPlace)))) return no(400, 'this is not a trade');
  const [db, time] = [env.MARKET, now()];
  const listing = db.prepare('SELECT offers.*, name, username FROM offers JOIN sellers ON sellers.id = seller WHERE offers.id = ?1 AND shows <= ?2');
  const asked = db.prepare(
    `SELECT id, state, about, signs, wants FROM trades
       WHERE ${withThem('= ?1', NOW)} AND ${ASKER} = ?1 AND offer = ?2
         AND (${OPEN} OR (state = 'no' AND offered AND changed > ?3) OR (state = 'stopped' AND changed > ?4))`,
  );
  const [[offer, before, not_now], me] = await Promise.all([
    atOnce(db, [
      [listing.bind(number, time), ([one]) => one],
      [asked.bind(person, number, time - DAY, time - SOON), (rows) => rows],
      whyNot(env, person, number),
    ]),
    env.USERDATA.prepare('SELECT id, name, username, mine FROM people WHERE id = ?1').bind(person).first(),
  ]);
  if (!offer || (offer.seller === person && !env.TESTING)) return no(409, 'sold');
  if (amount !== offer.amount || signs !== offer.signs || JSON.stringify(wants) !== offer.wants) return no(409, 'changed');
  if (offer.buying && other) return no(400, 'this is not a trade');
  const [nos, stops] = ['no', 'stopped'].map((state) => before.filter((one) => one.state === state));
  const open = before.find((one) => !nos.includes(one) && !stops.includes(one));
  if (open) return answer({ id: open.id });
  if (stops.length >= STOPS) return no(409, 'too often');
  if (not_now) return no(409, not_now);

  const mine = JSON.parse(me.mine ?? 'null');
  const { about, why } = offer.buying ? answerWith(mine, offer, bee) : { about: offer.about };
  let price = { signs: offer.signs, wants: JSON.parse(offer.wants) };
  if (other) price = given(mine, other);
  else if (!offer.buying && offer.seller !== person) price = paid(mine, price, bees); // who only tries it with themselves doesn't need it
  if (why || price.why) return no(409, (why ?? price.why) === 'gone' ? 'not yours' : (why ?? price.why));
  const words = JSON.stringify(price.wants);
  const same = nos.some((one) => one.about === about && one.signs === price.signs && one.wants === words);
  if (other && (same || nos.length >= NOS)) return no(409, 'said no');

  const them = { id: offer.seller, name: offer.name, username: offer.username };
  const people = (offer.buying ? [me, them] : [them, me]).flatMap((one) => [one.id, one.name, one.username]);
  const [, { meta }] = await db.batch([
    isHere(env, me),
    db
      .prepare(
        `INSERT INTO trades (state, changed, seller, seller_name, seller_username, buyer, buyer_name, buyer_username,
                             offer, item, about, amount, signs, wants, by_seller, offered)
           SELECT 'asked', ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15
            WHERE (SELECT COUNT(*) FROM trades WHERE ${withThem('= ?16', NOW)} AND ${ASKER} = ?16 AND ${OPEN}) < ${MOST}`,
      )
      .bind(time, ...people, number, offer.item, about, offer.amount, price.signs, words, offer.buying, other ? 1 : 0, person),
  ]);
  if (!meta.changes) return no(409, 'too many');
  await tell(env, [offer.seller, person], { clicked: person });
  return answer({ id: meta.last_row_id });
}

// ---------------------------------------------------------- what has to be done in time

/** Both people of these trades are there now, so the time starts: to say yes or no to somebody who gives what you ask, and to click
 * Join after a yes. It waits as long as one of them trades with somebody else. And who agreed with somebody already, does that first
 * and answers the others after it. Gives who it is about. */
export async function startClocks(env, trades) {
  const start = (state, set, busy) =>
    env.MARKET.prepare(
      `UPDATE trades SET ${set} WHERE id ${IN('?2')} AND state = '${state}' AND until IS NULL
          AND NOT EXISTS (SELECT 1 FROM trades AS now WHERE ${IN_TIME} AND ${busy}) RETURNING seller, buyer`,
    ).bind(now(), JSON.stringify(trades));
  const either = 'now.seller IN (trades.seller, trades.buyer) OR now.buyer IN (trades.seller, trades.buyer)';
  const owner = 'CASE trades.by_seller WHEN 1 THEN trades.buyer ELSE trades.seller END IN (now.seller, now.buyer)';
  const [ready, asked] = await env.MARKET.batch([
    start('yes', `until = ?1 + ${TOGETHER}, ends = ?1 + ${TRADE}`, `now.state = 'meeting' AND now.said IS NULL AND (${either})`),
    start('asked', `until = ?1 + ${ANSWER}`, `now.ends IS NOT NULL AND ${owner}`),
  ]);
  const wait = ready.results.length ? await questionsWait(env, both(ready.results)) : [];
  return [...both([...ready.results, ...asked.results]), ...wait];
}

/** These people do something else first, so nobody has to have their answer now. After that they get all of the time again. */
async function questionsWait(env, people) {
  const { results } = await env.MARKET.prepare(
    `UPDATE trades SET until = NULL
       WHERE ${IN_TIME} AND state = 'asked' AND until IS NOT NULL AND ${ASKED} ${IN('?1')} RETURNING seller, buyer`,
  )
    .bind(JSON.stringify(people))
    .all();
  return both(results);
}

/** When the first of those times is over (next), or null. And the version of the Market, because that is always asked together. This is a
 * question for atOnce(). */
export const clockOf = (env) => [
  env.MARKET.prepare(
    `SELECT MIN(at) AS next, (SELECT MAX(version) FROM changed) AS version FROM (
       SELECT CASE WHEN state = 'asked' OR said IS NOT NULL THEN until ELSE ends END AS at FROM trades WHERE ${IN_TIME}
       UNION ALL SELECT shows FROM offers WHERE shows > 0)`,
  ),
  ([clock]) => clock,
];

/** Does everything for which the time is over by now. Gives who has to hear something because of that, who is away now (moved), and which
 * trades are done (past). */
export async function settle(env) {
  const [db, heard, moved] = [env.MARKET, [], []];
  // One of them said that it's done, and the other one didn't say that it isn't.
  const { results: done } = await db
    .prepare(
      `UPDATE trades SET state = 'done', changed = ?1, tell = seller + buyer - said, ${WIPED}
         WHERE ${IN_TIME} AND state = 'meeting' AND said IS NOT NULL AND until < ?1 RETURNING *`,
    )
    .bind(now())
    .all();
  for (const one of done) heard.push(one.seller, one.buyer, ...(await isDone(env, one)));
  const over = `(state = 'asked' AND until < ?1) OR (state <> 'asked' AND said IS NULL AND ends < ?1)`;
  const next = `UPDATE trades SET changed = ?1, tell = 0, ${WIPED},
      state = CASE state WHEN 'asked' THEN 'late' WHEN 'yes' THEN 'missed' ELSE 'failed' END,
      fault = CASE state WHEN 'asked' THEN ${ASKED} WHEN 'yes' THEN ${NOT_READY} ELSE ${NOBODY_KNOWS} END
    WHERE id = (SELECT id FROM trades WHERE ${IN_TIME} AND (${over}) ORDER BY COALESCE(ends, until), id LIMIT 1) RETURNING *`;
  for (;;) {
    // One after the other, because who misses one of them is away, and then the others wait.
    const [one] = (await db.prepare(next).bind(now()).all()).results;
    if (!one) break;
    heard.push(one.seller, one.buyer, ...(await wentWrong(env, one)));
    const missing = { [NOBODY_KNOWS]: [], [BOTH]: [one.seller, one.buyer] }[one.fault] ?? [one.fault];
    for (const person of missing) await isAway(env, person);
    moved.push(...missing);
  }
  // What was out for a while is back in the Market.
  const which = 'shows > 0 AND shows <= ?1';
  const [, { results: back }] = await db.batch([
    different(env, which, now()),
    db.prepare(`UPDATE offers SET shows = 0, why = NULL WHERE ${which} RETURNING seller`).bind(now()),
  ]);
  return { people: [...heard, ...back.map(({ seller }) => seller)], moved, past: done };
}

/** This trade went wrong, see rules.js. For `out` see blame() there. What is out of the Market now doesn't need an answer anymore, and
 * who can't ask anybody now doesn't get one. Gives who has to hear that. */
async function wentWrong(env, one, out = true) {
  const heard = [];
  for (const { person, thing, warning, locked } of await blame(env, one, out)) {
    const { results } = await env.MARKET.prepare(
      `UPDATE trades SET changed = ?2, ${WIPED}, state = 'gone', tell = NULLIF(${ASKER}, ?1)
         WHERE ${withThem('= ?1', NOW)} AND state = 'asked'
           AND CASE ${ASKER} WHEN ?1 THEN ?4 ELSE ${ASKED} = ?1 AND (?5 OR (NOT offered AND ${THING('by_seller')} = ?3)) END RETURNING seller, buyer`,
    )
      .bind(person, now(), thing, locked || (warning && thing === null) ? 1 : 0, locked ? 1 : 0)
      .all();
    heard.push(...both(results));
  }
  return heard;
}

// ---------------------------------------------------------- to the same server

/** Somebody clicks Join. `server` is where they are, when the other one can come there. Once both did this, the buyer goes to the
 * seller, or else the seller to the buyer. When neither is possible there is no server yet, and their apps look for one (meet).
 * After the two minutes it starts all over, with this one ready. In the last second of those their app can say already that they are
 * over, and then who was ready clicks it again. */
async function join(env, person, { trade: number, server }) {
  const db = env.MARKET;
  const at = (who) => `${who}_at = CASE WHEN ${who} = ?2 THEN COALESCE(NULLIF(?4, stuck), '') WHEN until >= ?3 THEN ${who}_at END`;
  const goes_on = `until > ?3 + 1 OR (until >= ?3 AND CASE seller WHEN ?2 THEN seller_at ELSE buyer_at END IS NULL)`;
  const [{ meta }, , { results }] = await db.batch([
    db
      .prepare(
        `UPDATE trades SET changed = ?3, ${at('seller')}, ${at('buyer')}, until = CASE WHEN ${goes_on} THEN until ELSE MIN(?3 + ${TOGETHER}, ends) END
           WHERE id = ?1 AND ?2 IN (seller, buyer) AND state = 'yes' AND ends >= ?3`,
      )
      .bind(number, person, now(), SERVER.test(server) ? server : ''),
    db
      .prepare(
        `UPDATE trades SET state = 'meeting', server = COALESCE(NULLIF(seller_at, ''), NULLIF(buyer_at, ''))
           WHERE id = ?1 AND state = 'yes' AND seller_at IS NOT NULL AND buyer_at IS NOT NULL`,
      )
      .bind(number),
    byNumber(env, number, person),
  ]);
  const [one] = results;
  if (!one || (!meta.changes && one.state !== 'meeting')) return no(409, 'gone');
  await tell(env, [one.seller, one.buyer, ...(one.state === 'meeting' ? await othersWait(env, one) : [])], { clicked: person });
  return answer({ server: one.server });
}

/** This trade, when this person is in it. */
const byNumber = (env, number, person) => env.MARKET.prepare('SELECT * FROM trades WHERE id = ?1 AND ?2 IN (seller, buyer)').bind(number, person);

/** It didn't work in that server, so both have to click Join again, and then it's another one. Who says this is ready already. */
async function again(env, person, { trade: number }) {
  await env.MARKET.prepare(
    `UPDATE trades SET state = 'yes', stuck = server, server = NULL, said = NULL, until = MIN(?3 + ${TOGETHER}, ends), seller_at = NULL, buyer_at = NULL
       WHERE id = ?1 AND ?2 IN (seller, buyer) AND state = 'meeting' AND ends >= ?3`,
  )
    .bind(number, person, now())
    .run();
  return join(env, person, { trade: number });
}

/** Two people go to each other now. Who else agreed with one of them, gets all of the time again when that is over. */
async function othersWait(env, { id, seller, buyer }) {
  const { results } = await env.MARKET.prepare(
    `UPDATE trades SET until = NULL, ends = NULL, seller_at = NULL, buyer_at = NULL
       WHERE ${IN_TIME} AND (seller IN (?1, ?2) OR buyer IN (?1, ?2)) AND id <> ?3 AND state = 'yes' AND until IS NOT NULL RETURNING seller, buyer`,
  )
    .bind(seller, buyer, id)
    .all();
  return both(results);
}

// ---------------------------------------------------------- what people say

/** By who it is when somebody stops after a yes: that one. But when the time to click Join is over, it's who didn't do that, and when
 * they were on their way to each other already, nobody knows it. As long as they aren't both there you can take back what you asked.
 * But who has it in the Market for that price can't, because that is the same as saying no to it. */
const stoppedBy = (who, time) =>
  `CASE state WHEN 'asked' THEN NULL WHEN 'meeting' THEN ${NOBODY_KNOWS} ELSE
     CASE WHEN until >= ${time} THEN ${who} WHEN until < ${time} THEN ${NOT_READY} WHEN ${who} = ${ASKED} AND NOT offered THEN ${who} END END`;
/** Two of them have to say it. When you try it with yourself, that is one. */
const AGREES = '(said = seller + buyer - ?2 OR seller = buyer)';

/** What the two people can say: what that does, and when they can. ?1 is the trade, ?2 who says it and ?3 the time. The other one is
 * seller + buyer - ?2. */
const SAYS = {
  yes: [`changed = ?3, state = 'yes', until = NULL`, `${ASKED} = ?2 AND state = 'asked' AND (until IS NULL OR until >= ?3)`],
  no: [
    `changed = ?3, state = 'no', tell = ${ASKER}, fault = CASE WHEN NOT offered THEN ?2 END, ${WIPED}`,
    `${ASKED} = ?2 AND state = 'asked' AND (until IS NULL OR until >= ?3)`,
  ],
  meet: [`changed = ?3, state = 'meeting', server = ?4`, `?2 IN (seller, buyer) AND ends >= ?3 AND (state = 'yes' OR (state = 'meeting' AND server IS ?5))`],
  here: [
    'seller_at = CASE seller WHEN ?2 THEN ?4 ELSE seller_at END, buyer_at = CASE buyer WHEN ?2 THEN ?4 ELSE buyer_at END',
    `?2 IN (seller, buyer) AND state = 'meeting'`,
  ],
  done: [
    `state = CASE WHEN ${AGREES} THEN 'done' ELSE state END, changed = CASE WHEN ${AGREES} THEN ?3 ELSE changed END,
     until = CASE WHEN said IS NULL THEN ?3 + ${ANSWER} ELSE until END, said = ?2`,
    `?2 IN (seller, buyer) AND state = 'meeting'`,
  ],
  'not done': ['said = NULL, until = NULL', `said = seller + buyer - ?2 AND state = 'meeting'`],
  stop: [
    `changed = ?3, state = 'stopped', tell = CASE state WHEN 'asked' THEN NULL ELSE seller + buyer - ?2 END, fault = ${stoppedBy('?2', '?3')}, ${WIPED}`,
    `(?2 IN (seller, buyer) AND state IN ('yes', 'meeting')) OR (${ASKER} = ?2 AND state = 'asked')`,
  ],
  // Without the time, because that isn't when it was done
  seen: ['tell = CASE WHEN tell = 0 AND seller <> buyer THEN seller + buyer - ?2 END', '?2 IN (seller, buyer) AND tell IN (0, ?2)'],
};
const ANY_TIME = ['not done', 'seen']; // those don't need to know the time

/** `server` is where they meet, or where this person is now. When it's another one than before, `was` is the one that it was. If
 * that isn't right, the other one was faster, and then it stays what that one said. */
async function say(env, person, { trade: number, say: what, server, was }) {
  const more = { meet: [server, was ?? null], here: [server] }[what] ?? [];
  if (more.length && !SERVER.test(server)) return no(400, 'this is not a server');
  const db = env.MARKET;
  const [set, when] = SAYS[what];
  const values = [number, person, ...(ANY_TIME.includes(what) ? [] : [now()]), ...more];
  const { results } = await db.prepare(`UPDATE trades SET ${set} WHERE id = ?1 AND (${when}) RETURNING *`).bind(...values).all();
  const one = results[0] ?? (await byNumber(env, number, person).first());
  // When the other one was faster with a server, you go there. And on two computers you can see a message twice.
  if (!one || (!results.length && !(what === 'meet' && one.state === 'meeting') && what !== 'seen')) return no(409, 'gone');
  const people = what === 'seen' ? [person] : [one.seller, one.buyer];
  const past = what === 'done' && one.state === 'done' ? [one] : [];
  if (past.length) people.push(...(await isDone(env, one)));
  if (what === 'not done') people.push(...(await othersWait(env, one)));
  if ((what === 'no' || what === 'stop') && one.fault !== null) {
    // When it's the other one who stops halfway, the listing can stay in the Market.
    const owner = one.by_seller ? one.buyer : one.seller;
    people.push(...(await wentWrong(env, one, one.fault !== NOBODY_KNOWS || person === owner)));
  }
  await tell(env, people, { clicked: person, past });
  return answer({ server: one.server });
}

/** They traded, so it isn't in the Market anymore. Gives who has to hear that. */
async function isDone(env, one) {
  const { id, seller, buyer, offer } = one;
  const [db, [worth, count]] = [env.MARKET, await counted(env, one)];
  const isFirst = `NOT EXISTS (SELECT 1 FROM trades WHERE state = 'done' AND seller = ?2 AND buyer = ?3 AND id <> ?4)`; // then the rep is another one
  const [{ results }] = await db.batch([
    gone(env, [offer], false),
    db.prepare(`UPDATE trades SET worth = ?2, ${WIPED} WHERE id = ?1`).bind(id, worth),
    different(env, `id = ?1 OR (seller = ?2 AND ${isFirst})`, offer, seller, buyer, id),
    db.prepare('DELETE FROM offers WHERE id = ?1').bind(offer),
    newRep(env, seller),
    wentWell(env, one),
    ...count,
  ]);
  return both(results);
}

/** These listings are gone, or without `offers` every one that isn't there anymore. Who answered those has to know that. Two people who
 * are together already can go on. With `blames` it's like saying no or stopping, for who had them there. But not when they are giving it
 * to somebody at this moment. Gives what to do in the database. */
function gone(env, offers, blames) {
  const which = offers ? `offer ${IN('?3')}` : 'NOT EXISTS (SELECT 1 FROM offers WHERE offers.id = trades.offer)';
  const gives = `EXISTS (SELECT 1 FROM trades AS now WHERE now.offer = trades.offer AND now.${OPEN} AND now.state = 'meeting')`;
  const by = `CASE WHEN ${gives} THEN NULL WHEN state = 'asked' AND NOT offered THEN ${ASKED} ELSE ${stoppedBy(ASKED, '?1')} END`;
  return env.MARKET.prepare(
    `UPDATE trades SET state = 'gone', tell = ${ASKER}, changed = ?1, fault = CASE WHEN ?2 THEN ${by} END, ${WIPED}
       WHERE ${OPEN} AND state <> 'meeting' AND ${which} RETURNING *`,
  ).bind(now(), blames ? 1 : 0, ...(offers ? [JSON.stringify(offers)] : []));
}

/** For when they aren't in the Market anymore without a trade, see gone(). Gives who has to hear something. */
export async function offersGone(env, offers, blames = true) {
  if (offers && !offers.length) return [];
  const { results } = await gone(env, offers, blames).all();
  const heard = both(results);
  const once = new Map(results.filter(({ fault }) => fault !== null).map((one) => [`${one.fault} ${thingOf(one.by_seller, one.item, one.about)}`, one]));
  for (const one of once.values()) heard.push(...(await wentWrong(env, one)));
  return heard;
}

/** What nobody answered, and the ones that ended without a trade. Who doesn't answer somebody who gives what they ask for days,
 * doesn't sell it, so then it's out of the Market. Gives who that is. */
export async function forgetOldTrades(env) {
  const [db, before] = [env.MARKET, now() - LASTS];
  const silent = `id IN (SELECT offer FROM trades WHERE ${OPEN} AND state = 'asked' AND NOT offered AND changed < ?1)`;
  const people = await unlist(env, silent, before, 'silent');
  await db.batch([
    db.prepare(`DELETE FROM trades WHERE ${OPEN} AND changed < ?1`).bind(before),
    db.prepare(`DELETE FROM trades WHERE state NOT IN ('asked', 'yes', 'meeting', 'done') AND changed < ?1`).bind(before),
  ]);
  return people;
}
