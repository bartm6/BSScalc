/* Zoë, Bob and Eve, with something in the Market. The tests of the trades and of the rules are about them. */
import assert from 'node:assert/strict';
import { ask, close, logIn, open, place } from './cloudflare.mjs';

export const SCARF = { Column: 4, Row: 7, Bee: 'Rad', Beequip: 'Warm Scarf', Potential: '1/5', Modifiers: ['+26% Energy'], Waxes: 0, WaxKinds: [] };
export const MINE = { age: 0, hive: [SCARF], book: { Moai: 3, 'Red X': 1 }, stack: null };
export const [GOOD, BAD] = ['4/5', '1/5'].map((Potential) => ({ Potential, Modifiers: ['+Ability: Melody'], Waxes: 0, WaxKinds: [] }));
const KAZOOS = [BAD, GOOD, GOOD].map((on, i) => ({ Column: i + 1, Row: 1, Bee: 'Honey', Beequip: 'Kazoo', ...on }));
export const THEIRS = { age: 0, hive: KAZOOS, book: { 'Leo Star Sign': 60, 'Aries Star Sign': 40 }, stack: null };
export const [BOB, EVE] = [{ sub: '99', name: 'Bob', preferred_username: 'bob' }, { sub: '66', name: 'Eve', preferred_username: 'eve' }];
export const [ONE, TWO, THREE] = ['1', '2', '3'].map((n) => `${n.repeat(8)}-7305-47c7-9d91-99c28a68b336`);
/** What somebody heard over their line about their own trades. What changes in the Market comes over it too. */
export const heard = (line) => line.heard.filter(({ trades }) => trades);
export const last = (line) => heard(line).at(-1).trades;

/** Zoë sells a Moai and a Warm Scarf. Bob and Eve are logged in too, and they have enough to buy that. */
export async function market(more) {
  const env = place(more);
  const [zoe, bob, eve] = [await logIn(env), await logIn(env, BOB), await logIn(env, EVE)];
  await ask(env, 'PUT /mine', { key: zoe, body: MINE });
  for (const key of [bob, eve]) await ask(env, 'PUT /mine', { key, body: THEIRS });
  const sell = async (what, key = zoe) => (await ask(env, 'POST /market', { key, body: { amount: 1, signs: 5, wants: [], ...what } }))[1].id;
  const [moai, scarf] = [await sell({ item: 'Moai' }), await sell({ item: 'Warm Scarf', bee: [4, 7], wants: [['Kazoo', 1, { Potential: '4/5' }], ['Kazoo', 1]] })];
  const say = async (key, body) => ask(env, 'POST /trades', { key, body });
  /** Somebody clicks this, and that works. */
  const does = async (key, trade, what, server) => assert.equal((await say(key, { trade, say: what, server }))[0], 200, what);
  const buy = async (key, offer, more) => {
    const seen = (await ask(env, 'GET /market'))[1].offers.find((one) => one.id === offer);
    return say(key, { offer, amount: seen?.amount, signs: seen?.signs, wants: seen?.wants, ...more });
  };
  /** Zoë said yes to this one, and they both click Join. She is in a server where the other one can come. */
  const meet = async (key, trade) => {
    await does(zoe, trade, 'yes');
    for (const who of new Set([zoe, key])) await does(who, trade, 'join', who === zoe ? ONE : '');
  };
  /** Somebody buys this from Zoë, and it's done. */
  const trades = async (key, offer, more) => {
    const lines = await Promise.all([zoe, key].map((who) => open(env, who)));
    const { id } = (await buy(key, offer, more))[1];
    await meet(key, id);
    for (const who of new Set([zoe, key])) await does(who, id, 'done');
    for (const line of lines) await close(env, line);
  };
  return { env, zoe, bob, eve, moai, scarf, sell, say, does, buy, meet, trades };
}
