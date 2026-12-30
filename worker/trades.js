/*
 * Trades: somebody answers a listing in the Market. That is the buyer when it's for sale, and the seller when somebody wants to
 * have it. They are in the table trades of hivehub-market, and what the states mean is in migrations/market/0002_trades.sql:
 *
 *   asked -> yes -> meeting -> done        or it ends with no, stopped or gone
 *
 * After every change the apps of both people get all of their open ones, over their line (worker/switchboard.js).
 */
import { DAY, now } from './logins.js';
import { answerWith, newRep, newVersion } from './market.js';
import { answer, no, sent, tell } from './talk.js';

const MOST = 10; // listings that one person answers at the same time
const FRESH = 15 * 60; // after this it can be another server, because the one of the meeting can be closed by then
const LASTS = 3 * DAY; // without an answer
const SERVER = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const OPEN = `state IN ('asked', 'yes', 'meeting')`; // written like in the index, so that it's used
/** Who answered the listing, and who put it there. That one says yes or no. */
const [ASKER, ASKED] = [`CASE by_seller WHEN 1 THEN seller ELSE buyer END`, `CASE by_seller WHEN 1 THEN buyer ELSE seller END`];

/** The open ones of somebody, and the ones that they still have to hear about. */
export async function tradesOf(env, person) {
  const { results } = await env.MARKET.prepare(
    `SELECT *, ?2 - changed AS age, (SELECT rep FROM sellers WHERE id = seller) AS seller_rep, (SELECT rep FROM sellers WHERE id = buyer) AS buyer_rep
       FROM trades WHERE (seller = ?1 OR buyer = ?1) AND (${OPEN} OR tell = ?1) ORDER BY id`,
  )
    .bind(person, now())
    .all();
  const seenBy = (one, me, other) => {
    const { id, offer, item, amount, signs, state, server, age } = one;
    const [name, username, rep] = [one[`${other}_name`], one[`${other}_username`], one[`${other}_rep`] ?? 0];
    const asked = me === (one.by_seller ? 'seller' : 'buyer'); // whether it's me who answered the listing
    return { id, me, asked, state, server, age, other: one[other], name, username, rep, offer, item, about: JSON.parse(one.about), amount, signs, wants: JSON.parse(one.wants) };
  };
  return results.flatMap((one) => [
    ...(one.seller === person ? [seenBy(one, 'seller', 'buyer')] : []),
    ...(one.buyer === person ? [seenBy(one, 'buyer', 'seller')] : []),
  ]);
}

/** POST /trades {offer, amount, signs, wants, bee}, or {trade, say, server, was}. */
export async function trade(request, env, person) {
  const letter = await sent(request);
  if (Number.isSafeInteger(letter?.offer)) return askFor(env, person, letter);
  if (Number.isSafeInteger(letter?.trade) && Object.hasOwn(SAYS, letter.say)) return say(env, person, letter);
  return no(400, 'this is not a trade');
}

/** You press Buy, or you sell what somebody wants. The app says what it shows as the price, because that can be a minute old. Of
 * a beequip that you sell, `bee` is the [column, row] of who wears it. */
async function askFor(env, person, { offer: number, amount, signs, wants, bee }) {
  const db = env.MARKET;
  const offer = await db
    .prepare('SELECT offers.*, name, username FROM offers JOIN sellers ON sellers.id = seller WHERE offers.id = ?1')
    .bind(number)
    .first();
  if (!offer || (offer.seller === person && !env.TESTING)) return no(409, 'sold');
  if (amount !== offer.amount || signs !== offer.signs || JSON.stringify(wants) !== offer.wants) return no(409, 'changed');
  const before = await db
    .prepare(`SELECT id, state FROM trades WHERE ?1 IN (seller, buyer) AND ${ASKER} = ?1 AND offer = ?2 AND (${OPEN} OR (state = 'no' AND changed > ?3))`)
    .bind(person, number, now() - DAY)
    .first();
  if (before) return before.state === 'no' ? no(409, 'said no') : answer({ id: before.id });
  const me = await env.USERDATA.prepare('SELECT ?1 AS id, name, username, CASE WHEN ?2 THEN mine END AS mine FROM people WHERE id = ?1').bind(person, offer.buying).first();
  const { about, why } = offer.buying ? answerWith(JSON.parse(me.mine ?? 'null'), offer, bee) : offer;
  if (why) return no(409, why === 'gone' ? 'not yours' : why);
  const other = { id: offer.seller, name: offer.name, username: offer.username };
  const people = (offer.buying ? [me, other] : [other, me]).flatMap((one) => [one.id, one.name, one.username]);
  const { meta } = await db
    .prepare(
      `INSERT INTO trades (state, changed, seller, seller_name, seller_username, buyer, buyer_name, buyer_username, offer, item, about, amount, signs, wants, by_seller)
         SELECT 'asked', ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14
          WHERE (SELECT COUNT(*) FROM trades WHERE ?15 IN (seller, buyer) AND ${ASKER} = ?15 AND ${OPEN}) < ${MOST}`,
    )
    .bind(now(), ...people, number, offer.item, about, offer.amount, offer.signs, offer.wants, offer.buying, person)
    .run();
  if (!meta.changes) return no(409, 'too many');
  await tell(env, [offer.seller, person]);
  return answer({ id: meta.last_row_id });
}

/** What the two people can say, and when. ?1 is the trade, ?2 who says it and ?3 the time. The other one is seller + buyer - ?2. */
const SAYS = {
  yes: `state = 'yes' WHERE ${ASKED} = ?2 AND state = 'asked'`,
  no: `state = 'no', tell = ${ASKER} WHERE ${ASKED} = ?2 AND state = 'asked'`,
  meet: `state = 'meeting', server = ?4 WHERE ?2 IN (seller, buyer) AND (state = 'yes' OR (state = 'meeting' AND (server = ?5 OR changed < ?3 - ${FRESH})))`,
  done: `state = 'done', tell = seller + buyer - ?2 WHERE ?2 IN (seller, buyer) AND state = 'meeting'`,
  stop: `state = 'stopped', tell = CASE state WHEN 'asked' THEN NULL ELSE seller + buyer - ?2 END
          WHERE (?2 IN (seller, buyer) AND state IN ('yes', 'meeting')) OR (${ASKER} = ?2 AND state = 'asked')`,
  seen: `tell = NULL WHERE tell = ?2`,
};

async function say(env, person, { trade: number, say: what, server, was }) {
  if (what === 'meet' && !SERVER.test(server)) return no(400, 'this is not a server');
  const db = env.MARKET;
  const [set, when] = SAYS[what].split(/\sWHERE\s/);
  const values = [number, person, now(), ...(what === 'meet' ? [server, was ?? null] : [])];
  const { meta } = await db.prepare(`UPDATE trades SET changed = ?3, ${set} WHERE id = ?1 AND (${when})`).bind(...values).run();
  const one = await db.prepare('SELECT * FROM trades WHERE id = ?1 AND ?2 IN (seller, buyer)').bind(number, person).first();
  // When the other one was faster with a server, you go there. And on two computers you can see a message twice.
  if (!one || (!meta.changes && !(what === 'meet' && one.state === 'meeting') && what !== 'seen')) return no(409, 'gone');
  if (what === 'done') await db.batch([db.prepare('DELETE FROM offers WHERE id = ?1').bind(one.offer), newRep(env, one.seller), newVersion(env)]);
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
