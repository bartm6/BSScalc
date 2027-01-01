/*
 * The switchboard. Every HiveHub that is open has a line to it, as long as somebody is logged in there. So an app doesn't have to ask
 * again and again whether something is different. It hears that at once, and everything goes over this one line:
 *
 *   {trades, you}        its trades, and how this person stands in the Market
 *   {past}               a trade that was done just now, for in the tab Account
 *   {market}             what is new, different or gone in the Market, and who came or went
 *   {newest}             there is a newer version of the app
 *   {done, collected}    only for a new line: how many trades they did, and when the newest of what they collected is from
 *
 * An app that had the Market before says which version that was. So with one question it has everything again that it missed.
 *
 * And who has a line, has a green monitor in the Market.
 *
 * There is only one of it, for everybody (a Durable Object). It sleeps until something happens, and the lines stay open then.
 * The app says "ping" every minute, and gets "pong" without waking it up. So all of this costs almost nothing.
 *
 * It also has the alarm for everything that has to be done in time (worker/rules.js). So that goes on when nobody is there.
 */
import { listedOf, marketAfter } from './market.js';
import { standingOf } from './rules.js';
import { answer, atOnce } from './talk.js';
import { asPast, clockOf, howMany, setAway, settle, startClocks, tradesOf } from './trades.js';
import { isNewer } from './updates.js';

const SILENT = 150 * 1000; // milliseconds without a ping. Then that computer went to sleep, or lost its internet
const IS_OPEN = 1;
const UPDATES = 'updates'; // the lines of apps that want to hear about a newer version

function say(lines, what) {
  const words = JSON.stringify(what);
  for (const line of lines) {
    try {
      line.send(words);
    } catch {
      // it was closed just now
    }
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
    if (pathname === '/line') {
      const [person, collected, market] = ['person', 'collected', 'market'].map((name) => Number(searchParams.get(name)) || 0);
      return this.connect(person, searchParams.get('version'), { collected, market });
    }
    if (pathname === '/there') return answer(await listedOf(this.env, [...this.there()]));
    if (pathname === '/tell') await this.tell(await request.json());
    if (pathname === '/newest') await this.publish(await request.json());
    return answer({});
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

  /** `version` is the one of that app. Old apps don't say it, and don't understand it when they hear about a newer one. `market` is the
   * version of the Market that it has. */
  async connect(person, version, { collected, market }) {
    const isNew = !this.there().has(person);
    const { 0: theirs, 1: ours } = new WebSocketPair();
    this.state.acceptWebSocket(ours, version ? [String(person), UPDATES] : [String(person)]);
    ours.serializeAttachment(Date.now());
    await this.tell({ people: [person], moved: isNew ? [person] : [], opened: person, collected, market });
    const newest = version && (await this.state.storage.get('newest'));
    if (newest && isNewer(newest.version, version)) say([ours], { newest });
    return new Response(null, { status: 101, webSocket: theirs });
  }

  /** There is another version of the app. Everybody who is there hears it now, and the others when they open HiveHub. */
  async publish(newest) {
    const before = await this.state.storage.get('newest');
    if (before && !isNewer(newest.version, before.version)) return;
    await this.state.storage.put('newest', newest);
    say(this.state.getWebSockets(UPDATES), { newest });
  }

  async webSocketClose(line) {
    const person = Number(this.state.getTags(line)[0]);
    try {
      line.close();
    } catch {
      // it was closed already
    }
    if (this.there().size && !this.lines(person).some((one) => one !== line)) await this.tell({ moved: [person] });
  }

  async webSocketError(line) {
    await this.webSocketClose(line);
  }

  /** The time of something is over. Cloudflare tries this again by itself when there is a problem with the database. */
  async alarm() {
    await this.inTurn(async () => this.giveNews(await settle(this.env)));
  }

  /** Something changed for some people, or in the Market. */
  async tell(what) {
    await this.inTurn(() => this.giveNews(what));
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

  /** Gives these people their trades and how they stand in the Market, as far as they are there. And everybody hears what changed in the
   * Market. The databases are far away, so everything is asked in one trip for all of them together.
   *
   *   moved     who came or went, or is away or back. That is also news for who they trade with, and for who sees their listings
   *   past      the trades that are done now
   *   clicked   who did something just now, so they aren't away anymore
   *   opened    who has a new line, and the rest is for that one
   */
  async giveNews({ people = [], moved = [], past = [], clicked, opened, collected, market }) {
    const [there, moves, found] = [this.there(), new Set(moved), new Map()];
    let clock;
    const look = async (who) => {
      const ids = [...new Set(who)].filter((person) => there.has(person) || moves.has(person));
      const about = ids.length ? [tradesOf(this.env, ids), standingOf(this.env, ids)] : [];
      const more = ids.includes(opened) ? [howMany(this.env, opened)] : [];
      const [now, trades, standing, done] = await atOnce(this.env.MARKET, [clockOf(this.env), ...about, ...more]);
      clock = now;
      for (const person of ids) {
        const { listed = false, away = false, you } = standing.get(person) ?? {};
        found.set(person, { trades: trades.get(person), you, listed, away, here: there.has(person) && !away, ...(person === opened && { done }) });
      }
    };
    await look([...people, ...moves]);
    if (found.get(clicked)?.away && (await setAway(this.env, clicked, 0))) {
      moves.add(clicked);
      await look([...found.keys()]);
    }
    const others = [...moves].flatMap((person) => found.get(person).trades.map(({ other }) => other)).filter((person) => !found.has(person));
    if (others.some((person) => there.has(person))) await look(others);
    // When two people are both there now, the time starts for what they have to do.
    const isOnline = (trade) => there.has(trade.other) && !trade.away;
    const starts = (trade) => trade.left === null && isOnline(trade) && (trade.state === 'yes' || (trade.state === 'asked' && !trade.offered));
    const together = [...found.values()].flatMap(({ here, trades }) => (here ? trades.filter(starts) : []));
    if (together.length) {
      const started = await startClocks(this.env, together.map(({ id }) => id));
      if (started.length) await look(started);
    }
    // The version of the Market that everybody knows. When there was nobody, it can start with the newest.
    const alone = this.lines().length <= (opened ? 1 : 0);
    const told = alone ? clock.version : ((await this.state.storage.get('market')) ?? 0);
    const has = market ? { ...(await this.changes(market, clock.version)), online: await listedOf(this.env, [...there]) } : { version: told };
    for (const [person, { trades, you, done }] of found) {
      const shown = trades.map(({ away, ...trade }) => ({ ...trade, online: isOnline({ ...trade, away }) }));
      const theirs = past.filter(({ seller, buyer }) => seller === person || buyer === person).map((one) => asPast(one, person));
      say(this.lines(person), { trades: shown, you, ...(theirs.length && { past: theirs }), ...(person === opened && { done, collected, market: has }) });
    }
    if (alone) {
      if (opened) await this.state.storage.put('market', told);
    } else {
      // After their trades, because what is out should be known before it isn't in the Market anymore.
      const sellers = [...moves].filter((person) => found.get(person).listed);
      const [came, left] = [true, false].map((here) => sellers.filter((person) => found.get(person).here === here));
      if (clock.version !== told || sellers.length) {
        const news = { ...(await this.changes(told, clock.version)), came, left };
        say(this.lines(), { market: news });
        if (news.version !== told) await this.state.storage.put('market', news.version);
      }
    }
    await this.setAlarm(clock.next);
  }

  /** What is different in the Market, for an app that has the version `from`. When that is too long ago it only says the newest version,
   * and then the app has to get everything again. */
  async changes(from, to) {
    if (from === to) return { from, version: to };
    const { gone, ...market } = await marketAfter(this.env, from, { there: this.there() });
    return gone ? { from, ...market, gone } : { version: market.version };
  }

  /** For when the first of all those times is over. That is in whole seconds, and in the last one there is still time. */
  async setAlarm(next) {
    const at = (next + 1) * 1000;
    if (next !== null && at !== (await this.state.storage.getAlarm())) await this.state.storage.setAlarm(at);
  }
}
