/* A pretend Cloudflare and a pretend Roblox for the tests: real SQLite databases in the memory in place of the ones there. */
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import worker from '../worker/index.js';

const ROBLOX = 'https://roblox.test/oauth/';
export const DAY = 24 * 3600;
export const now = () => Math.floor(Date.now() / 1000);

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
  async all() {
    return { results: this.statement.all(...this.values).map((row) => ({ ...row })) };
  }
  async run() {
    const { changes, lastInsertRowid } = this.statement.run(...this.values);
    return { meta: { changes: Number(changes), last_row_id: Number(lastInsertRowid) } };
  }
}
class Database {
  sqlite = new DatabaseSync(':memory:');
  constructor(name) {
    const tables = new URL(`../migrations/${name}/`, import.meta.url);
    this.sqlite.exec('PRAGMA foreign_keys = ON');
    for (const file of readdirSync(tables).sort()) this.sqlite.exec(readFileSync(new URL(file, tables), 'utf8'));
  }
  prepare(words) {
    return new Statement(this.sqlite.prepare(words));
  }
  async batch(statements) {
    const results = [];
    for (const one of statements) results.push(await one.run());
    return results;
  }
  rows(table) {
    return this.sqlite.prepare(`SELECT * FROM ${table}`).all().map((row) => ({ ...row }));
  }
}

export const pair = () => crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
const real = await pair();
export const roblox = { keys: [{ ...(await crypto.subtle.exportKey('jwk', real.publicKey)), kid: 'the-key', alg: 'ES256', use: 'sig' }], works: true, asked: [] };
globalThis.fetch = async (address) => {
  roblox.asked.push(String(address));
  if (roblox.works === null) throw new TypeError('no internet');
  if (!roblox.works) return new Response('Not now', { status: 503 });
  if (address === `${ROBLOX}v1/certs`) return Response.json({ keys: roblox.keys });
  if (address === 'https://users.roblox.com/v1/users/4815') return Response.json({ id: 4815, name: 'zoe_bees', displayName: 'Zoë' });
  return new Response('', { status: 404 });
};

export const packed = (raw) => Buffer.from(raw).toString('base64url');
/** What Roblox says about somebody, with its signature under it. */
export async function letter(different = {}, { by = real, head = {} } = {}) {
  const said = { sub: '4815', name: 'Zoë', preferred_username: 'zoe_bees', iss: ROBLOX, aud: '4006148853030684007', iat: now(), exp: now() + 600, ...different };
  const words = [{ alg: 'ES256', kid: 'the-key', typ: 'JWT', ...head }, said].map((one) => packed(JSON.stringify(one))).join('.');
  return `${words}.${packed(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, by.privateKey, Buffer.from(words)))}`;
}

export const place = (more = {}) => ({ ROBLOX, USERDATA: new Database('userdata'), MARKET: new Database('market'), ...more });
export async function ask(env, way, { key, body, raw } = {}) {
  const [method, path] = way.split(' ');
  const text = raw ?? (body === undefined ? undefined : JSON.stringify(body));
  const headers = { ...(key && { Authorization: `Bearer ${key}` }), ...(text !== undefined && { 'Content-Length': String(Buffer.byteLength(text)) }) };
  const answer = await worker.fetch(new Request(`https://hivehub.test${path}`, { method, headers, body: text }), env);
  assert.equal(answer.headers.get('Cache-Control'), 'no-store');
  return [answer.status, await answer.json()];
}
export async function logIn(env, different) {
  const [status, { key }] = await ask(env, 'POST /login', { body: { token: await letter(different) } });
  assert.equal(status, 200);
  assert.match(key, /^[0-9a-f]{64}$/);
  return key;
}
export const once_a_day = (env) => worker.scheduled({}, env);
