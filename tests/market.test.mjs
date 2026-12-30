/* The Market on Cloudflare: only what you have, for a price of Star Signs and items, and nothing that somebody made up. */
import assert from 'node:assert/strict';
import test from 'node:test';
import { bonusOf } from '../worker/market.js';
import { DAY, ask, logIn, now, once_a_day, place } from './cloudflare.mjs';

const SCARF = {
  Column: 4, Row: 7, Bee: 'Rad', Level: 16, Beequip: 'Warm Scarf', BeequipLevel: 5, BeequipColor: 'Any', Potential: '1/5', OnlyFor: ['Rad'],
  Modifiers: ['+29% Convert Amount (28+1)', '+26% Energy', '[Hive Bonus] +1.5% Red Field Capacity'], Waxes: 1, WaxKinds: ['Soft Wax'],
}; // prettier-ignore
const KAZOO = { Column: 1, Row: 1, Bee: 'Honey', Level: 9, Beequip: 'Kazoo', Potential: '3/5', Modifiers: ['+Ability: Melody'], Waxes: 0, WaxKinds: [] };
const BOOK = { Moai: 3, 'Leo Star Sign': 1, 'Cub Buddy Voucher': 2 };
const mine = (more = {}) => ({ age: 0, hive: [SCARF, KAZOO], book: BOOK, stack: null, ...more });
const OTHER = { sub: '99', name: 'Bob', preferred_username: 'bob' };

/** Somebody who is logged in and collected this. */
async function somebody(env, who, things = mine()) {
  const key = await logIn(env, who);
  assert.equal((await ask(env, 'PUT /mine', { key, body: things }))[0], 200);
  return key;
}
const price = (signs, ...wants) => ({ signs, wants });
const sell = async (env, key, what) => ask(env, 'POST /market', { key, body: { amount: 1, ...price(2), ...what } });
const offers = async (env) => (await ask(env, 'GET /market'))[1].offers;

test('everybody sees what somebody sells', async () => {
  const env = place();
  assert.deepEqual(await ask(env, 'GET /market'), [200, { version: 1, online: [], offers: [], wanted: [] }]);
  const key = await somebody(env);
  const [status, { id }] = await sell(env, key, { item: 'Moai', amount: 2, ...price(3, ['Kazoo', 1], ['Aries Star Sign', 2]) });
  assert.equal(status, 200);
  const [found] = await offers(env);
  assert.ok(found.age >= 0 && found.age < 3);
  delete found.age;
  assert.deepEqual(found, {
    id, item: 'Moai', about: null, amount: 2, signs: 3, wants: [['Kazoo', 1], ['Aries Star Sign', 2]], seller: 4815, name: 'Zoë', username: 'zoe_bees', rep: 0,
  }); // prettier-ignore
});

test('a beequip with what is on it', async () => {
  const env = place();
  const key = await somebody(env);
  assert.equal((await sell(env, key, { item: 'Warm Scarf', bee: [4, 7] }))[0], 200);
  const [found] = await offers(env);
  assert.deepEqual(found.about, { Potential: '1/5', Modifiers: SCARF.Modifiers, Waxes: 1, WaxKinds: ['Soft Wax'] });
  assert.deepEqual(await sell(env, key, { item: 'Warm Scarf', bee: [4, 7] }), [409, { error: 'gone' }]); // only once
  for (const bee of [undefined, [1, 1], [4, 8], 'x']) {
    assert.deepEqual(await sell(env, key, { item: 'Warm Scarf', bee }), [409, { error: 'gone' }]);
  }
});

test('an app that has the newest offers does not get them again', async () => {
  const env = place();
  const key = await somebody(env);
  const { version } = (await ask(env, 'GET /market'))[1];
  assert.deepEqual(await ask(env, `GET /market?version=${version}`), [200, { version, online: [] }]);
  const [, { id }] = await sell(env, key, { item: 'Moai' });
  const [, newer] = await ask(env, `GET /market?version=${version}`);
  assert.ok(newer.version > version && newer.offers.length === 1);
  await ask(env, `DELETE /market?id=${id}`, { key });
  const [, empty] = await ask(env, `GET /market?version=${newer.version}`);
  assert.ok(empty.version > newer.version && empty.offers.length === 0);
});

test('you can only sell what you have', async () => {
  const env = place();
  const key = await somebody(env);
  for (const [item, amount, status] of [['Moai', 4, 409], ['Moai', 2, 200], ['Moai', 2, 409], ['Moai', 1, 200], ['Moai', 1, 409], ['Red X', 1, 409], ['Leo Star Sign', 1, 200]]) {
    assert.equal((await sell(env, key, { item, amount }))[0], status, `${amount} ${item}`);
  }
  const empty = await logIn(env, OTHER); // never collected anything
  assert.deepEqual(await sell(env, empty, { item: 'Moai' }), [409, { error: 'gone' }]);
  assert.deepEqual(await sell(env, empty, { item: 'Kazoo', bee: [1, 1] }), [409, { error: 'gone' }]);
  assert.equal((await ask(env, 'POST /market', { body: { item: 'Moai', amount: 1, ...price(1) } }))[0], 401);
});

test('a price is Star Signs, items or both, and nothing else', async () => {
  const env = place();
  const key = await somebody(env);
  const wrong = [
    price(0), price(-1, ['Kazoo', 1]), price(1.5), price('3'), price(10_000), price(undefined, ['Kazoo', 1]), { signs: 1 }, { signs: 1, wants: 'Kazoo' },
    price(1, ['Something', 1]), price(1, ['Kazoo', 0]), price(1, ['Kazoo', 100]), price(1, ['Kazoo']), price(1, 'Kazoo'), price(1, ['Kazoo', 1], ['Kazoo', 1]),
    price(1, ['Kazoo', 1], ['Lei', 1], ['Beret', 1], ['Moai', 1], ['Red X', 1]), { ...price(1), item: '<b>Moai</b>' }, { ...price(1), item: 5 },
    { ...price(1), amount: 0 }, { ...price(1), amount: '1' }, { ...price(1), amount: 1000 }, { ...price(1), item: 'constructor' },
  ]; // prettier-ignore
  for (const one of wrong) assert.deepEqual(await sell(env, key, { item: 'Moai', signs: undefined, wants: undefined, ...one }), [400, { error: 'this is not an offer' }], JSON.stringify(one));
  for (const raw of ['', 'null', '[]', '{']) assert.equal((await ask(env, 'POST /market', { key, raw }))[0], 400);
  assert.equal((await offers(env)).length, 0);
  assert.equal((await sell(env, key, { item: 'Moai', ...price(0, ['Kazoo', 99]) }))[0], 200);
  assert.equal((await sell(env, key, { item: 'Moai', ...price(9999) }))[0], 200);
});

test('another price', async () => {
  const env = place();
  const [key, other] = [await somebody(env), await somebody(env, OTHER)];
  const [, { id }] = await sell(env, key, { item: 'Moai', amount: 2 });
  assert.deepEqual(await sell(env, key, { item: 'Moai', amount: 3, ...price(7, ['Lei', 1]), instead: id }), [200, { id }]);
  const [found] = await offers(env);
  assert.deepEqual([found.id, found.amount, found.signs, found.wants], [id, 3, 7, [['Lei', 1]]]);
  for (const [who, more] of [[key, { amount: 4 }], [other, {}], [key, { item: 'Leo Star Sign' }], [key, { instead: 500 }]]) {
    assert.deepEqual(await sell(env, who, { item: 'Moai', instead: id, ...more }), [409, { error: 'gone' }]);
  }
  assert.equal((await offers(env)).length, 1);
});

test('only you can take it out', async () => {
  const env = place();
  const [key, other] = [await somebody(env), await somebody(env, OTHER)];
  const [, { id }] = await sell(env, key, { item: 'Moai' });
  assert.deepEqual(await ask(env, `DELETE /market?id=${id}`, { key: other }), [200, {}]);
  assert.equal((await ask(env, `DELETE /market?id=${id}`))[0], 401);
  for (const wrong of ['', '?id=', '?id=x', '?id=-1', '?id=1.5']) assert.equal((await ask(env, `DELETE /market${wrong}`, { key }))[0], 400);
  assert.equal((await offers(env)).length, 1);
  await ask(env, `DELETE /market?id=${id}`, { key });
  assert.equal((await offers(env)).length, 0);
});

test('what you do not have anymore goes out by itself', async () => {
  const env = place();
  const [key, other] = [await somebody(env), await somebody(env, OTHER)];
  for (const [item, more] of [['Moai', {}], ['Moai', {}], ['Moai', {}], ['Cub Buddy Voucher', { amount: 2 }], ['Warm Scarf', { bee: [4, 7] }], ['Kazoo', { bee: [1, 1] }]]) {
    assert.equal((await sell(env, key, { item, ...more }))[0], 200);
  }
  await sell(env, other, { item: 'Moai' });
  const left = async (things) => {
    await ask(env, 'PUT /mine', { key, body: mine(things) });
    return (await offers(env)).filter((one) => one.seller === 4815).map((one) => one.item).sort();
  };
  const all = ['Cub Buddy Voucher', 'Kazoo', 'Moai', 'Moai', 'Moai', 'Warm Scarf'];
  assert.deepEqual(await left({}), all);
  assert.deepEqual(await left({ book: null }), all); // it didn't get to the Sticker Book this time
  assert.deepEqual(await left({ hive: [] }), all);
  assert.deepEqual(await left({ hive: [{ ...KAZOO, Column: 3 }, { ...SCARF, Column: 2, Bee: 'Shy' }] }), all); // other bees wear them now
  assert.deepEqual(await left({ book: { ...BOOK, Moai: 1, 'Cub Buddy Voucher': 1 } }), ['Kazoo', 'Moai', 'Warm Scarf']);
  assert.deepEqual(await left({ hive: [KAZOO, { ...SCARF, Potential: '2/5' }] }), ['Kazoo', 'Moai']); // that is another scarf
  assert.equal((await offers(env)).filter((one) => one.seller === 99).length, 1);
});

test('something that you want to buy', async () => {
  const env = place();
  const [key, zoe] = [await logIn(env, OTHER), await somebody(env)]; // he never collected anything, and that isn't needed for this
  const want = (what) => sell(env, key, { buying: true, stars: 0, ...what });
  const [, { id }] = await want({ item: 'Red X', amount: 5, ...price(2, ['Moai', 1]) });
  const [status, { id: scarf }] = await want({ item: 'Warm Scarf', stars: 4 });
  assert.deepEqual([status, (await want({ item: 'Kazoo' }))[0]], [200, 200]);
  const market = async () => (await ask(env, 'GET /market'))[1];
  assert.deepEqual((await market()).offers, []); // so an older app doesn't show it as something that is for sale
  const { age, ...first } = (await market()).wanted.at(-1);
  assert.ok(age < 3);
  assert.deepEqual(first, { id, item: 'Red X', about: null, amount: 5, signs: 2, wants: [['Moai', 1]], seller: 99, name: 'Bob', username: 'bob', rep: 0 });
  assert.deepEqual((await market()).wanted.map((one) => [one.item, one.about]), [['Kazoo', null], ['Warm Scarf', { Potential: '4/5' }], ['Red X', null]]);

  assert.deepEqual(await want({ item: 'Red X' }), [409, { error: 'already' }]); // once is enough
  assert.deepEqual(await want({ item: 'Warm Scarf', stars: 5, ...price(20), instead: scarf }), [200, { id: scarf }]);
  const changed = (await market()).wanted.find((one) => one.id === scarf);
  assert.deepEqual([changed.about, changed.signs], [{ Potential: '5/5' }, 20]);
  assert.deepEqual(await want({ item: 'Red X', instead: scarf }), [409, { error: 'gone' }]);
  assert.deepEqual(await sell(env, zoe, { item: 'Red X', buying: true, instead: id }), [409, { error: 'gone' }]); // that isn't hers
  for (const wrong of [{ stars: 6 }, { stars: undefined }, { stars: '4' }, { amount: 2 }, price(0), { item: 'Something' }]) {
    assert.equal((await want({ item: 'Lei', ...wrong }))[0], 400, JSON.stringify(wrong));
  }

  // She sells a Moai and wants to have more of them. What she collects only says something about the first.
  assert.equal((await sell(env, zoe, { item: 'Moai', amount: 3 }))[0], 200);
  const [, { id: hers }] = await sell(env, zoe, { item: 'Moai', buying: true, amount: 50 });
  assert.deepEqual(await sell(env, zoe, { item: 'Moai', instead: hers }), [409, { error: 'gone' }]);
  await ask(env, 'PUT /mine', { key: zoe, body: mine({ book: { 'Red X': 1 } }) });
  assert.deepEqual([(await market()).offers, (await market()).wanted[0].id], [[], hers]);
  await ask(env, `DELETE /market?id=${hers}`, { key: zoe });
  assert.equal((await market()).wanted.length, 3);
});

test('60 offers is enough for one person', async () => {
  const env = place();
  const key = await somebody(env, {}, mine({ book: { Moai: 100 } }));
  for (let i = 0; i < 60; i++) assert.equal((await sell(env, key, { item: 'Moai' }))[0], 200);
  assert.deepEqual(await sell(env, key, { item: 'Moai' }), [409, { error: 'too many' }]);
  assert.deepEqual(await sell(env, key, { item: 'Moai', buying: true }), [409, { error: 'too many' }]);
});

test('nobody can put their own words in the Market', async () => {
  const env = place();
  const key = await somebody(env, {}, mine({ hive: [{ ...SCARF, Potential: 'call me', WaxKinds: ['Soft Wax', 'x'], Modifiers: ['+26% Energy', '+1% hello'] }] }));
  assert.deepEqual(await sell(env, key, { item: 'Warm Scarf', bee: [4, 7] }), [409, { error: 'unknown' }]);
  await ask(env, 'PUT /mine', { key, body: mine({ hive: [{ ...SCARF, Bee: 'hello', Potential: 'call me', WaxKinds: ['Soft Wax', 'x'], BeequipColor: 'hello' }] }) });
  assert.equal((await sell(env, key, { item: 'Warm Scarf', bee: [4, 7] }))[0], 200);
  assert.deepEqual((await offers(env))[0].about, { Potential: '', Modifiers: SCARF.Modifiers, Waxes: 1, WaxKinds: ['Soft Wax'] });

  assert.equal(bonusOf('Warm Scarf', '+29% ConvertAmount (28+1)'), '+29% Convert Amount (28+1)');
  assert.equal(bonusOf('Toy Drum', '-14% Enengy'), '-14% Energy'); // a misread letter
  assert.equal(bonusOf('Festive Wreath', '[Hive Bonus] +14,000 Capacity'), '[Hive Bonus] +14,000 Capacity');
  assert.equal(bonusOf('Bang Snap', '+Ability: Blue Bomb+'), '+Ability: Blue Bomb+');
  assert.equal(bonusOf('Bang Snap', '+Ability: Blue Bomb'), '+Ability: Blue Bomb');
  for (const text of ['', 'Energy', '+26% Energy and more', '+26% Attack Attack', 5, null, 'x'.repeat(500)]) assert.equal(bonusOf('Toy Drum', text), null);
  assert.equal(bonusOf('Something', '+26% Energy'), null);
});

test('your new name, and two weeks away', async () => {
  const env = place();
  const [key, other] = [await somebody(env), await somebody(env, OTHER)];
  await sell(env, key, { item: 'Moai' });
  await sell(env, other, { item: 'Moai' });
  await logIn(env, { name: 'Zed' });
  assert.deepEqual((await offers(env)).map((one) => one.name), ['Bob', 'Zed']);
  const away = (days) => {
    env.USERDATA.sqlite.exec(`UPDATE logins SET used = ${now() - days * DAY}`);
    env.MARKET.sqlite.exec(`UPDATE sellers SET seen = ${now() - days * DAY}`);
  };
  away(10);
  await once_a_day(env);
  assert.equal((await offers(env)).length, 2);
  away(15);
  await ask(env, 'GET /mine', { key }); // one of them is back
  await once_a_day(env);
  assert.deepEqual((await offers(env)).map((one) => one.name), ['Zed']);
  assert.deepEqual(env.MARKET.rows('sellers').map((one) => one.name), ['Zed']); // and Bob's name is gone too
  assert.equal((await sell(env, await logIn(env, OTHER), { item: 'Moai' }))[0], 200); // until he comes back
});

test('when the Market has a problem, the rest still works', async (t) => {
  t.mock.method(console, 'error', () => {});
  const env = place();
  const works = env.MARKET;
  env.MARKET = { prepare: () => ({ bind: () => ({ all: async () => assert.fail('no database'), run: async () => assert.fail('no database') }), first: async () => assert.fail('no database') }) };
  const key = await somebody(env);
  assert.deepEqual((await ask(env, 'GET /mine?after=9999999999', { key }))[0], 200);
  assert.deepEqual(await ask(env, 'GET /market'), [500, { error: 'something went wrong' }]);
  env.MARKET = works;
  env.MARKET_RATE_LIMIT = { limit: async () => ({ success: false }) };
  assert.equal((await ask(env, 'GET /market'))[0], 200); // without an address nobody is counted
});
