-- What changed in the Market: the number of that change, and which offer is new, different or gone. So who has the Market already only
-- gets what changed after that, and everybody who has HiveHub open hears it over their line. Only the last ones stay here.
CREATE TABLE changed (
  version INTEGER PRIMARY KEY AUTOINCREMENT,
  offer INTEGER NOT NULL
) STRICT;

-- This is in the place of the table `changes`, where it was only one number. It's far from that one, so every app gets everything once.
-- Nothing uses the old table anymore, but the Worker of before this still needs it until the new one is there.
INSERT INTO changed (version, offer) SELECT version + 1000, 0 FROM changes;

-- What is going on of somebody, apart from what they did before. So it's just as fast for who traded a thousand times.
DROP INDEX trades_of_seller;
DROP INDEX trades_of_buyer;
CREATE INDEX trades_now_of_seller ON trades (seller) WHERE state <> 'done' OR tell IS NOT NULL;
CREATE INDEX trades_now_of_buyer ON trades (buyer) WHERE state <> 'done' OR tell IS NOT NULL;
CREATE INDEX trades_done_of_seller ON trades (seller, changed) WHERE state = 'done';
CREATE INDEX trades_done_of_buyer ON trades (buyer, changed) WHERE state = 'done';
-- The few where somebody has to do something in time now.
CREATE INDEX trades_in_time ON trades (until) WHERE until IS NOT NULL OR ends IS NOT NULL;

-- The few offers that are out.
CREATE INDEX offers_out_of_seller ON offers (seller) WHERE shows IS NULL OR shows > 0;
