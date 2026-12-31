-- After a yes, both of them have two minutes to click Join. `until` is when that time is over (in seconds since 1970). It's empty
-- as long as they aren't both there, or when one of them is with somebody else at that moment.
ALTER TABLE trades ADD COLUMN until INTEGER;

-- The server that each of them is in. It's empty as long as that one didn't click Join, and '' when they did but nobody can come
-- to them there, for example in a private server. Once they are on their way to `server`, this says who is there already.
ALTER TABLE trades ADD COLUMN seller_at TEXT;
ALTER TABLE trades ADD COLUMN buyer_at TEXT;
