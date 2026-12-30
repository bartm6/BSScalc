-- The buyer can also offer something else than what the seller asks. What is in `signs` and `wants` is what they really give then.
ALTER TABLE trades ADD COLUMN offered INTEGER NOT NULL DEFAULT 0;

-- What an item is worth in Star Signs, going by the trades that are done and how many of those there were. Of a beequip it's also
-- there for every number of stars, such as "Kazoo 4". See worker/prices.js.
CREATE TABLE worth (
  item TEXT PRIMARY KEY NOT NULL,
  signs REAL NOT NULL,
  trades INTEGER NOT NULL
) STRICT, WITHOUT ROWID;
INSERT INTO worth (item, signs, trades)
  SELECT item, AVG(signs * 1.0 / amount), COUNT(*) FROM trades WHERE state = 'done' AND wants = '[]' GROUP BY item;

-- And what the price of a trade was worth when it was done, or nothing when nobody knew that.
ALTER TABLE trades ADD COLUMN worth REAL;
CREATE INDEX trades_done ON trades (item) WHERE state = 'done';
