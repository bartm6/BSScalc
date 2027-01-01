-- When somebody set this price. It stays for 5 minutes, and after that it can be another one (worker/market.js).
ALTER TABLE offers ADD COLUMN priced INTEGER NOT NULL DEFAULT 0;

-- What somebody unlisted within those 5 minutes, and until when its price would stay. A new offer of the same thing waits for that,
-- because otherwise this is a way to change a price too.
CREATE TABLE unlisted (
  person INTEGER NOT NULL,
  thing TEXT NOT NULL,
  until INTEGER NOT NULL,
  PRIMARY KEY (person, thing)
) STRICT, WITHOUT ROWID;
