/* Buying something: what both people hear, and that nobody can do something that isn't theirs to do. */
import assert from 'node:assert/strict';
import test from 'node:test';
import { startJoining } from '../worker/trades.js';
import { DAY, ask, close, logIn, now, once_a_day, open, place } from './cloudflare.mjs';

const SCARF = { Column: 4, Row: 7, Bee: 'Rad', Beequip: 'Warm Scarf', Potential: '1/5', Modifiers: ['+26% Energy'], Waxes: 0, WaxKinds: [] };
const MINE = { age: 0, hive: [SCARF], book: { Moai: 3, 'Red X': 1 }, stack: null };
const [GOOD, BAD] = ['4/5', '1/5'].map((Potential) => ({ Potential, Modifiers: ['+Ability: Melody'], Waxes: 0, WaxKinds: [] }));
const THEIRS = { age: 0, hive: [BAD, GOOD, GOOD].map((on, i) => ({ Column: i + 1, Row: 1, Bee: 'Honey', Beequip: 'Kazoo', ...on })), book: { 'Leo Star Sign': 60, 'Aries Star Sign': 40 }, stack: null };
const [BOB, EVE] = [{ sub: '99', name: 'Bob', preferred_username: 'bob' }, { sub: '66', name: 'Eve', preferred_username: 'eve' }];
const [ONE, TWO, THREE] = ['1', '2', '3'].map((n) => `${n.repeat(8)}-7305-47c7-9d91-99c28a68b336`);
const last = (line) => line.heard.at(-1).trades;

/** Zoë sells a Moai and a Warm Scarf. Bob and Eve are logged in too, and they have enough to buy that. */
async function market(more) {
  const env = place(more);
  const [zoe, bob, eve] = [await logIn(env), await logIn(env, BOB), await logIn(env, EVE)];
  await ask(env, 'PUT /mine', { key: zoe, body: MINE });
  for (const key of [bob, eve]) await ask(env, 'PUT /mine', { key, body: THEIRS });
  const sell = async (what) => (await ask(env, 'POST /market', { key: zoe, body: { amount: 1, signs: 5, wants: [], ...what } }))[1].id;
  const [moai, scarf] = [await sell({ item: 'Moai' }), await sell({ item: 'Warm Scarf', bee: [4, 7], wants: [['Kazoo', 1, { Potential: '4/5' }], ['Kazoo', 1]] })];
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
  const [status, { id }] = await buy(bob, scarf, { bees: [[3, 1], [1, 1]] });
  assert.equal(status, 200);
  const on_scarf = { Potential: '1/5', Modifiers: ['+26% Energy'], Waxes: 0, WaxKinds: [] };
  const gives = [['Kazoo', 1, GOOD], ['Kazoo', 1, BAD]]; // exactly what he gives
  const together = { left: null, joined: false, ready: false, here: false };
  const about = { id, server: null, offer: scarf, item: 'Warm Scarf', about: on_scarf, amount: 1, signs: 5, wants: gives, offered: false, asks: null, online: true, ...together };
  const for_zoe = { ...about, me: 'seller', asked: false, other: 99, name: 'Bob', username: 'bob', rep: 0 };
  const for_bob = { ...about, me: 'buyer', asked: true, other: 4815, name: 'Zoë', username: 'zoe_bees', rep: 0 };
  const without_age = (trades) => trades.map(({ age, left, ...rest }) => (assert.ok(age >= 0 && age < 3), { ...rest, left: left && Math.round(left / 5) * 5 }));
  assert.deepEqual(without_age(last(hers)), [{ ...for_zoe, state: 'asked' }]);
  assert.deepEqual(without_age(last(his)), [{ ...for_bob, state: 'asked' }]);

  assert.equal((await say(zoe, { trade: id, say: 'yes' }))[0], 200);
  assert.deepEqual([without_age(last(hers)), without_age(last(his))], [[{ ...for_zoe, state: 'yes', left: 120 }], [{ ...for_bob, state: 'yes', left: 120 }]]);
  assert.deepEqual(await say(bob, { trade: id, say: 'join', server: TWO }), [200, { server: null }]); // nobody goes anywhere yet
  assert.deepEqual(without_age(last(hers)), [{ ...for_zoe, state: 'yes', left: 120, ready: true }]);
  assert.deepEqual(without_age(last(his)), [{ ...for_bob, state: 'yes', left: 120, joined: true }]);
  assert.deepEqual(await say(zoe, { trade: id, say: 'join', server: ONE }), [200, { server: ONE }]); // so he goes to her
  assert.deepEqual(without_age(last(hers)), [{ ...for_zoe, state: 'meeting', server: ONE, left: 120, joined: true, ready: true }]);
  assert.deepEqual(without_age(last(his)), [{ ...for_bob, state: 'meeting', server: ONE, left: 120, joined: true, ready: true, here: true }]);
  assert.equal((await say(bob, { trade: id, say: 'here', server: ONE }))[0], 200);
  assert.equal(last(hers)[0].here, true);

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

test('who goes to whom', async () => {
  for (const [hers, his, server] of [[ONE, TWO, ONE], [ONE, '', ONE], ['', TWO, TWO], ['', '', null], [undefined, undefined, null], ['x', `${TWO}&launchData=x`, null]]) {
    for (const first of ['zoe', 'bob']) {
      const { env, zoe, bob, moai, buy, say } = await market();
      const [her, him] = [await open(env, zoe), await open(env, bob)];
      const { id } = (await buy(bob, moai))[1];
      await say(zoe, { trade: id, say: 'yes' });
      const clicks = [[zoe, hers], [bob, his]].map(([who, where]) => () => say(who, { trade: id, say: 'join', server: where }));
      if (first === 'bob') clicks.reverse();
      assert.deepEqual(await clicks[0](), [200, { server: null }]);
      assert.deepEqual([last(her)[0].state, last(him)[0].state], ['yes', 'yes']);
      assert.deepEqual(await clicks[1](), [200, { server }]); // the buyer to the seller, whoever was first
      assert.deepEqual([last(her)[0].server, last(him)[0].server, last(her)[0].state], [server, server, 'meeting']);
      if (server) continue;
      const looks = await Promise.all([say(bob, { trade: id, say: 'meet', server: TWO, was: null }), say(zoe, { trade: id, say: 'meet', server: THREE, was: null })]);
      const { server: found } = last(her)[0]; // both look for one, and the first one counts
      assert.ok([TWO, THREE].includes(found));
      assert.deepEqual(looks, [[200, { server: found }], [200, { server: found }]]);
    }
  }
});

test('there was no room in that server', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  const { id } = (await buy(bob, moai))[1];
  await say(zoe, { trade: id, say: 'yes' });
  for (const [who, server] of [[zoe, ONE], [bob, TWO]]) await say(who, { trade: id, say: 'join', server });
  assert.deepEqual([last(hers)[0].here, last(his)[0].here], [false, true]);
  assert.deepEqual(await say(bob, { trade: id, say: 'meet', server: THREE, was: ONE }), [200, { server: THREE }]);
  assert.deepEqual([last(hers)[0].server, last(hers)[0].here, last(his)[0].here], [THREE, false, false]); // now she has to go there too
  for (const who of [zoe, bob]) await say(who, { trade: id, say: 'here', server: THREE });
  assert.deepEqual([last(hers)[0].here, last(his)[0].here], [true, true]);
});

test('two minutes to click Join', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  const { id } = (await buy(bob, moai))[1];
  await say(zoe, { trade: id, say: 'yes' });
  await say(bob, { trade: id, say: 'join', server: TWO });
  const later = (seconds) => env.MARKET.sqlite.exec(`UPDATE trades SET until = until - ${seconds}`);
  later(100);
  const again = await open(env, zoe); // HiveHub starts again on her computer. That gives no more time
  assert.ok(last(again)[0].left <= 20 && last(again)[0].left > 0 && last(again)[0].ready);
  await say(bob, { trade: id, say: 'join', server: TWO }); // and this doesn't either
  assert.deepEqual([last(his)[0].left <= 20, await startJoining(env, [id])], [true, []]);
  later(100); // and now it's too late
  await say(zoe, { trade: id, say: 'join', server: ONE });
  const about = ({ state, joined, ready, left }) => [state, joined, ready, Math.round(left / 5) * 5];
  assert.deepEqual([about(last(hers)[0]), about(last(his)[0])], [['yes', true, false, 120], ['yes', false, true, 120]]); // so he has to click it again
  assert.deepEqual(await say(bob, { trade: id, say: 'join', server: TWO }), [200, { server: ONE }]);
  assert.deepEqual(await say(bob, { trade: id, say: 'join', server: TWO }), [200, { server: ONE }]); // twice is once
});

test('the two minutes only start when both are there', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const hers = await open(env, zoe);
  const { id } = (await buy(bob, moai))[1];
  await say(zoe, { trade: id, say: 'yes' });
  assert.deepEqual([last(hers)[0].state, last(hers)[0].left, last(hers)[0].online], ['yes', null, false]);
  const his = await open(env, bob);
  assert.deepEqual([his, hers].map((line) => [last(line)[0].online, last(line)[0].left > 110]), [[true, true], [true, true]]);
  env.MARKET.sqlite.exec('UPDATE trades SET until = until - 500');
  await close(env, his);
  assert.ok(last(await open(env, bob))[0].left < 0); // and not again every time that he opens HiveHub
});

test('one trade at a time', async () => {
  const { env, zoe, bob, eve, moai, scarf, buy, say } = await market();
  const [hers, his, eves] = [await open(env, zoe), await open(env, bob), await open(env, eve)];
  const [first, second] = [(await buy(bob, moai))[1].id, (await buy(eve, scarf))[1].id];
  for (const trade of [first, second]) await say(zoe, { trade, say: 'yes' });
  const about = (line) => last(line).map(({ id, state, joined, ready, left }) => [id, state, joined, ready, left !== null]);
  for (const trade of [first, second]) await say(zoe, { trade, say: 'join', server: ONE }); // she goes with who is first
  assert.deepEqual(about(hers), [[first, 'yes', true, false, true], [second, 'yes', true, false, true]]);
  await say(bob, { trade: first, say: 'join', server: TWO });
  assert.deepEqual(about(hers), [[first, 'meeting', true, true, true], [second, 'yes', false, false, false]]);
  assert.deepEqual(about(eves), [[second, 'yes', false, false, false]]); // she has to wait
  await close(env, eves);
  const again = await open(env, eve);
  assert.deepEqual(about(again), [[second, 'yes', false, false, false]]);
  await say(bob, { trade: first, say: 'done' });
  assert.deepEqual(about(again), [[second, 'yes', false, false, true]]); // and now it's her turn
  assert.deepEqual(about(hers), [[first, 'done', false, false, false], [second, 'yes', false, false, true]]);
  assert.deepEqual(['server', 'until', 'seller_at', 'buyer_at'].map((name) => env.MARKET.rows('trades')[0][name]), [null, null, null, null]); // nobody has to know that anymore

  for (const [ago, starts] of [[100, false], [1000, true]]) { // when nobody says that it's done, the next one doesn't wait forever
    env.MARKET.sqlite.exec(`UPDATE trades SET until = NULL WHERE id = ${second}; UPDATE trades SET state = 'meeting', changed = ${now() - ago} WHERE id = ${first}`);
    await env.board.tell([99, 4815, 66]);
    assert.deepEqual(about(again), [[second, 'yes', false, false, starts]]);
  }
  assert.equal(last(his)[0].state, 'meeting');
});

test('an app that does not know Join', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  const { id } = (await buy(bob, moai))[1];
  await say(zoe, { trade: id, say: 'yes' });
  assert.deepEqual(await say(bob, { trade: id, say: 'meet', server: ONE }), [200, { server: ONE }]);
  assert.deepEqual([last(hers)[0].state, last(hers)[0].joined, last(his)[0].joined], ['meeting', false, false]); // so nobody goes there by itself
  assert.deepEqual(await say(zoe, { trade: id, say: 'join', server: TWO }), [200, { server: ONE }]);
  assert.deepEqual(await say(zoe, { trade: id, say: 'meet', server: TWO }), [200, { server: ONE }]); // he was faster, so she goes there
});

test('something new never comes before something old', async () => {
  const { env, zoe, bob, moai, buy, say } = await market();
  const his = await open(env, bob);
  const { id } = (await buy(bob, moai))[1];
  const looks = env.MARKET.prepare.bind(env.MARKET);
  let slow = true;
  env.MARKET.prepare = (words) => {
    const one = looks(words);
    if (!/AS seller_rep/.test(words) || !slow) return one;
    slow = false; // only the first look takes a while
    const bind = one.bind.bind(one);
    one.bind = (...values) => {
      const bound = bind(...values);
      const all = bound.all.bind(bound);
      bound.all = async () => {
        const found = await all();
        await new Promise((then) => setTimeout(then, 30));
        return found;
      };
      return bound;
    };
    return one;
  };
  const before = env.board.tell([99]);
  await Promise.all([before, say(zoe, { trade: id, say: 'yes' })]);
  assert.deepEqual(his.heard.slice(-2).map(({ trades }) => trades[0].state), ['asked', 'yes']);
  env.MARKET.prepare = () => assert.fail('the database has a problem');
  await assert.rejects(env.board.tell([99]));
  env.MARKET.prepare = looks;
  await env.board.tell([99]); // the next one just works
  assert.equal(last(his)[0].state, 'yes');
});

test('selling what somebody wants', async () => {
  const { env, zoe, bob, eve, say } = await market();
  const want = async (key, what) => (await ask(env, 'POST /market', { key, body: { buying: true, amount: 1, signs: 5, wants: [], ...what } }))[1].id;
  const [scarf, moai] = [await want(bob, { item: 'Warm Scarf' }), await want(bob, { item: 'Moai', amount: 3 })];
  const [good, warm] = [await want(eve, { item: 'Warm Scarf', about: { Potential: '2/5' } }), await want(eve, { item: 'Warm Scarf', about: { Modifiers: ['+27% Energy'] } })];
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  const answer = (key, offer, more) => say(key, { offer, amount: 1, signs: 5, wants: [], ...more });
  for (const better of [good, warm]) assert.deepEqual(await answer(zoe, better, { bee: [4, 7] }), [409, { error: 'too few stars' }]);
  assert.equal((await answer(zoe, scarf, { bee: [4, 7], gives: { signs: 1, wants: [] } }))[0], 400); // that is only for a buyer
  for (const bee of [undefined, [1, 1], 'x']) assert.deepEqual(await answer(zoe, scarf, { bee }), [409, { error: 'not yours' }]);
  assert.deepEqual(await answer(eve, moai, { amount: 3 }), [409, { error: 'not yours' }]); // she doesn't have any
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
  assert.deepEqual([last(hers)[0].state, (await ask(env, 'GET /market'))[1].wanted.map((one) => one.id)], ['done', [warm, good, moai]]);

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

/** The same market, and a quick way to sell something there and to say that it's done. */
async function practice() {
  const all = await market({ TESTING: 'yes' });
  const { env, zoe, buy, say } = all;
  await ask(env, 'PUT /mine', { key: zoe, body: { ...MINE, hive: [SCARF, ...THEIRS.hive], book: { Moai: 40, 'Red X': 9 } } });
  const sell = async (what) => (await ask(env, 'POST /market', { key: zoe, body: { item: 'Moai', amount: 1, signs: 0, wants: [], ...what } }))[1].id;
  const done = async (key, offer, more) => {
    const { id } = (await buy(key, offer, more))[1];
    await say(zoe, { trade: id, say: 'yes' });
    await say(zoe, { trade: id, say: 'meet', server: ONE });
    assert.equal((await say(key, { trade: id, say: 'done' }))[0], 200);
  };
  const sold = async (item) => (await ask(env, `GET /prices?item=${encodeURIComponent(item)}`))[1].sold.map(([age, ...rest]) => (assert.ok(age >= 0 && age < 3), rest));
  const worth = () => Object.fromEntries(env.MARKET.rows('worth').map(({ item, signs }) => [item, Math.round(signs * 100) / 100]));
  return { ...all, sell, done, sold, worth };
}

test('what you sold and bought', async () => {
  const { env, zoe, bob, eve, moai, scarf, buy, say, sell, done } = await practice();
  const mine = async (key) => (await ask(env, 'GET /account', { key }))[1];
  assert.deepEqual(await mine(bob), { since: env.USERDATA.rows('people').find((one) => one.id === 99).since, trades: [] });
  await done(bob, scarf, { gives: { signs: 3, wants: [['Kazoo', 1, [1, 1]]] } });
  await done(bob, moai);
  await buy(bob, await sell({ signs: 9 })); // that isn't done
  await say(zoe, { trade: (await buy(eve, await sell({ signs: 8 })))[1].id, say: 'no' });
  await done(zoe, await sell({ signs: 7 })); // with herself, to try it
  env.MARKET.sqlite.exec(`UPDATE trades SET changed = id * 100 WHERE state = 'done'`);

  const about = { Potential: '1/5', Modifiers: ['+26% Energy'], Waxes: 0, WaxKinds: [] };
  const [first, second] = [{ id: 1, at: 100, item: 'Warm Scarf', about, amount: 1, signs: 3, wants: [['Kazoo', 1, BAD]] }, { id: 2, at: 200, item: 'Moai', about: null, amount: 1, signs: 5, wants: [] }];
  const [to_bob, from_zoe] = [{ me: 'seller', other: 99, name: 'Bob', username: 'bob' }, { me: 'buyer', other: 4815, name: 'Zoë', username: 'zoe_bees' }];
  assert.deepEqual((await mine(bob)).trades, [{ ...second, ...from_zoe }, { ...first, ...from_zoe }]); // the newest first
  const hers = (await mine(zoe)).trades;
  assert.deepEqual(hers.slice(1), [{ ...second, ...to_bob }, { ...first, ...to_bob }]);
  assert.deepEqual([hers[0].me, hers[0].other, hers[0].signs, hers.length], ['seller', 4815, 7, 3]); // it's there only once
  assert.deepEqual((await mine(eve)).trades, []);
  assert.equal((await ask(env, 'GET /account'))[0], 401);
  const plan = env.MARKET.sqlite.prepare(`EXPLAIN QUERY PLAN SELECT * FROM trades WHERE (seller = 1 OR buyer = 1) AND state = 'done' ORDER BY changed DESC, id DESC LIMIT 200`).all();
  assert.match(plan.map((one) => one.detail).join(), /trades_of_seller \(seller=\?\).*trades_of_buyer \(buyer=\?\)/); // it doesn't have to go over all trades
});

test('what something sold for', async () => {
  const { env, zoe, bob, moai, scarf, buy, say, sell, done, sold } = await practice();
  assert.deepEqual(await sold('Moai'), []);
  await done(bob, moai);
  await buy(bob, await sell({ signs: 9 })); // nobody said that this one is done
  await done(bob, await sell({ signs: 1, wants: [['Leo Star Sign', 2]], amount: 2 })); // those are Star Signs too
  await done(bob, await sell({ signs: 30 }), { gives: { signs: 20, wants: [] } }); // what he really paid
  await done(zoe, await sell({ signs: 7 }));
  assert.deepEqual(await sold('Moai'), [[1, 0, 5, 5, []], [2, 0, 3, 1, [['Leo Star Sign', 2]]], [1, 0, 20, 20, []], [1, 0, 7, 7, []]]);
  env.TESTING = undefined; // and later it doesn't count when you buy from yourself
  assert.deepEqual((await sold('Moai')).at(-1), [1, 0, 20, 20, []]);
  await done(bob, scarf, { gives: { signs: 4, wants: [] } });
  assert.deepEqual(await sold('Warm Scarf'), [[1, 1, 4, 4, []]]);
  env.MARKET.sqlite.exec(`UPDATE trades SET changed = ${now() - 5 * DAY} WHERE item = 'Warm Scarf'`);
  const { trades } = (await open(env, zoe)).heard[0]; // she only opens HiveHub days later
  await say(zoe, { trade: trades.find((one) => one.item === 'Warm Scarf').id, say: 'seen' });
  assert.equal(Math.round((await ask(env, 'GET /prices?item=Warm%20Scarf'))[1].sold[0][0] / DAY), 5); // it was done before that
  for (const wrong of ['', '?item=', '?item=Something', '?item=constructor']) assert.equal((await ask(env, `GET /prices${wrong}`))[0], 400);
  const plan = env.MARKET.sqlite.prepare(`EXPLAIN QUERY PLAN SELECT changed FROM trades WHERE item = 'Moai' AND state = 'done' AND (seller <> buyer OR 0) ORDER BY id DESC LIMIT 500`).all();
  assert.match(plan.map((one) => one.detail).join(), /^SEARCH trades USING INDEX trades_done \(item=\?\)$/); // it doesn't have to go over all trades
});

test('what the items in a price are worth', async (t) => {
  const { env, bob, zoe, moai, sell, done, sold, worth } = await practice();
  await done(bob, await sell({ item: 'Red X', signs: 2, wants: [['Kazoo', 1, { Potential: '4/5' }]] })); // nobody knows what a Kazoo is worth
  assert.deepEqual([await sold('Red X'), worth()], [[], {}]);
  const unknown = async (item) => (await ask(env, `GET /prices?item=${encodeURIComponent(item)}`))[1].unknown;
  assert.deepEqual([await unknown('Red X'), await unknown('Moai')], [['Kazoo'], []]);
  await done(bob, await sell({ item: 'Kazoo', bee: [1, 1], signs: 3 })); // now they do, of one with 1 star
  assert.deepEqual([await sold('Red X'), worth()], [[[1, 0, 5, 2, [['Kazoo', 1]]]], { Kazoo: 3, 'Kazoo 1': 3 }]);
  assert.deepEqual(await unknown('Red X'), []);
  await done(bob, await sell({ item: 'Kazoo', bee: [2, 1], signs: 11 }));
  assert.deepEqual(worth(), { Kazoo: 7, 'Kazoo 1': 3, 'Kazoo 4': 11 });
  assert.deepEqual(await sold('Red X'), [[1, 0, 13, 2, [['Kazoo', 1]]]]); // and with 4 stars it's worth more
  await done(bob, await sell({ item: 'Red X', signs: 1, wants: [['Kazoo', 1]] }), { bees: [[1, 1]] });
  assert.deepEqual((await sold('Red X')).at(-1), [1, 0, 4, 1, [['Kazoo', 1]]]);
  assert.equal(worth()['Red X'], 4); // it only counts what was known when they traded

  await done(bob, moai, { gives: { signs: 6, wants: [] } });
  await ask(env, 'PUT /mine', { key: bob, body: { ...THEIRS, book: { ...THEIRS.book, 'Red X': 5, Moai: 5 } } });
  await done(bob, await sell({ item: 'Kazoo', bee: [3, 1], signs: 1, wants: [['Red X', 2], ['Moai', 1]] }));
  assert.deepEqual((await sold('Kazoo')).at(-1), [1, 4, 15, 1, [['Red X', 2], ['Moai', 1]]]); // 1 + 2 x 4 + 6
  const before = await sold('Kazoo');
  for (const signs of [50, 50, 50]) await done(bob, await sell({ signs }), { gives: { signs: 30, wants: [] } });
  assert.deepEqual([worth().Moai, await sold('Kazoo')], [24, before]); // what they paid then doesn't change by that
  for (let i = 0; i < 9; i++) await done(bob, await sell({ signs: 4 }));
  assert.ok(worth().Moai > 4 && worth().Moai < 8); // the newest ones say the most

  env.TESTING = undefined;
  env.MARKET.sqlite.exec('DELETE FROM worth');
  const his = await sell({ signs: 8 });
  env.TESTING = 'yes';
  const { id } = (await ask(env, 'POST /trades', { key: zoe, body: { offer: his, amount: 1, signs: 8, wants: [] } }))[1];
  for (const what of ['yes', 'meet']) await ask(env, 'POST /trades', { key: zoe, body: { trade: id, say: what, server: ONE } });
  env.TESTING = undefined;
  await ask(env, 'POST /trades', { key: zoe, body: { trade: id, say: 'done' } });
  assert.deepEqual(worth(), {}); // a trade with yourself says nothing
  t.mock.method(console, 'error', () => {});
  env.MARKET.sqlite.exec('DROP TABLE worth');
  await done(bob, await sell({ signs: 5 })); // and a problem with this never stops a trade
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

test('you can only buy it when you have what they ask', async () => {
  const { env, bob, moai, scarf, buy } = await market();
  const NO = [409, { error: 'not yours' }];
  const has = async (more) => ask(env, 'PUT /mine', { key: bob, body: { ...THEIRS, ...more } });
  for (const bees of [[[1, 1], [2, 1]], [[2, 1], [2, 1]], [[2, 1], [4, 1]]]) assert.deepEqual(await buy(bob, scarf, { bees }), NO); // not good enough, twice the same, and not there
  for (const bees of [[], [1], 'x', [[1, 'x']]]) assert.equal((await buy(bob, scarf, { bees }))[0], bees.length ? 400 : 200, JSON.stringify(bees));
  await ask(env, 'POST /trades', { key: bob, body: { trade: 1, say: 'stop' } });
  await has({ book: { 'Leo Star Sign': 3, 'Aries Star Sign': 1, Moai: 9 } });
  assert.deepEqual([await buy(bob, moai), await buy(bob, scarf)], [NO, NO]); // 5 Star Signs, and he has 4
  await has({ book: { 'Leo Star Sign': 3, 'Aries Star Sign': 2 }, hive: [] });
  assert.deepEqual([await buy(bob, scarf), (await buy(bob, moai))[0]], [NO, 200]);
  const nothing = await logIn(env, { sub: '55', name: 'New', preferred_username: 'new' }); // never collected anything
  assert.deepEqual(await buy(nothing, moai), NO);
});

test('an offer to the seller', async () => {
  const { env, zoe, bob, eve, scarf, buy, say } = await market();
  const [hers, his] = [await open(env, zoe), await open(env, bob)];
  const offer = (signs, ...wants) => buy(bob, scarf, { gives: { signs, wants } });
  for (const [signs, ...wants] of [[0], [-1], [1, ['Kazoo', 1, { Potential: '4/5' }]], [1, ['x', 1]]]) assert.equal((await offer(signs, ...wants))[0], 400);
  for (const [signs, ...wants] of [[101], [0, ['Moai', 1]], [1, ['Kazoo', 1, [1, 2]]]]) assert.deepEqual(await offer(signs, ...wants), [409, { error: 'not yours' }]);
  assert.deepEqual(await buy(bob, scarf, { signs: 4, gives: { signs: 3, wants: [] } }), [409, { error: 'changed' }]); // it's about what he saw

  const [status, { id }] = await offer(3, ['Kazoo', 1, [1, 1]]);
  assert.equal(status, 200);
  const only = ({ me, state, offered, signs, wants, offer: about }) => [me, state, offered, signs, wants, about];
  assert.deepEqual(only(last(hers)[0]), ['seller', 'asked', true, 3, [['Kazoo', 1, BAD]], scarf]);
  assert.deepEqual(only(last(his)[0]), ['buyer', 'asked', true, 3, [['Kazoo', 1, BAD]], scarf]);
  const listing = (await ask(env, 'GET /market'))[1].offers.find((one) => one.id === scarf);
  assert.deepEqual([last(hers)[0].asks, listing.wants.length], [{ signs: 5, wants: listing.wants }, 2]); // so that she sees what it was
  assert.equal((await offer(4))[1].id, id); // first she has to say something
  assert.deepEqual((await ask(env, 'GET /market'))[1].offers.find((one) => one.id === scarf).signs, 5); // that stays the price for everybody

  const SAID_NO = [409, { error: 'said no' }];
  await say(zoe, { trade: id, say: 'no' });
  assert.deepEqual(await offer(3, ['Kazoo', 1, [1, 1]]), SAID_NO);
  for (const signs of [4, 5]) await say(zoe, { trade: (await offer(signs))[1].id, say: 'no' }); // something else is fine
  assert.deepEqual(await offer(6), SAID_NO); // but not all day long
  assert.equal((await buy(bob, scarf))[0], 200); // and he can still pay what she asks
  assert.equal((await buy(eve, scarf, { gives: { signs: 6, wants: [] } }))[0], 200);
  const { id: hers_now } = last(hers).at(-1);
  await say(zoe, { trade: hers_now, say: 'yes' });
  await say(eve, { trade: hers_now, say: 'meet', server: ONE });
  await say(eve, { trade: hers_now, say: 'done' });
  assert.deepEqual([last(his).map((one) => one.state).at(-1), (await ask(env, 'GET /market'))[1].offers.map((one) => one.item)], ['gone', ['Moai']]);
  assert.equal(last(his).at(-1).asks, null); // that isn't there anymore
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
  for (const [who, what] of [[bob, 'yes'], [bob, 'no'], [bob, 'done'], [zoe, 'done'], [zoe, 'stop'], [bob, 'meet'], [bob, 'join'], [zoe, 'join'], [bob, 'here'], [eve, 'yes'], [eve, 'no'], [eve, 'stop'], [eve, 'meet'], [eve, 'join']]) {
    assert.deepEqual(await say(who, { trade: id, say: what, server: ONE }), GONE, what);
  }
  await say(zoe, { trade: id, say: 'yes' });
  for (const [who, what] of [[zoe, 'yes'], [zoe, 'no'], [zoe, 'done'], [zoe, 'here'], [eve, 'meet'], [eve, 'stop'], [eve, 'join']]) {
    assert.deepEqual(await say(who, { trade: id, say: what, server: ONE }), GONE, what);
  }
  await say(bob, { trade: id, say: 'meet', server: ONE });
  assert.deepEqual(await say(eve, { trade: id, say: 'done' }), GONE);
  for (const what of ['meet', 'here', 'join']) assert.deepEqual(await say(eve, { trade: id, say: what, server: TWO, was: ONE }), GONE);
  for (const body of [{}, [], { offer: '1' }, { trade: id }, { trade: id, say: 'toString' }, { trade: `${id}`, say: 'yes' }, { trade: `${id}`, say: 'join' }, { trade: id, say: 'meet' }, { trade: id, say: 'here' }, { trade: id, say: 'meet', server: 'x' }, { trade: id, say: 'meet', server: `${ONE}&launchData=x` }]) {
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
