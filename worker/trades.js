/*
 * Trades: somebody answers a listing in the Market. That is the buyer when it's for sale, and the seller when somebody wants to
 * have it. They are in the table trades of hivehub-market, and what the states mean is in migrations/market/0002_trades.sql:
 *
 *   asked -> yes -> meeting -> done        or it ends with no, stopped or gone
 *
 * After the yes both have to click Join, within two minutes from when they are both there. Then it's a meeting: the buyer goes to
 * the seller, or the other way around, or both go to a server that is almost empty. When they don't both click it in time, the
 * trade is on hold. That isn't a state of its own: it's a yes where that time is over. One of them can click it again then.
 *
 * After every change the apps of both people get all of their open ones, over their line (worker/switchboard.js).
 */
import { DAY, now } from './logins.js';
import { answerWith, given, givenIn, isPlace, newRep, newVersion, paid } from './market.js';
import { counted } from './prices.js';
import { answer, no, sent, tell } from './talk.js';

const MOST = 10; // listings that one person answers at the same time
const NOS = 3; // so often somebody can say no to what you offer for the same thing, and then you have to wait for a day
const FRESH = 15 * 60; // after this it can be another server, because the one of the meeting can be closed by then
const TOGETHER = 2 * 60; // seconds in which both have to click Join
const LASTS = 3 * DAY; // without an answer
const PAST = 200; // so many trades that are done somebody can see, the newest ones
const SERVER = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const OPEN = `state IN ('asked', 'yes', 'meeting')`; // written like in the index, so that it's used
/** Who answered the listing, and who put it there. That one says yes or no. */
const [ASKER, ASKED] = [`CASE by_seller WHEN 1 THEN seller ELSE buyer END`, `CASE by_seller WHEN 1 THEN buyer ELSE seller END`];

/** The open ones of somebody, and the ones that they still have to hear about. `left` is how many seconds there are to click Join,
 * `joined` whether they did that, `ready` whether the other one did, and `here` whether that one is in the server where they meet. */
export async function tradesOf(env, person) {
  const time = now();
  const { results } = await env.MARKET.prepare(
    `SELECT *, ?2 - changed AS age, (SELECT rep FROM sellers WHERE id = seller) AS seller_rep, (SELECT rep FROM sellers WHERE id = buyer) AS buyer_rep,
            CASE offered WHEN 1 THEN (SELECT json_object('signs', offers.signs, 'wants', json(offers.wants)) FROM offers WHERE offers.id = trades.offer) END AS asks
       FROM trades WHERE (seller = ?1 OR buyer = ?1) AND (${OPEN} OR tell = ?1) ORDER BY id`,
  )
    .bind(person, time)
    .all();
  const seenBy = (one, me, other) => {
    const { id, offer, item, amount, signs, state, server, age, until, [`${me}_at`]: mine, [`${other}_at`]: theirs } = one;
    const [name, username, rep] = [one[`${other}_name`], one[`${other}_username`], one[`${other}_rep`] ?? 0];
    const asked = me === (one.by_seller ? 'seller' : 'buyer'); // whether it's me who answered the listing
    const goods = { offer, item, about: JSON.parse(one.about), amount, signs, wants: JSON.parse(one.wants), offered: Boolean(one.offered) };
    const asks = JSON.parse(one.asks ?? 'null'); // the price in the Market, when they offer something else
    const together = { left: until === null ? null : until - time, joined: mine !== null, ready: theirs !== null, here: Boolean(server) && theirs === server };
    return { id, me, asked, state, server, age, ...together, other: one[other], name, username, rep, asks, ...goods };
  };
  return results.flatMap((one) => [
    ...(one.seller === person ? [seenBy(one, 'seller', 'buyer')] : []),
    ...(one.buyer === person ? [seenBy(one, 'buyer', 'seller')] : []),
  ]);
}

/** Everything that somebody sold and bought, the newest first. `at` is when that was. */
export async function history(env, person) {
  const { results } = await env.MARKET.prepare(
    `SELECT * FROM trades WHERE (seller = ?1 OR buyer = ?1) AND state = 'done' ORDER BY changed DESC, id DESC LIMIT ${PAST}`,
  )
    .bind(person)
    .all();
  return results.map((one) => {
    const [me, other] = one.seller === person ? ['seller', 'buyer'] : ['buyer', 'seller'];
    const { id, changed: at, item, amount, signs, [other]: number, [`${other}_name`]: name, [`${other}_username`]: username } = one;
    return { id, me, at, other: number, name, username, item, about: JSON.parse(one.about), amount, signs, wants: JSON.parse(one.wants) };
  });
}

/** POST /trades {offer, amount, signs, wants, ...}, or {trade, say, server, was}. */
export async function trade(request, env, person) {
  const letter = await sent(request);
  if (Number.isSafeInteger(letter?.offer)) return askFor(env, person, letter);
  if (Number.isSafeInteger(letter?.trade) && letter.say === 'join') return join(env, person, letter);
  if (Number.isSafeInteger(letter?.trade) && Object.hasOwn(SAYS, letter.say)) return say(env, person, letter);
  return no(400, 'this is not a trade');
}

/** You answer a listing. The app says what it shows as the price, because that can be a minute old. There are three ways:
 *
 *   you press Buy                 `bees` are the places of the beequips that you give, when they ask for those
 *   you make an offer             `gives` is what you give, as {signs, wants}
 *   you sell what somebody wants  `bee` is its place, when it's a beequip
 */
async function askFor(env, person, { offer: number, amount, signs, wants, bee, bees, gives }) {
  const other = gives === undefined ? null : givenIn(gives);
  if ((gives !== undefined && !other) || !(bees === undefined || (Array.isArray(bees) && bees.every(isPlace)))) return no(400, 'this is not a trade');
  const db = env.MARKET;
  const offer = await db
    .prepare('SELECT offers.*, name, username FROM offers JOIN sellers ON sellers.id = seller WHERE offers.id = ?1')
    .bind(number)
    .first();
  if (!offer || (offer.seller === person && !env.TESTING)) return no(409, 'sold');
  if (amount !== offer.amount || signs !== offer.signs || JSON.stringify(wants) !== offer.wants) return no(409, 'changed');
  if (offer.buying && other) return no(400, 'this is not a trade');
  const { results: before } = await db
    .prepare(
      `SELECT id, state, about, signs, wants, offered FROM trades
         WHERE (seller = ?1 OR buyer = ?1) AND ${ASKER} = ?1 AND offer = ?2 AND (${OPEN} OR (state = 'no' AND changed > ?3))`,
    )
    .bind(person, number, now() - DAY)
    .all();
  const open = before.find(({ state }) => state !== 'no');
  if (open) return answer({ id: open.id });

  const me = await env.USERDATA.prepare('SELECT id, name, username, mine FROM people WHERE id = ?1').bind(person).first();
  const mine = JSON.parse(me.mine ?? 'null');
  const { about, why } = offer.buying ? answerWith(mine, offer, bee) : offer;
  let price = { signs: offer.signs, wants: JSON.parse(offer.wants) };
  if (other) price = given(mine, other);
  else if (!offer.buying && offer.seller !== person) price = paid(mine, price, bees); // who only tries it with themselves doesn't need it
  if (why || price.why) return no(409, (why ?? price.why) === 'gone' ? 'not yours' : (why ?? price.why));
  const words = JSON.stringify(price.wants);
  const same = before.some((one) => one.about === about && one.signs === price.signs && one.wants === words);
  if (same || (other && before.filter(({ offered }) => offered).length >= NOS)) return no(409, 'said no');

  const them = { id: offer.seller, name: offer.name, username: offer.username };
  const people = (offer.buying ? [me, them] : [them, me]).flatMap((one) => [one.id, one.name, one.username]);
  const { meta } = await db
    .prepare(
      `INSERT INTO trades (state, changed, seller, seller_name, seller_username, buyer, buyer_name, buyer_username, offer, item, about, amount, signs, wants, by_seller, offered)
         SELECT 'asked', ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15
          WHERE (SELECT COUNT(*) FROM trades WHERE ?16 IN (seller, buyer) AND ${ASKER} = ?16 AND ${OPEN}) < ${MOST}`,
    )
    .bind(now(), ...people, number, offer.item, about, offer.amount, price.signs, words, offer.buying, other ? 1 : 0, person)
    .run();
  if (!meta.changes) return no(409, 'too many');
  await tell(env, [offer.seller, person]);
  return answer({ id: meta.last_row_id });
}

/** Two people agree and are both there now, so their two minutes start. When one of them is with somebody else at this moment, it
 * waits until that is over. Gives who it is about. */
export async function startJoining(env, trades) {
  const busy = `SELECT 1 FROM trades AS now WHERE now.state = 'meeting' AND now.changed > ?1 - ${FRESH}
                   AND (now.seller IN (trades.seller, trades.buyer) OR now.buyer IN (trades.seller, trades.buyer))`;
  const { results } = await env.MARKET.prepare(
    `UPDATE trades SET until = ?1 + ${TOGETHER} WHERE id IN (SELECT value FROM json_each(?2)) AND state = 'yes' AND until IS NULL AND NOT EXISTS (${busy})
       RETURNING seller, buyer`,
  )
    .bind(now(), JSON.stringify(trades))
    .all();
  return results.flatMap(({ seller, buyer }) => [seller, buyer]);
}

/** Somebody clicks Join. `server` is where they are, when the other one can come there. Once both did this, the buyer goes to the
 * seller, or else the seller to the buyer. When neither is possible there is no server yet, and their apps look for one (meet).
 * After the two minutes it starts all over, with this one ready. */
async function join(env, person, { trade: number, server }) {
  const db = env.MARKET;
  const at = (who) => `${who}_at = CASE WHEN ${who} = ?2 THEN ?4 WHEN until >= ?3 THEN ${who}_at END`;
  const [{ meta }] = await db.batch([
    db
      .prepare(
        `UPDATE trades SET changed = ?3, ${at('seller')}, ${at('buyer')}, until = CASE WHEN until >= ?3 THEN until ELSE ?3 + ${TOGETHER} END
           WHERE id = ?1 AND ?2 IN (seller, buyer) AND state = 'yes'`,
      )
      .bind(number, person, now(), SERVER.test(server) ? server : ''),
    db
      .prepare(
        `UPDATE trades SET state = 'meeting', server = COALESCE(NULLIF(seller_at, ''), NULLIF(buyer_at, ''))
           WHERE id = ?1 AND state = 'yes' AND seller_at IS NOT NULL AND buyer_at IS NOT NULL`,
      )
      .bind(number),
  ]);
  const one = await db.prepare('SELECT * FROM trades WHERE id = ?1 AND ?2 IN (seller, buyer)').bind(number, person).first();
  if (!one || (!meta.changes && one.state !== 'meeting')) return no(409, 'gone');
  await tell(env, [one.seller, one.buyer, ...(one.state === 'meeting' ? await othersWait(env, one) : [])]);
  return answer({ server: one.server });
}

/** Two people go to each other now. Who else was about to join one of them, gets two new minutes when that is over. */
async function othersWait(env, { id, seller, buyer }) {
  const { results } = await env.MARKET.prepare(
    `UPDATE trades SET until = NULL, seller_at = NULL, buyer_at = NULL
       WHERE (seller IN (?1, ?2) OR buyer IN (?1, ?2)) AND id <> ?3 AND state = 'yes' AND until >= ?4 RETURNING seller, buyer`,
  )
    .bind(seller, buyer, id, now())
    .all();
  return results.flatMap((other) => [other.seller, other.buyer]);
}

/** What the two people can say, and when. ?1 is the trade, ?2 who says it and ?3 the time. The other one is seller + buyer - ?2. */
const SAYS = {
  yes: `changed = ?3, state = 'yes' WHERE ${ASKED} = ?2 AND state = 'asked'`,
  no: `changed = ?3, state = 'no', tell = ${ASKER} WHERE ${ASKED} = ?2 AND state = 'asked'`,
  meet: `changed = ?3, state = 'meeting', server = ?4
          WHERE ?2 IN (seller, buyer) AND (state = 'yes' OR (state = 'meeting' AND (server IS ?5 OR changed < ?3 - ${FRESH})))`,
  here: `seller_at = CASE seller WHEN ?2 THEN ?4 ELSE seller_at END, buyer_at = CASE buyer WHEN ?2 THEN ?4 ELSE buyer_at END
          WHERE ?2 IN (seller, buyer) AND state = 'meeting'`,
  done: `changed = ?3, state = 'done', tell = seller + buyer - ?2, server = NULL, until = NULL, seller_at = NULL, buyer_at = NULL
          WHERE ?2 IN (seller, buyer) AND state = 'meeting'`, // where they were is nobody's business anymore
  stop: `changed = ?3, state = 'stopped', tell = CASE state WHEN 'asked' THEN NULL ELSE seller + buyer - ?2 END
          WHERE (?2 IN (seller, buyer) AND state IN ('yes', 'meeting')) OR (${ASKER} = ?2 AND state = 'asked')`,
  seen: `tell = NULL WHERE tell = ?2`, // that isn't when it was done
};

/** `server` is where they meet, or where this person is now. When it's another one than before, `was` is the one that it was. If
 * that isn't right, the other one was faster, and then it stays what that one said. */
async function say(env, person, { trade: number, say: what, server, was }) {
  const more = { meet: [server, was ?? null], here: [server] }[what] ?? [];
  if (more.length && !SERVER.test(server)) return no(400, 'this is not a server');
  const db = env.MARKET;
  const [set, when] = SAYS[what].split(/\sWHERE\s/);
  const values = [number, person, ...(what === 'seen' ? [] : [now()]), ...more];
  const { meta } = await db.prepare(`UPDATE trades SET ${set} WHERE id = ?1 AND (${when})`).bind(...values).run();
  const one = await db.prepare('SELECT * FROM trades WHERE id = ?1 AND ?2 IN (seller, buyer)').bind(number, person).first();
  // When the other one was faster with a server, you go there. And on two computers you can see a message twice.
  if (!one || (!meta.changes && !(what === 'meet' && one.state === 'meeting') && what !== 'seen')) return no(409, 'gone');
  if (what === 'done') {
    await db.batch([db.prepare('DELETE FROM offers WHERE id = ?1').bind(one.offer), newRep(env, one.seller), newVersion(env), ...(await counted(env, one))]);
  }
  await tell(env, what === 'seen' ? [person] : [one.seller, one.buyer]);
  if (what === 'done') await offersGone(env);
  return answer({ server: one.server });
}

/** Some listings can be gone. Who answered those has to know that. Two people who are together already can go on. */
export async function offersGone(env) {
  const { results } = await env.MARKET.prepare(
    `UPDATE trades SET state = 'gone', tell = ${ASKER}, changed = ?1
       WHERE ${OPEN} AND state <> 'meeting' AND offer NOT IN (SELECT id FROM offers) RETURNING seller, buyer`,
  )
    .bind(now())
    .all();
  if (results.length) await tell(env, results.flatMap(({ seller, buyer }) => [seller, buyer]));
}

/** What nobody answered, and the ones that ended without a trade. */
export async function forgetOldTrades(env) {
  const db = env.MARKET;
  await db.batch([
    db.prepare(`DELETE FROM trades WHERE ${OPEN} AND changed < ?1`).bind(now() - LASTS),
    db.prepare(`DELETE FROM trades WHERE state IN ('no', 'stopped', 'gone') AND changed < ?1`).bind(now() - LASTS),
  ]);
}
