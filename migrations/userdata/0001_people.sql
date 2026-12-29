-- Everybody who logged in to HiveHub: their number at Roblox, and their names, which are public there. `collected` is when
-- they used Collect data for the last time (in seconds since 1970), and `mine` is what that found: their hive, Sticker Book
-- and Sticker Stack, as JSON (worker/index.js).
CREATE TABLE people (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL,
  name TEXT NOT NULL,
  since INTEGER NOT NULL,
  collected INTEGER,
  mine TEXT
) STRICT;

-- One row for every computer where somebody is logged in: the SHA-256 of its key, so with only this table nobody can log in,
-- and when it was used for the last time (worker/logins.js).
CREATE TABLE logins (
  key_hash TEXT PRIMARY KEY NOT NULL,
  person INTEGER NOT NULL REFERENCES people (id) ON DELETE CASCADE,
  used INTEGER NOT NULL
) STRICT, WITHOUT ROWID;
