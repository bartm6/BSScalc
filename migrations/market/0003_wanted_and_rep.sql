-- Somebody can also want to buy something. `seller` is still who put it there then, and the price is what they give for it. Of a
-- beequip, `about` only says how many stars it needs then, or nothing when any one is fine.
ALTER TABLE offers ADD COLUMN buying INTEGER NOT NULL DEFAULT 0;

-- Who answered: the buyer when somebody sells something, and the seller when somebody wants to buy it. The other one says yes or no.
ALTER TABLE trades ADD COLUMN by_seller INTEGER NOT NULL DEFAULT 0;

-- To how many different people they sold something. The trades that are done say that too, but this is faster to read.
ALTER TABLE sellers ADD COLUMN rep INTEGER NOT NULL DEFAULT 0;
UPDATE sellers SET rep = (SELECT COUNT(DISTINCT buyer) FROM trades WHERE seller = sellers.id AND buyer <> sellers.id AND state = 'done');
