/*
 * The switchboard. Every HiveHub that is open has a line to it, as long as somebody is logged in there. Over that it hears at
 * once when something changes in its trades, and when there is a newer version of the app. And who has a line, has a green monitor
 * in the Market.
 *
 * There is only one of it, for everybody (a Durable Object). It sleeps until something happens, and the lines stay open then.
 * The app says "ping" every minute, and gets "pong" without waking it up. So all of this costs almost nothing.
 *
 * It also has the alarm for everything that has to be done in time (worker/rules.js). So that goes on when nobody is there.
 */
import { standing } from './rules.js';
import { answer } from './talk.js';
import { around, nextClock, settle, startClocks, tradesOf } from './trades.js';
import { isNewer } from './updates.js';

const SILENT = 150 * 1000; // milliseconds without a ping. Then that computer went to sleep, or lost its internet
const IS_OPEN = 1;
const UPDATES = 'updates'; // the lines of apps that want to hear about a newer version

function say(line, what) {
  try {
    line.send(JSON.stringify(what));
  } catch {
    // it was closed just now
  }
}

export class Switchboard {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    state.setWebSocketAutoResponse(new WebSocketRequestResponsePair('ping', 'pong'));
  }

  /** Only the rest of the Worker can ask this, see talk.js. */
  async fetch(request) {
    const { pathname, searchParams } = new URL(request.url);
    if (pathname === '/line') return this.connect(Number(searchParams.get('person')), searchParams.get('version'));
    if (pathname === '/tell') await this.tell(await request.json());
    if (pathname === '/newest') await this.publish(await request.json());
    return answer([...this.there()]);
  }

  /** The lines that work, of everybody or of one person. */
  lines(person) {
    const works = (line) => {
      const heard = Math.max(line.deserializeAttachment(), this.state.getWebSocketAutoResponseTimestamp(line)?.getTime() ?? 0);
      return line.readyState === IS_OPEN && heard > Date.now() - SILENT;
    };
    return this.state.getWebSockets(...(person ? [String(person)] : [])).filter(works);
  }

  /** The numbers of who is there. */
  there() {
    return new Set(this.lines().map((line) => Number(this.state.getTags(line)[0])));
  }

  /** `version` is the one of that app. Old apps don't say it, and don't understand it when they hear about a newer one. */
  async connect(person, version) {
    const isNew = !this.there().has(person);
    const { 0: theirs, 1: ours } = new WebSocketPair();
    this.state.acceptWebSocket(ours, version ? [String(person), UPDATES] : [String(person)]);
    ours.serializeAttachment(Date.now());
    await this.tell(isNew ? await around(this.env, person) : [person]);
    const newest = version && (await this.state.storage.get('newest'));
    if (newest && isNewer(newest.version, version)) say(ours, { newest });
    return new Response(null, { status: 101, webSocket: theirs });
  }

  /** There is another version of the app. Everybody who is there hears it now, and the others when they open HiveHub. */
  async publish(newest) {
    const before = await this.state.storage.get('newest');
    if (before && !isNewer(newest.version, before.version)) return;
    await this.state.storage.put('newest', newest);
    for (const line of this.state.getWebSockets(UPDATES)) say(line, { newest });
  }

  async webSocketClose(line) {
    const person = Number(this.state.getTags(line)[0]);
    try {
      line.close();
    } catch {
      // it was closed already
    }
    if (!this.lines(person).some((one) => one !== line)) await this.tell(await around(this.env, person));
  }

  async webSocketError(line) {
    await this.webSocketClose(line);
  }

  /** The time of something is over. Cloudflare tries this again by itself when there is a problem with the database. */
  async alarm() {
    this.next = null;
    await this.inTurn(async () => this.giveTrades(await settle(this.env)));
  }

  /** Something changed for these people. */
  async tell(people) {
    await this.inTurn(() => this.giveTrades(people));
  }

  /** One after the other, so that something old never comes after something new. */
  async inTurn(what) {
    const before = this.busy;
    this.busy = (async () => {
      await before?.catch(() => {});
      await what();
    })();
    await this.busy;
  }

  /** Gives these people their trades and how they stand in the Market, as far as they are there. When two people are both there now,
   * the time starts for what they have to do. */
  async giveTrades(people) {
    const there = this.there();
    const found = new Map();
    const look = async (who) => {
      for (const person of new Set(who)) {
        if (!there.has(person)) continue;
        const [trades, you] = await Promise.all([tradesOf(this.env, person), standing(this.env, person)]);
        found.set(person, { trades: trades.map(({ away, ...trade }) => ({ ...trade, online: there.has(trade.other) && !away })), you });
      }
    };
    await look(people);
    const together = [...found.values()].flatMap(({ trades, you }) => trades.filter(({ left, online }) => left === null && online && !you?.away));
    if (together.length) await look(await startClocks(this.env, together.map(({ id }) => id)));
    for (const [person, news] of found) for (const line of this.lines(person)) say(line, news);
    await this.setAlarm();
  }

  /** For when the first of all those times is over. That is in whole seconds, and in the last one there is still time. */
  async setAlarm() {
    const next = await nextClock(this.env);
    if (next === null || next === this.next) return;
    await this.state.storage.setAlarm((next + 1) * 1000);
    this.next = next;
  }
}
