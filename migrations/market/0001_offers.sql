-- Everybody who has something in the Market, or had: their number at Roblox, and their names, which are public there. `seen` is
-- when they used HiveHub for the last time (in seconds since 1970, and only once a day). After two weeks they go away, and so
-- does what they offer.
CREATE TABLE sellers (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL,
  name TEXT NOT NULL,
  seen INTEGER NOT NULL
) STRICT;

-- What they offer. The price is a number of Star Signs, and `wants`: a few items as JSON, such as [["Kazoo", 1]]. Of a beequip,
-- `about` is what is on that one: its potential, bonuses and waxes, as JSON (worker/market.js).
CREATE TABLE offers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  seller INTEGER NOT NULL REFERENCES sellers (id) ON DELETE CASCADE,
  item TEXT NOT NULL,
  about TEXT,
  amount INTEGER NOT NULL,
  signs INTEGER NOT NULL,
  wants TEXT NOT NULL,
  since INTEGER NOT NULL
) STRICT;
CREATE INDEX offers_of_seller ON offers (seller);

-- One number that goes up with every change of the offers. An app that has the newest ones already doesn't get them again.
CREATE TABLE changes (
  one INTEGER PRIMARY KEY CHECK (one = 1),
  version INTEGER NOT NULL
) STRICT;
INSERT INTO changes (one, version) VALUES (1, 1);
