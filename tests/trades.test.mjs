/* Buying something: what both people hear, and that nobody can do something that isn't theirs to do. */
import assert from 'node:assert/strict';
import test from 'node:test';
import { DAY, ask, close, logIn, now, once_a_day, open, place } from './cloudflare.mjs';

const SCARF = { Column: 4, Row: 7, Bee: 'Rad', Beequip: 'Warm Scarf', Potential: '1/5', Modifiers: ['+26% Energy'], Waxes: 0, WaxKinds: [] };
const MINE = { age: 0, hive: [SCARF], book: { Moai: 3, 'Red X': 1 }, stack: null };
const [BOB, EVE] = [{ sub: '99', name: 'Bob', preferred_username: 'bob' }, { sub: '66', name: 'Eve', preferred_username: 'eve' }];
const [ONE, TWO, THREE] = ['1', '2', '3'].map((n) => `${n.repeat(8)}-7305-47c7-9d91-99c28a68b336`);
const last = (line) => line.heard.at(-1).trades;

/** Zoë sells a Moai and a Warm Scarf, and Bob and Eve are logged in too. */
async function market(more) {
  const env = place(more);
  const [zoe, bob, eve] = [await logIn(env), await logIn(env, BOB), await logIn(env, EVE)];
  await ask(env, 'PUT /mine', { key: zoe, body: MINE });
  const sell = async (what) => (await ask(env, 'POST /market', { key: zoe, body: { amount: 1, signs: 5, wants: [], ...what } }))[1].id;
  const [moai, scarf] = [await sell({ item: 'Moai' }), await sell({ item: 'Warm Scarf', bee: [4, 7], wants: [['Kazoo', 2]] })];
  const say = async (key, body) => ask(env, 'POST /trades', { key, body });
  const buy = async (key, offer, more) => {
    const seen = (await ask(env, 'GET /market'))[1].offers.find((one) => one.id === offer);
    return say(key, { offer, amount: seen?.amount, signs: seen?.signs, wants: seen?.wants, ...more });
  };
  return { env, zoe, bob, eve, moai, scarf, say, buy };
}

test('from Buy to a trade', async () => {
  const { env, zoe, bob, scarf, buy, say } = await market();
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  assert.deepEqual([hers.heard, his.heard], [[{ trades: [] }], [{ trades: [] }]]);
  const [status, { id }] = await buy(bob, scarf);
  assert.equal(status, 200);
  const about = { id, server: null, offer: scarf, item: 'Warm Scarf', about: { Potential: '1/5', Modifiers: ['+26% Energy'], Waxes: 0, WaxKinds: [] }, amount: 1, signs: 5, wants: [['Kazoo', 2]], online: true };
  const for_zoe = { ...about, me: 'seller', asked: false, other: 99, name: 'Bob', username: 'bob', rep: 0 };
  const for_bob = { ...about, me: 'buyer', asked: true, other: 4815, name: 'Zoë', username: 'zoe_bees', rep: 0 };
  const without_age = (trades) => trades.map(({ age, ...rest }) => (assert.ok(age >= 0 && age < 3), rest));
  assert.deepEqual(without_age(last(hers)), [{ ...for_zoe, state: 'asked' }]);
  assert.deepEqual(without_age(last(his)), [{ ...for_bob, state: 'asked' }]);

  assert.equal((await say(zoe, { trade: id, say: 'yes' }))[0], 200);
  assert.deepEqual([last(hers)[0].state, last(his)[0].state], ['yes', 'yes']);
  assert.deepEqual(await say(bob, { trade: id, say: 'meet', server: ONE }), [200, { server: ONE }]);
  assert.deepEqual(without_age(last(hers)), [{ ...for_zoe, state: 'meeting', server: ONE }]);
  assert.deepEqual(await say(zoe, { trade: id, say: 'meet', server: TWO }), [200, { server: ONE }]); // he was faster, so she goes there

  assert.equal((await say(zoe, { trade: id, say: 'done' }))[0], 200);
  assert.deepEqual([last(hers), last(his).map((one) => one.state)], [[], ['done']]); // he still has to hear it
  assert.deepEqual((await ask(env, 'GET /market'))[1].offers.map((one) => one.item), ['Moai']);
  await say(bob, { trade: id, say: 'seen' });
  assert.deepEqual(last(his), []);
  assert.equal((await say(bob, { trade: id, say: 'seen' }))[0], 200);
  await close(env, his);
  assert.deepEqual((await open(env, bob)).heard, [{ trades: [] }]);
  assert.deepEqual(env.MARKET.rows('trades').map(({ state, seller_name, buyer_name, item }) => [state, seller_name, buyer_name, item]), [['done', 'Zoë', 'Bob', 'Warm Scarf']]);
});

test('selling what somebody wants', async () => {
  const { env, zoe, bob, eve, say } = await market();
  const want = async (key, what) => (await ask(env, 'POST /market', { key, body: { buying: true, stars: 0, amount: 1, signs: 5, wants: [], ...what } }))[1].id;
  const [scarf, good, moai] = [await want(bob, { item: 'Warm Scarf' }), await want(eve, { item: 'Warm Scarf', stars: 2 }), await want(bob, { item: 'Moai', amount: 3 })];
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  const answer = (key, offer, more) => say(key, { offer, amount: 1, signs: 5, wants: [], ...more });
  assert.deepEqual(await answer(zoe, good, { bee: [4, 7] }), [409, { error: 'too few stars' }]);
  for (const bee of [undefined, [1, 1], 'x']) assert.deepEqual(await answer(zoe, scarf, { bee }), [409, { error: 'not yours' }]);
  assert.deepEqual(await answer(eve, moai, { amount: 3 }), [409, { error: 'not yours' }]); // she never collected anything
  assert.deepEqual(await answer(zoe, scarf, { bee: [4, 7], signs: 4 }), [409, { error: 'changed' }]);

  const [status, { id }] = await answer(zoe, scarf, { bee: [4, 7] });
  assert.equal(status, 200);
  assert.deepEqual((await answer(zoe, scarf, { bee: [4, 7] }))[1], { id });
  const only = ({ me, asked, state, name, item, about }) => [me, asked, state, name, item, about?.Modifiers];
  assert.deepEqual(only(last(hers)[0]), ['seller', true, 'asked', 'Bob', 'Warm Scarf', ['+26% Energy']]); // he sees which one it is
  assert.deepEqual(only(last(his)[0]), ['buyer', false, 'asked', 'Zoë', 'Warm Scarf', ['+26% Energy']]);
  for (const what of ['yes', 'no', 'done', 'meet']) assert.deepEqual(await say(zoe, { trade: id, say: what, server: ONE }), [409, { error: 'gone' }]);
  assert.deepEqual(await say(bob, { trade: id, say: 'stop' }), [409, { error: 'gone' }]); // that is what no is for
  await say(bob, { trade: id, say: 'yes' });
  await say(zoe, { trade: id, say: 'meet', server: ONE });
  await say(bob, { trade: id, say: 'done' });
  assert.deepEqual([last(hers)[0].state, (await ask(env, 'GET /market'))[1].wanted.map((one) => one.id)], ['done', [moai, good]]);

  await say(zoe, { trade: id, say: 'seen' });
  const { id: no } = (await answer(zoe, moai, { amount: 3 }))[1];
  await say(bob, { trade: no, say: 'no' });
  assert.equal(last(hers)[0].state, 'no');
  assert.deepEqual(await answer(zoe, moai, { amount: 3 }), [409, { error: 'said no' }]);
  env.MARKET.sqlite.exec(`UPDATE trades SET changed = ${now() - 2 * DAY}, tell = NULL`);
  await answer(zoe, moai, { amount: 3 });
  await ask(env, `DELETE /market?id=${moai}`, { key: bob });
  assert.deepEqual([last(hers).map((one) => one.state), last(his)], [['gone'], []]);
});

test('rep', async () => {
  const { env, zoe, bob, eve, moai, scarf, buy, say } = await market({ TESTING: 'yes' });
  await ask(env, 'PUT /mine', { key: zoe, body: { ...MINE, book: { Moai: 40 } } });
  const sell = async () => (await ask(env, 'POST /market', { key: zoe, body: { item: 'Moai', amount: 1, signs: 1, wants: [] } }))[1].id;
  const trade = async (key, offer) => {
    const { id } = (await buy(key, offer))[1];
    await say(zoe, { trade: id, say: 'yes' });
    await say(zoe, { trade: id, say: 'meet', server: ONE });
    assert.equal((await say(key, { trade: id, say: 'done' }))[0], 200);
    return (await ask(env, 'GET /market'))[1].offers[0].rep;
  };
  await sell();
  assert.deepEqual([await trade(bob, moai), await trade(bob, scarf), await trade(zoe, await sell())], [1, 1, 1]); // the same person, and herself
  assert.equal(await trade(eve, await sell()), 2);
  const his = await open(env, bob);
  await buy(bob, await sell());
  assert.equal(last(his).at(-1).rep, 2);
  env.MARKET.sqlite.exec('DELETE FROM sellers'); // she was gone for a while
  await sell();
  assert.equal((await ask(env, 'GET /market'))[1].offers[0].rep, 2);
});

test('who has HiveHub open', async () => {
  const { env, zoe, bob, moai, buy } = await market();
  const online = async (version = 0) => (await ask(env, `GET /market?version=${version}`))[1].online;
  assert.deepEqual(await online(), []);
  const his = await open(env, bob);
  assert.deepEqual(await online(), []); // he doesn't sell anything, so that's nobody's business
  const hers = [await open(env, zoe), await open(env, zoe)]; // two computers
  assert.deepEqual([await online(), await online(3)], [[4815], [4815]]);
  await buy(bob, moai);
  assert.equal(last(his)[0].online, true);
  await close(env, hers[0]);
  assert.deepEqual([last(his)[0].online, await online()], [true, [4815]]);
  await close(env, hers[1]);
  assert.deepEqual([last(his)[0].online, await online()], [false, []]);
  const again = await open(env, zoe); // the message waited for her
  assert.deepEqual([again.heard.length, last(again)[0].state, last(his)[0].online], [1, 'asked', true]);
  again.other.attached -= 200_000; // that computer went to sleep
  assert.deepEqual(await online(), []);
  again.other.pinged = new Date();
  assert.deepEqual(await online(), [4815]);
});

test('no, and not asking again right away', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const his = await open(env, bob);
  const { id } = (await buy(bob, moai))[1];
  assert.equal((await buy(bob, moai))[1].id, id); // twice is once
  await say(zoe, { trade: id, say: 'no' });
  assert.equal(last(his)[0].state, 'no');
  await say(bob, { trade: id, say: 'seen' });
  assert.deepEqual(await buy(bob, moai), [409, { error: 'said no' }]);
  env.MARKET.sqlite.exec(`UPDATE trades SET changed = ${now() - 2 * DAY}`);
  assert.equal((await buy(bob, moai))[0], 200);
});

test('another price just before you press Buy', async () => {
  const { env, bob, scarf, buy } = await market();
  for (const old of [{ signs: 4 }, { amount: 2 }, { wants: [] }, { wants: undefined }]) assert.deepEqual(await buy(bob, scarf, old), [409, { error: 'changed' }]);
  assert.equal(env.MARKET.rows('trades').length, 0);
});

test('stopping', async () => {
  const { env, zoe, bob, moai, scarf, buy, say } = await market();
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  let { id } = (await buy(bob, moai))[1];
  await say(bob, { trade: id, say: 'stop' }); // before she said something
  assert.deepEqual([last(hers), last(his)], [[], []]);
  for (const [who, line] of [[zoe, his], [bob, hers]]) {
    ({ id } = (await buy(bob, who === zoe ? moai : scarf))[1]);
    await say(zoe, { trade: id, say: 'yes' });
    assert.equal((await say(who, { trade: id, say: 'stop' }))[0], 200);
    assert.deepEqual(last(line).map((one) => one.state), ['stopped']);
    assert.deepEqual(last(line === hers ? his : hers), []);
    await say(who === zoe ? bob : zoe, { trade: id, say: 'seen' });
  }
  assert.equal((await ask(env, 'GET /market'))[1].offers.length, 2); // that is still there
});

test('another server', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const { id } = (await buy(bob, moai))[1];
  await say(zoe, { trade: id, say: 'yes' });
  await say(zoe, { trade: id, say: 'meet', server: ONE });
  assert.deepEqual(await say(zoe, { trade: id, say: 'meet', server: TWO, was: ONE }), [200, { server: TWO }]); // Roblox brought her somewhere else
  assert.deepEqual(await say(bob, { trade: id, say: 'meet', server: THREE, was: ONE }), [200, { server: TWO }]);
  env.MARKET.sqlite.exec(`UPDATE trades SET changed = ${now() - 1000}`); // a quarter of an hour later that one can be gone
  assert.deepEqual(await say(bob, { trade: id, say: 'meet', server: THREE }), [200, { server: THREE }]);
});

test('only what is yours to say, at the right moment', async () => {
  const { env, zoe, bob, eve, moai, buy, say } = await market();
  assert.deepEqual(await buy(zoe, moai), [409, { error: 'sold' }]); // it's her own
  assert.deepEqual(await buy(bob, 999), [409, { error: 'sold' }]);
  const { id } = (await buy(bob, moai))[1];
  const GONE = [409, { error: 'gone' }];
  for (const [who, what] of [[bob, 'yes'], [bob, 'no'], [bob, 'done'], [zoe, 'done'], [zoe, 'stop'], [bob, 'meet'], [eve, 'yes'], [eve, 'no'], [eve, 'stop'], [eve, 'meet']]) {
    assert.deepEqual(await say(who, { trade: id, say: what, server: ONE }), GONE, what);
  }
  await say(zoe, { trade: id, say: 'yes' });
  for (const [who, what] of [[zoe, 'yes'], [zoe, 'no'], [zoe, 'done'], [eve, 'meet'], [eve, 'stop']]) {
    assert.deepEqual(await say(who, { trade: id, say: what, server: ONE }), GONE, what);
  }
  await say(bob, { trade: id, say: 'meet', server: ONE });
  assert.deepEqual(await say(eve, { trade: id, say: 'done' }), GONE);
  assert.deepEqual(await say(eve, { trade: id, say: 'meet', server: TWO, was: ONE }), GONE);
  for (const body of [{}, [], { offer: '1' }, { trade: id }, { trade: id, say: 'toString' }, { trade: `${id}`, say: 'yes' }, { trade: id, say: 'meet' }, { trade: id, say: 'meet', server: 'x' }, { trade: id, say: 'meet', server: `${ONE}&launchData=x` }]) {
    assert.equal((await say(bob, body))[0], 400, JSON.stringify(body));
  }
  assert.equal((await ask(env, 'POST /trades', { body: { offer: moai } }))[0], 401);
  assert.equal(env.MARKET.rows('trades')[0].state, 'meeting');
  assert.equal(await open(env, 'x'.repeat(64)), 401);
  assert.equal((await ask(env, 'GET /line', { key: bob }))[0], 426);
});

test('the offer is gone', async () => {
  const { env, zoe, bob, eve, moai, scarf, buy, say } = await market();
  const [his, hers] = [await open(env, bob), await open(env, eve)];
  const [first, second, third] = [(await buy(bob, moai))[1].id, (await buy(eve, moai))[1].id, (await buy(eve, scarf))[1].id];
  await say(zoe, { trade: first, say: 'yes' });
  await say(bob, { trade: first, say: 'meet', server: ONE });
  await ask(env, `DELETE /market?id=${moai}`, { key: zoe });
  assert.deepEqual(last(hers).map(({ id, state }) => [id, state]), [[second, 'gone'], [third, 'asked']]);
  assert.equal(last(his)[0].state, 'meeting'); // they are together already
  await ask(env, 'PUT /mine', { key: zoe, body: { ...MINE, hive: [{ Column: 1, Row: 1, Bee: 'Rad' }] } }); // that scarf isn't there anymore
  assert.deepEqual(last(hers).map((one) => one.state), ['gone', 'gone']);
  assert.equal((await say(bob, { trade: first, say: 'done' }))[0], 200);

  const other = await market(); // it's sold to somebody else
  const [a, b] = [(await other.buy(other.bob, other.moai))[1].id, (await other.buy(other.eve, other.moai))[1].id];
  const eves = await open(other.env, other.eve);
  await other.say(other.zoe, { trade: a, say: 'yes' });
  await other.say(other.zoe, { trade: a, say: 'meet', server: ONE });
  await other.say(other.bob, { trade: a, say: 'done' });
  assert.deepEqual(last(eves).map(({ id, state }) => [id, state]), [[b, 'gone']]);
});

test('not everything at the same time, and not forever', async () => {
  const { env, zoe, bob, buy, say } = await market();
  await ask(env, 'PUT /mine', { key: zoe, body: { ...MINE, book: { Moai: 40 } } });
  const sell = async () => (await ask(env, 'POST /market', { key: zoe, body: { item: 'Moai', amount: 1, signs: 1, wants: [] } }))[1].id;
  const said = [];
  for (let i = 0; i < 12; i++) said.push((await buy(bob, await sell()))[0]);
  assert.deepEqual(said, [...Array(10).fill(200), 409, 409]);
  await say(zoe, { trade: 1, say: 'no' });
  await say(zoe, { trade: 2, say: 'yes' });
  await say(zoe, { trade: 2, say: 'meet', server: ONE });
  await say(zoe, { trade: 2, say: 'done' });
  env.MARKET.sqlite.exec(`UPDATE trades SET changed = ${now() - 4 * DAY}`);
  await once_a_day(env);
  assert.deepEqual(env.MARKET.rows('trades').map((one) => one.state), ['done']);
});

test('buying something from yourself, to try it', async () => {
  const { env, zoe, moai, buy, say } = await market({ TESTING: 'yes' });
  const line = await open(env, zoe);
  const { id } = (await buy(zoe, moai))[1];
  assert.deepEqual(last(line).map((one) => [one.me, one.state, one.name]), [['seller', 'asked', 'Zoë'], ['buyer', 'asked', 'Zoë']]);
  await say(zoe, { trade: id, say: 'yes' });
  await say(zoe, { trade: id, say: 'meet', server: ONE });
  await say(zoe, { trade: id, say: 'done' });
  assert.deepEqual(last(line).map((one) => one.state), ['done', 'done']);
  await say(zoe, { trade: id, say: 'seen' });
  assert.equal(env.MARKET.rows('trades')[0].tell, null);
});

test('when the switchboard has a problem, the rest still works', async (t) => {
  t.mock.method(console, 'error', () => {});
  const { env, bob, moai, buy } = await market();
  env.SWITCHBOARD = { idFromName: () => assert.fail('it does not answer') };
  assert.equal((await buy(bob, moai))[0], 200);
  assert.deepEqual((await ask(env, 'GET /market'))[1].online, []);
  assert.equal(env.MARKET.rows('trades').length, 1);
});
