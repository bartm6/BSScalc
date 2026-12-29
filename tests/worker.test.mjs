/* The part of HiveHub that runs on Cloudflare, with a real SQLite database in the memory in place of the one there, and a pretend Roblox. */
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import worker from '../worker/index.js';

const TABLES = new URL('../migrations/userdata/', import.meta.url);
const ROBLOX = 'https://roblox.test/oauth/';
const DAY = 24 * 3600;
const now = () => Math.floor(Date.now() / 1000);

class Statement {
  constructor(statement, values = []) {
    Object.assign(this, { statement, values });
  }
  bind(...values) {
    return new Statement(this.statement, values);
  }
  async first() {
    return this.statement.get(...this.values) ?? null;
  }
  async run() {
    return { meta: { changes: Number(this.statement.run(...this.values).changes) } };
  }
}
class Database {
  sqlite = new DatabaseSync(':memory:');
  constructor() {
    this.sqlite.exec('PRAGMA foreign_keys = ON');
    for (const name of readdirSync(TABLES).sort()) this.sqlite.exec(readFileSync(new URL(name, TABLES), 'utf8'));
  }
  prepare(words) {
    return new Statement(this.sqlite.prepare(words));
  }
  async batch(statements) {
    for (const one of statements) await one.run();
  }
  rows(table) {
    return this.sqlite.prepare(`SELECT * FROM ${table}`).all().map((row) => ({ ...row }));
  }
}

const pair = () => crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
const real = await pair();
const own = /KEY = (\{[^}]+\})/.exec(readFileSync(new URL('../worker/roblox.js', import.meta.url), 'utf8'))[1];
const roblox = { keys: [{ ...(await crypto.subtle.exportKey('jwk', real.publicKey)), kid: 'the-key', alg: 'ES256', use: 'sig' }], works: true, asked: [] };
globalThis.fetch = async (address) => {
  roblox.asked.push(String(address));
  if (roblox.works === null) throw new TypeError('no internet');
  if (!roblox.works) return new Response('Not now', { status: 503 });
  if (address === `${ROBLOX}v1/certs`) return Response.json({ keys: roblox.keys });
  if (address === 'https://users.roblox.com/v1/users/4815') return Response.json({ id: 4815, name: 'zoe_bees', displayName: 'Zoë' });
  return new Response('', { status: 404 });
};

const packed = (raw) => Buffer.from(raw).toString('base64url');
/** What Roblox says about somebody, with its signature under it. */
async function letter(different = {}, { by = real, head = {} } = {}) {
  const said = { sub: '4815', name: 'Zoë', preferred_username: 'zoe_bees', iss: ROBLOX, aud: '4006148853030684007', iat: now(), exp: now() + 600, ...different };
  const words = [{ alg: 'ES256', kid: 'the-key', typ: 'JWT', ...head }, said].map((one) => packed(JSON.stringify(one))).join('.');
  return `${words}.${packed(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, by.privateKey, Buffer.from(words)))}`;
}

const place = (more = {}) => ({ ROBLOX, USERDATA: new Database(), ...more });
async function ask(env, way, { key, body, raw } = {}) {
  const [method, path] = way.split(' ');
  const text = raw ?? (body === undefined ? undefined : JSON.stringify(body));
  const headers = { ...(key && { Authorization: `Bearer ${key}` }), ...(text !== undefined && { 'Content-Length': String(Buffer.byteLength(text)) }) };
  const answer = await worker.fetch(new Request(`https://hivehub.test${path}`, { method, headers, body: text }), env);
  assert.equal(answer.headers.get('Cache-Control'), 'no-store');
  return [answer.status, await answer.json()];
}
async function logIn(env, different) {
  const [status, { key }] = await ask(env, 'POST /login', { body: { token: await letter(different) } });
  assert.equal(status, 200);
  assert.match(key, /^[0-9a-f]{64}$/);
  return key;
}
const HIVE = [{ Column: 1, Row: 1, Bee: 'Spicy', Level: 16, Beequip: 'Beret' }];
const found = (age, book = { Bee: 2 }) => ({ age, hive: HIVE, book, stack: { Bee: true } });

test('without the keys of Roblox it still knows the one from before', async () => {
  const kid = /kid: '([^']+)'/.exec(own)[1];
  for (const works of [null, false]) {
    roblox.works = works;
    const env = place();
    // only Roblox can sign with that one, so it gets as far as the signature
    assert.deepEqual(await ask(env, 'POST /login', { body: { token: await letter({}, { head: { kid } }) } }), [403, { error: 'signature' }]);
    assert.deepEqual(await ask(env, 'POST /login', { body: { token: await letter() } }), [500, { error: 'something went wrong' }]);
  }
  roblox.works = true;
});

test('logging in makes a person with a key of their own', async () => {
  const env = place();
  const first = await logIn(env);
  const [{ since, ...person }] = env.USERDATA.rows('people');
  assert.deepEqual(person, { id: 4815, username: 'zoe_bees', name: 'Zoë', collected: null, mine: null });
  assert.ok(Math.abs(since - now()) < 3);

  const second = await logIn(env, { name: 'Another name' }); // on another computer
  assert.notEqual(first, second);
  assert.equal(env.USERDATA.rows('people').length, 1);
  assert.deepEqual([env.USERDATA.rows('people')[0].name, env.USERDATA.rows('people')[0].since], ['Another name', since]);
  const logins = env.USERDATA.rows('logins');
  assert.equal(logins.length, 2);
  for (const key of [first, second]) assert.ok(!JSON.stringify(logins).includes(key), 'nobody can log in with what is in the table');
  for (const key of [first, second]) assert.deepEqual(await ask(env, 'GET /mine', { key }), [200, { collected: 0 }]);
});

test('nobody can say that they are somebody else', async () => {
  const env = place();
  const other = await pair();
  const good = await letter();
  const [head, , signature] = good.split('.');
  const forged = `${head}.${packed(JSON.stringify({ sub: '1', iss: ROBLOX, aud: '4006148853030684007', exp: now() + 600 }))}.${signature}`;
  for (const [token, why] of [
    [await letter({}, { by: other }), 'signature'],
    [forged, 'signature'],
    [`${head}..${signature}`, 'form'],
    [await letter({}, { head: { alg: 'none' } }), 'form'],
    [await letter({}, { head: { kid: 'another' } }), 'key'],
    [await letter({ iss: 'https://example.com/' }), 'sender'],
    [await letter({ aud: '123' }), 'not for HiveHub'],
    [await letter({ exp: now() - 5 }), 'too old'],
    [await letter({ exp: undefined }), 'too old'],
    [await letter({ sub: 'me' }), 'number'],
    ['hello', 'form'],
    [undefined, 'form'],
    [5, 'form'],
  ]) {
    assert.deepEqual(await ask(env, 'POST /login', { body: { token } }), [403, { error: why }]);
  }
  for (const raw of ['', 'null', '{', '[]', '"text"']) assert.equal((await ask(env, 'POST /login', { raw }))[0], 403);
  assert.deepEqual([env.USERDATA.rows('people'), env.USERDATA.rows('logins')], [[], []]);
  assert.equal(await logIn(env, { aud: ['123', '4006148853030684007'] }).then((key) => key.length), 64);
});

test('the names come from your page when they are not in the letter', async () => {
  const env = place();
  await logIn(env, { name: undefined, preferred_username: undefined });
  assert.deepEqual([env.USERDATA.rows('people')[0].username, env.USERDATA.rows('people')[0].name], ['zoe_bees', 'Zoë']);
});

test('what you collected is there on your other computer', async () => {
  const env = place();
  const [one, two] = [await logIn(env), await logIn(env)];
  const [status, { collected, ...rest }] = await ask(env, 'PUT /mine', { key: one, body: found(120) });
  assert.deepEqual([status, rest], [200, {}]);
  assert.ok(Math.abs(now() - 120 - collected) < 3);

  const mine = { hive: HIVE, book: { Bee: 2 }, stack: { Bee: true } };
  assert.deepEqual(await ask(env, 'GET /mine', { key: two }), [200, { collected, mine }]);
  assert.deepEqual(await ask(env, 'GET /mine?after=5', { key: two }), [200, { collected, mine }]);
  assert.deepEqual(await ask(env, `GET /mine?after=${collected}`, { key: two }), [200, { collected }]); // it has that already
});

test('the newest counts, also when another computer sends something old later', async () => {
  const env = place();
  const [one, two] = [await logIn(env), await logIn(env)];
  const [, { collected }] = await ask(env, 'PUT /mine', { key: one, body: found(60, { Bee: 3 }) });
  const [status, back] = await ask(env, 'PUT /mine', { key: two, body: found(5000, { Bee: 1 }) });
  assert.deepEqual([status, back.collected, back.mine.book], [200, collected, { Bee: 3 }]); // so it gets the newest
  const [, newer] = await ask(env, 'PUT /mine', { key: two, body: found(0, { Bee: 4 }) });
  assert.ok(newer.collected > collected && !('mine' in newer));
  assert.equal(JSON.parse(env.USERDATA.rows('people')[0].mine).book.Bee, 4);
  assert.ok((await ask(env, 'PUT /mine', { key: two, body: found(-99999) }))[1].collected <= now()); // never from the future
});

test('you only see and change your own things', async () => {
  const env = place();
  const [me, other] = [await logIn(env), await logIn(env, { sub: '99', name: 'B', preferred_username: 'b' })];
  await ask(env, 'PUT /mine', { key: me, body: found(0) });
  assert.deepEqual(await ask(env, 'GET /mine', { key: other }), [200, { collected: 0 }]);
  for (const key of [undefined, 'x', 'f'.repeat(64), `${me}0`, me.toUpperCase()]) {
    for (const [way, body] of [['GET /mine', undefined], ['PUT /mine', found(0)]]) {
      assert.deepEqual(await ask(env, way, { key, body }), [401, { error: 'log in again' }]);
    }
  }
});

test('only something that looks like a hive is kept', async () => {
  const env = place();
  const key = await logIn(env);
  const right = found(0);
  for (const body of [
    {}, [], { ...right, age: 'now' }, { ...right, age: undefined }, { ...right, hive: {} }, { ...right, hive: undefined }, { ...right, hive: ['bee'] },
    { ...right, hive: [null] }, { ...right, hive: [[]] }, { ...right, hive: Array(51).fill({}) }, { ...right, book: 5 }, { ...right, stack: [] }, { ...right, book: undefined },
  ]) {
    assert.deepEqual(await ask(env, 'PUT /mine', { key, body }), [400, { error: 'this is not a hive' }]);
  }
  for (const raw of ['', '{', 'null', JSON.stringify({ ...right, book: { a: 'x'.repeat(200_000) } })]) {
    assert.equal((await ask(env, 'PUT /mine', { key, raw }))[0], 400);
  }
  assert.equal(env.USERDATA.rows('people')[0].mine, null);
  await ask(env, 'PUT /mine', { key, body: { ...right, hive: [], book: null, stack: null, extra: 'something' } });
  assert.deepEqual(JSON.parse(env.USERDATA.rows('people')[0].mine), { hive: [], book: null, stack: null });
});

test('logging out, on this computer only', async () => {
  const env = place();
  const [one, two] = [await logIn(env), await logIn(env)];
  assert.deepEqual(await ask(env, 'POST /logout', { key: one }), [200, {}]);
  assert.deepEqual([(await ask(env, 'GET /mine', { key: one }))[0], (await ask(env, 'GET /mine', { key: two }))[0]], [401, 200]);
  assert.equal((await ask(env, 'POST /logout', { key: one }))[0], 200); // once more is fine
  assert.equal((await ask(env, 'POST /logout'))[0], 200);
});

test('a key works until it was not used for 90 days', async () => {
  const env = place();
  const key = await logIn(env);
  const used = (days) => env.USERDATA.sqlite.exec(`UPDATE logins SET used = ${now() - days * DAY}`);
  const ago = () => Math.round((now() - env.USERDATA.rows('logins')[0].used) / 3600);
  used(0.5);
  assert.equal((await ask(env, 'GET /mine', { key }))[0], 200);
  assert.equal(ago(), 12); // it isn't written down every time
  used(89);
  assert.equal((await ask(env, 'GET /mine', { key }))[0], 200);
  assert.equal(ago(), 0);
  used(91);
  assert.equal((await ask(env, 'GET /mine', { key }))[0], 401);
  await logIn(env);
  await worker.scheduled({}, env); // once a day
  assert.equal(env.USERDATA.rows('logins').length, 1);
  assert.equal(env.USERDATA.rows('people').length, 1);
});

test('too often', async () => {
  const asked = [];
  const limiter = (success) => ({ limit: async ({ key }) => (asked.push(key), { success }) });
  const env = place({ MINE_RATE_LIMIT: limiter(true), LOGIN_RATE_LIMIT: limiter(true) });
  const key = await logIn(env);
  assert.equal((await ask(env, 'GET /mine', { key }))[0], 200);
  assert.deepEqual(asked, ['4815']);
  env.MINE_RATE_LIMIT = limiter(false);
  assert.deepEqual(await ask(env, 'GET /mine', { key }), [429, { error: 'too often' }]);
  env.MINE_RATE_LIMIT = { limit: async () => assert.fail('it has a problem itself') };
  assert.equal((await ask(env, 'GET /mine', { key }))[0], 200);
});

test('everything else', async () => {
  const env = place();
  assert.deepEqual(await ask(env, 'GET /'), [200, { hello: 'This is HiveHub.' }]);
  for (const way of ['GET /login', 'POST /mine', 'DELETE /mine', 'GET /mine/', 'GET /people', 'GET /toString']) {
    assert.deepEqual(await ask(env, way), [404, { error: 'there is nothing here' }]);
  }
});

test('when Roblox or the database has a problem', async (t) => {
  t.mock.method(console, 'error', () => {});
  const env = place();
  t.mock.timers.enable({ apis: ['Date'], now: Date.now() + 2 * 3600 * 1000 }); // the keys of Roblox are old by now
  roblox.works = false;
  assert.equal((await ask(env, 'POST /login', { body: { token: await letter() } }))[0], 200); // but it still knows them
  assert.deepEqual(await ask(env, 'POST /login', { body: { token: await letter({}, { head: { kid: 'new' } }) } }), [500, { error: 'something went wrong' }]);
  roblox.works = true;
  roblox.keys.push({ ...roblox.keys[0], kid: 'new' });
  assert.equal((await ask(env, 'POST /login', { body: { token: await letter({}, { head: { kid: 'new' } }) } }))[0], 200);
  const count = roblox.asked.length;
  for (let i = 0; i < 5; i++) assert.equal((await ask(env, 'POST /login', { body: { token: await letter({}, { head: { kid: `made up ${i}` } }) } }))[0], 403);
  assert.equal(roblox.asked.length, count); // somebody who makes up names doesn't make it ask Roblox every time
  env.USERDATA = { prepare: () => assert.fail('no database') };
  assert.equal((await ask(env, 'GET /mine', { key: 'f'.repeat(64) }))[0], 500);
});

test('the settings belong to the code', () => {
  const settings = JSON.parse(readFileSync(new URL('../wrangler.jsonc', import.meta.url), 'utf8').replace(/^\s*\/\/.*$/gm, ''));
  assert.deepEqual(settings.d1_databases.map((one) => [one.binding, one.database_name]), [['USERDATA', 'hivehub-userdata'], ['MARKET', 'hivehub-market']]);
  assert.deepEqual(settings.ratelimits.map((one) => one.name), ['LOGIN_RATE_LIMIT', 'MINE_RATE_LIMIT']);
  assert.ok(settings.name === 'hivehub' && settings.workers_dev && settings.main === 'worker/index.js');
  const client = (file) => /CLIENT = ['"](\d+)['"]/.exec(readFileSync(new URL(`../${file}`, import.meta.url), 'utf8'))[1];
  assert.equal(client('worker/roblox.js'), client('hivehub/roblox.py'));
});
