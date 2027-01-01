-- Who puts something in the Market for a price, also has to trade it for that. What happens when they don't is in worker/rules.js.

-- From when everybody sees an offer (in seconds since 1970). It's empty when it's out until they list it again. `why` is why it's
-- out, and `since` is when they listed it, or listed it again.
ALTER TABLE offers ADD COLUMN shows INTEGER DEFAULT 0;
ALTER TABLE offers ADD COLUMN why TEXT;
CREATE INDEX offers_out ON offers (shows) WHERE shows > 0;

-- `away` is 1 for who didn't answer in time, until they click something in HiveHub. And until `locked` somebody can't sell or buy.
-- By now everybody who answered an offer is in this table too.
ALTER TABLE sellers ADD COLUMN away INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sellers ADD COLUMN locked INTEGER NOT NULL DEFAULT 0;

-- `until` is now for everything that somebody has to do in time: say yes or no, click Join, or say whether it's really done. And at
-- `ends` the whole trade has to be done.
ALTER TABLE trades ADD COLUMN ends INTEGER;

-- Who said that it's done. The other one has to say that too.
ALTER TABLE trades ADD COLUMN said INTEGER;

-- The server where it didn't work. When they try it again, it's another one.
ALTER TABLE trades ADD COLUMN stuck TEXT;

-- By who a trade went wrong: the number of that one, 0 when nobody knows that, or -1 when it was both of them. There are more ways to
-- end now:
--   late     who has the offer didn't say yes or no in time
--   missed   they agreed, but they didn't both click Join in time
--   failed   they both clicked Join, but nobody said in time that it's done
-- When `tell` is 0, both of them still have to hear it.
ALTER TABLE trades ADD COLUMN fault INTEGER;

-- Every time that a trade went wrong by somebody. `thing` is what it was, when that was their own offer, and it's empty when they
-- answered one of somebody else. With `sure` it was really them. Three of them in a row are together one warning: then `warning` is
-- the id of the third one.
CREATE TABLE faults (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  person INTEGER NOT NULL,
  other INTEGER NOT NULL,
  thing TEXT,
  why TEXT NOT NULL,
  at INTEGER NOT NULL,
  sure INTEGER NOT NULL,
  warning INTEGER
) STRICT;
CREATE INDEX faults_of_person ON faults (person);

-- What was going on already starts with a clean sheet: the old ones are over, and the others get their time again.
UPDATE trades SET state = 'stopped', server = NULL, until = NULL, seller_at = NULL, buyer_at = NULL WHERE state = 'meeting' AND changed < unixepoch() - 900;
UPDATE trades SET ends = unixepoch() + 900 WHERE state = 'meeting';
UPDATE trades SET until = NULL, seller_at = NULL, buyer_at = NULL WHERE state = 'yes';
