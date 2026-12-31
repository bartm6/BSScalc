/*
 * The switchboard. Every HiveHub that is open has a line to it, as long as somebody is logged in there. Over that it hears at
 * once when something changes in its trades, and when there is a newer version of the app. And who has a line, has a green monitor
 * in the Market.
 *
 * There is only one of it, for everybody (a Durable Object). It sleeps until something happens, and the lines stay open then.
 * The app says "ping" every minute, and gets "pong" without waking it up. So all of this costs almost nothing.
 */
import { answer } from './talk.js';
import { startJoining, tradesOf } from './trades.js';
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
    await this.tell(isNew ? await this.around(person) : [person]);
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
    if (!this.lines(person).some((one) => one !== line)) await this.tell(await this.around(person));
  }

  async webSocketError(line) {
    await this.webSocketClose(line);
  }

  /** Somebody and who they trade with, because those see whether this one is there. */
  async around(person) {
    return [person, ...(await tradesOf(this.env, person)).map((trade) => trade.other)];
  }

  /** Gives these people their trades. It does this one after the other, so that something old never comes after something new. */
  async tell(people) {
    const before = this.telling;
    this.telling = (async () => {
      await before?.catch(() => {});
      await this.giveTrades(people);
    })();
    await this.telling;
  }

  /** As far as they are there. When two people agreed and are both there now, they have to click Join. */
  async giveTrades(people) {
    const there = this.there();
    const found = new Map();
    const look = async (who) => {
      for (const person of new Set(who)) {
        if (there.has(person)) found.set(person, (await tradesOf(this.env, person)).map((trade) => ({ ...trade, online: there.has(trade.other) })));
      }
    };
    await look(people);
    const together = [...found.values()].flat().filter(({ state, left, online }) => state === 'yes' && left === null && online);
    if (together.length) await look(await startJoining(this.env, together.map(({ id }) => id)));
    for (const [person, trades] of found) for (const line of this.lines(person)) say(line, { trades });
  }
}
