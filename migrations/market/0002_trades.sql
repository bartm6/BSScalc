-- Somebody wants to buy an offer. Everything about it is from that moment, so another price after that doesn't change it.
--   asked    the seller still has to say something
--   yes      the seller said yes, so now they have to come together
--   meeting  one of them is in `server`, or on the way: the number of a server at Roblox
--   done     they traded. Only these stay here
--   no       the seller said no
--   stopped  one of them didn't want it anymore after that yes, or the buyer already before it
--   gone     the offer isn't there anymore
-- `tell` is the one who still has to hear how it ended.
CREATE TABLE trades (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  state TEXT NOT NULL,
  changed INTEGER NOT NULL,
  seller INTEGER NOT NULL,
  seller_name TEXT NOT NULL,
  seller_username TEXT NOT NULL,
  buyer INTEGER NOT NULL,
  buyer_name TEXT NOT NULL,
  buyer_username TEXT NOT NULL,
  offer INTEGER NOT NULL,
  item TEXT NOT NULL,
  about TEXT,
  amount INTEGER NOT NULL,
  signs INTEGER NOT NULL,
  wants TEXT NOT NULL,
  server TEXT,
  tell INTEGER
) STRICT;
CREATE INDEX trades_of_seller ON trades (seller);
CREATE INDEX trades_of_buyer ON trades (buyer);
CREATE INDEX trades_of_offer ON trades (offer) WHERE state IN ('asked', 'yes', 'meeting');
