/*
 * The switchboard. Every HiveHub that is open has a line to it, as long as somebody is logged in there. Over that it hears at
 * once when something changes in its trades. And who has a line, has a green monitor in the Market.
 *
 * There is only one of it, for everybody (a Durable Object). It sleeps until something happens, and the lines stay open then.
 * The app says "ping" every minute, and gets "pong" without waking it up. So all of this costs almost nothing.
 */
import { answer } from './talk.js';
import { tradesOf } from './trades.js';

const SILENT = 150 * 1000; // milliseconds without a ping. Then that computer went to sleep, or lost its internet
const IS_OPEN = 1;

export class Switchboard {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    state.setWebSocketAutoResponse(new WebSocketRequestResponsePair('ping', 'pong'));
  }

  /** Only the rest of the Worker can ask this, see talk.js. */
  async fetch(request) {
    const { pathname, searchParams } = new URL(request.url);
    if (pathname === '/line') return this.connect(Number(searchParams.get('person')));
    if (pathname === '/tell') await this.tell(await request.json());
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

  async connect(person) {
    const isNew = !this.there().has(person);
    const { 0: theirs, 1: ours } = new WebSocketPair();
    this.state.acceptWebSocket(ours, [String(person)]);
    ours.serializeAttachment(Date.now());
    await this.tell(isNew ? await this.around(person) : [person]);
    return new Response(null, { status: 101, webSocket: theirs });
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

  /** Gives these people their trades, as far as they are there. */
  async tell(people) {
    const there = this.there();
    for (const person of new Set(people)) {
      const lines = this.lines(person);
      if (!lines.length) continue;
      const trades = (await tradesOf(this.env, person)).map((trade) => ({ ...trade, online: there.has(trade.other) }));
      const words = JSON.stringify({ trades });
      for (const line of lines) {
        try {
          line.send(words);
        } catch {
          // it was closed just now
        }
      }
    }
  }
}
