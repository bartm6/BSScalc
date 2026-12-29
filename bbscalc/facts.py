"""What the program knows about the game: its bees, mutations, beequips and hive combos.

The lists come from the Bee Swarm Simulator wiki and techwiser.com (December 2026). For most hive bonuses
they have no range, so there the numbers here are only an amount to start with. What the macro reads in
your own game always goes first.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path

# How rare a bee is, with the colour that it gives a cell of the hive.
RARITIES = {
    "Common": "#D9974A", "Rare": "#FFFFFF", "Epic": "#FFE93B", "Legendary": "#7DF3F3", "Mythic": "#CDB4FF", "Event": "#A9EB70",
}  # fmt: skip
_KINDS = {
    "Common": "Basic",
    "Rare": "Bomber Brave Hasty Looker Stubborn",
    "Blue Rare": "Bumble Cool",
    "Red Rare": "Rad Rascal",
    "Epic": "Commander Demo Exhausted Honey Shocked",
    "Blue Epic": "Bubble Bucko Frosty",
    "Red Epic": "Fire Rage Riley",
    "Legendary": "Baby Carpenter Lion Music",
    "Blue Legendary": "Diamond Ninja",
    "Red Legendary": "Demon Shy",
    "Mythic": "Fuzzy Vector",
    "Blue Mythic": "Buoyant Tadpole",
    "Red Mythic": "Precise Spicy",
    "Event": "Bear Digital Gummy Photon Puppy Tabby Windy",
    "Blue Event": "Cobalt Vicious",
    "Red Event": "Crimson Festive",
}
BEES = {name: kind for kind, names in _KINDS.items() for name in names.split()}  # "Spicy": "Red Mythic"


def rarity(bee: str) -> str:
    return BEES.get(bee, "").split(" ")[-1]


def by_rarity() -> list[str]:
    """All bees, from common to event."""
    return sorted(BEES, key=lambda bee: (list(RARITIES).index(rarity(bee)), bee))


@dataclass(frozen=True)
class Bonus:
    """Something a bee or a beequip can have, such as "+13% Convert Amount"."""

    before: str  # "+", "-", "[Hive Bonus] +" or "+Ability: "
    after: str  # "% Convert Amount"
    low: float = 0
    high: float = 0  # 0 when it has no number

    def text(self, amount: float | None = None) -> str:
        if not self.high:
            return self.before + self.after
        return f"{self.before}{self.typical if amount is None else amount:,g}{self.after}"

    @property
    def typical(self) -> float:
        """An amount to start with, in the middle of what's possible."""
        middle = (self.low + self.high) / 2
        return round(middle, -3) if middle >= 5000 else round(middle) or 1

    @property
    def name(self) -> str:
        """What it is, for on the card of a beequip: "+Convert Amount%"."""
        return self.before.replace("[Hive Bonus] ", "") + self.after.removeprefix("%").strip() + "%" * self.after.startswith("%")

    @property
    def title(self) -> str:
        """Its name without an amount: "+% Convert Amount"."""
        return self.before.replace("[Hive Bonus]", "[Hive]") + self.after.strip() if self.high else self.before + self.after


_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")


def with_step(text: str, steps: int) -> str:
    """Change the amount in "+13% Convert Amount" by one step up or down."""
    found = _AMOUNT.search(text)
    if not found:
        return text
    amount = float(found[0].replace(",", ""))
    size = 1000 if amount >= 5000 else 0.01 if text[: found.start()].endswith("x") else 1
    new = max(size if amount >= size else 0, round(amount + steps * size, 2))
    return f"{text[: found.start()]}{new:,g}{text[found.end() :]}" if new < 1e6 else text


def without_amount(text: str) -> str:
    """The same for every amount, to compare two bonuses."""
    return _AMOUNT.sub("", text).replace(" ", "").lower()


# The level of a bee gets the colour of its mutation.
MUTATIONS = [
    Bonus("+", "% Attack", 5, 20),
    Bonus("+", " Attack", 1, 2),
    Bonus("+", "% Convert Amount", 10, 30),
    Bonus("+", " Convert Amount", 20, 80),
    Bonus("+", "% Gather Amount", 10, 30),
    Bonus("+", " Gather Amount", 2, 10),
    Bonus("+", "% Energy", 10, 40),
    Bonus("+", " Movespeed", 2, 6),
    Bonus("+", "% Instant Conversion", 8, 20),
    Bonus("+", "% Ability Rate", 1, 4),
    Bonus("+", "% Critical Chance", 1, 3),
]
_MUTATION_COLOURS = {
    "Gather": "#D2FF7C", "Convert": "#FFCD43", "Attack": "#F03E3E", "Energy": "#B99655", "Movespeed": "#64C3F7",
    "Ability": "#CDB9F7", "Instant": "#EBFF46", "Critical": "#3CD25A",
}  # fmt: skip


def mutation_colour(mutation: str) -> str:
    return next((colour for word, colour in _MUTATION_COLOURS.items() if word in mutation), "#FFFFFF")


@dataclass(frozen=True)
class Beequip:
    name: str
    level: int
    color: str
    limit: int
    bees: tuple[str, ...]  # the only ones that can wear it, or nobody in particular
    needs: str  # anything else that the bee needs
    beesmas: bool
    bonuses: tuple[Bonus, ...]
    says: str = ""  # what the game says about it

    def fits(self, bee: dict) -> bool:
        """Whether a bee can wear it, as far as the program can tell."""
        name, kind = bee.get("Bee", ""), BEES.get(bee.get("Bee", ""), "")
        if self.bees and name not in self.bees or int(bee.get("Level") or 0) < self.level:
            return False
        if self.color != "Any" and not kind.startswith(self.color):
            return False
        rarities = [r for r in RARITIES if r in self.needs]
        if rarities and rarity(name) not in rarities:
            return False
        if "Gifted" in self.needs and not bee.get("Gifted"):
            return False
        mutation = str(bee.get("Mutation", ""))
        return "Mutation" not in self.needs or bool(mutation) and ("Convert" in mutation or "Convert" not in self.needs)


# name | level | color | limit | the only bees that can wear it | what else it needs | its possible bonuses.
# A + or - with two numbers is a range, a range with % is a percentage, "hive" is a [Hive Bonus] for all
# bees and "ability" an ability. Bonuses that only come from Caustic Wax are left out when the list is long.
_BEEQUIPS = """
Autumn Sunhat | 16 | Any | 1 | Hasty Bumble Looker Exhausted Diamond Puppy | | +60-200 Convert Amount; +15-60% Convert Amount; +40-110% White Gather Amount; +8-25% Ability Rate; hive +40000-100000 Capacity; hive +5-20% Sunflower Field Pollen; hive +5-20% Pumpkin Patch Pollen; hive +5-20% White Field Capacity; hive +1-10% White Pollen
Bandage | 3 | Any | 3 | | | +3-16 Gather Amount; +5-20% Energy; +5-20% Attack; +1-3 Attack
Bang Snap | 10 | Any | 1 | | Common, Rare or Epic bee | +10-95% Bomb Pollen; +1-23% Critical Chance; ability Pool: Bomb; ability Pool: Bomb+; hive +1-20% Bomb Pollen; hive +1-10% Instant Bomb Conversion
Bead Lizard | 9 | Any | 1 | | Common or Rare bee | +20-110% Convert Amount; +8-52% Flame Chance; +8-52% Bubble Chance; ability Token Link; hive +1-15% Bubble Pollen; hive +1-15% Flame Pollen; hive +1-10% Bee Ability Pollen
Beret | 11 | Blue | 2 | | | +10-60 Convert Amount; +5-50% Convert Amount; +1-5% Ability Pollen; ability Blue Boost; hive +10000-50000 Capacity; hive +5-20% Blue Field Capacity; hive +1-5% Capacity
Bottle Cap | 4 | Any | 2 | | Common or Rare bee | +10-95 Convert Amount; +5-60% Critical Power; +1-12% Critical Chance; ability Buzz Bomb; hive +1-10% Critical Power
Camo Bandana | 8 | Any | 3 | | Bee must know a Bomb ability | +10-95% Gather Amount; +15-105% Buzz Bomb Pollen; +1-5 Attack; +1-80% Critical Power; +1-300% Super-Crit Power; hive +1-15% Buzz Bomb Pollen; hive +5-20% Pumpkin Patch Capacity; hive +5-20% Coconut Field Capacity; hive +1-10% Super-Crit Power
Camphor Lip Balm | 12 | Any | 1 | Cool Stubborn Commander Bubble Crimson | | +20-75 Gather Amount; +50-145% Critical Power; hive x1.03-1.08 Pepper Patch Pollen; hive +1-15% Bubble Pollen; hive +1-15% Gold Bubble Pollen; hive +1-10% Honey From Instant Conversion
Candy Ring | 14 | Any | 1 | Stubborn Bumble Honey Diamond Festive Gummy | | +60-240 Energy; +20-80% Convert Amount; +1-5% Ability Rate; hive +1-10% Honey At Hive; hive +1-10% Honey Per Goo; hive x1.01-1.05 Honey From Tokens
Charm Bracelet | 12 | Any | 1 | | Legendary bee | +15-20% Convert Amount; +1-15% Critical Chance; +4-8% Mark Duration; +3-6% Ability Rate; ability Melody; hive +1-10% Loot Luck; hive +1-10% Honey At Hive; hive +1-10% Honey From Tokens; hive +1-10% Convert Rate At Hive; hive +5-20% Mushroom Field Pollen; hive +5-20% Blue Flower Field Pollen; hive +5-20% Sunflower Field Pollen; hive +5-20% Dandelion Field Pollen
Demon Talisman | 13 | Red | 1 | Demon | Bee must have a Mutation | +50-95% Attack; +50-160% Gather Amount; +50-160% Ability Pollen; +10-21% Gathering Flames Chance; +5-30% Super-Crit Chance; -60-70% Movespeed; -20-30% Energy; ability Inferno; hive +5-20% Red Bomb Pollen; hive +5-20% Flame Pollen; hive +1-10% Instant Red Bomb Conversion; hive +1-14% Instant Flame Conversion; hive +1-10% Instant Demon Bee Conversion; hive +1-10% Super-Crit Power; hive -1-10% Max Bee Energy; hive -1-5 Player Movespeed; hive x0.5-0.5 Blue Pollen
Kazoo | 9 | Any | 1 | Brave Bumble Bubble Riley Shocked Buoyant | | +20-90% Convert Amount; +20-90% Critical Power; -45-55% Energy; ability Melody; hive +1-10% Critical Power; hive +1-10% Super-Crit Power
Lei | 14 | Any | 1 | Basic Looker Stubborn Hasty Exhausted | | +10-60 Gather Amount; +10-60% Gather Amount; +20-50% Gather Pollination Chance; +1-2% Ability Rate; ability Pool: Boost; hive +5-20% Sunflower Field Pollen; hive +5-20% Blue Flower Field Pollen; hive +5-20% Rose Field Pollen; hive +5-20% Coconut Field Pollen
Paperclip | 7 | Any | 2 | | Rare or Epic bee | +1-6% Ability Rate; +5-65% Ability Pollen; +1-30% Convert Rate At Hive; ability Token Link; hive +1-10% Token Lifespan; hive +1-10% Bee Ability Pollen
Pink Eraser | 12 | Any | 1 | | Bee must have a Convert Amount Mutation | +20-100 Convert Amount; +15-30% Instant Conversion; -90-90% Mark Duration; hive +1-10% Instant Red Bomb Conversion; hive +1-10% Instant Bee Gather Conversion; hive +1-10% Honey From Instant Conversion; hive +1-10% Unique Instant Conversion
Pink Shades | 10 | Any | 1 | Basic Rad Bomber Demo Honey Shy | Bee must be Gifted | +15-65% Ability Pollen; +25-50% Critical Power; +20-68% Critical Chance; +10-55% Super-Crit Chance; ability Focus; hive +1-5% Super-Crit Chance; hive +1-10% Super-Crit Power
Rose Headband | 13 | Any | 1 | Basic Rascal Riley Diamond Windy Vicious | | +2-7 Attack; +40-140% Convert Amount; +10-20% Gather Pollination Chance; +5-20% Critical Chance; +1-2% Ability Rate; hive +20000-55000 Capacity; hive +5-20% Rose Field Pollen; hive +5-20% Red Field Capacity; hive +1-10% Instant Rose Field Conversion; hive +1-10% Bee Attack
Smiley Sticker | 7 | Any | 2 | | Bee must be Gifted | +15-85% Energy; +10-60% Bomb Pollen; +5-30% Mark Duration; ability Honey Mark; ability Blue Bomb; hive +1-10% Mark Duration; hive +1-10% Max Bee Energy
Sweatband | 5 | Any | 3 | | | +15-80% Energy; +5-40% White Gather Amount; +5-40% Red Gather Amount; +5-40% Blue Gather Amount; hive +1-5% White Pollen; hive +1-5% Red Pollen; hive +1-5% Blue Pollen; hive +1-10% Max Bee Energy; hive +1-5% Pollen
Thimble | 3 | Any | 3 | | | +10-60 Convert Amount; +5-40% Convert Amount; hive +1-10% Convert Rate; hive x1.01-1.05 Convert Rate
Thumbtack | 6 | Red | 2 | | | +5-30 Gather Amount; +5-40% Critical Power; +2-35% Attack; +1-3 Attack; hive +1-10% Red Bee Attack; hive +1-10% Bee Attack
Whistle | 8 | Any | 1 | Brave Commander Rascal Demo Cool Rage | | +5-40% Movespeed; +15-85% Critical Power; -45-55% Energy; ability Haste; ability Melody; hive +1-5% Bee Movespeed; hive +1-10% Super-Crit Power; hive x1.01-1.05 Player Movespeed
* Beesmas Top | 4 | Any | 3 | | Common or Rare bee | +5-20% Critical Chance; -25-35% Energy; +5-20% Ability Rate; +1-2 Attack; hive +1-10% Critical Power
* Beesmas Tree Hat | 10 | Any | 3 | | Bee must have a Mutation | +10-60% Convert Amount; +2-10% Critical Chance; +2-10% Ability Pollen; +1-2% Ability Rate; hive +10000-35000 Capacity; hive +1-10% Convert Rate At Hive
* Bubble Light | 8 | Any | 3 | | Bee must have an Energy Mutation | +30-170 Convert Amount; +3-10 Movespeed; +15-60% Bubble Pollen; +5-25% Mark Duration; hive +1-15% Bubble Pollen; hive +1-5% Bee Movespeed
* Electric Candle | 6 | Red | 3 | | | +5-50% Red Gather Amount; +5-50% Flame Pollen; +1-25% Gathering Flames Chance; +5-10% Energy; hive +1-15% Flame Pollen
* Elf Cap | 3 | Any | 2 | | | +25-110 Convert Amount; +10-60% Convert Rate At Hive; hive +1-10% Convert Rate At Hive; hive +1-10% Honey At Hive
* Festive Wreath | 10 | Red | 1 | Festive | | +5-55 Gather Amount; +15-110 Convert Amount; +20-40% Red Bomb Pollen; +2-13% Mark Duration; +1-2% Ability Rate; ability Festive Mark; hive +5000-110000 Capacity; hive +1-10% Ticket Chance; hive +1-10% Red Bee Convert Rate; hive +1-10% Honey At Hive
* Icicles | 10 | Blue | 3 | | Bee must know a Blue Bomb ability | +3-45% Attack; +20-110% Blue Bomb Pollen; hive +5-20% Cactus Field Pollen; hive +1-15% Blue Bomb Pollen; hive +1-10% Monster Respawn Time
* Lump Of Coal | 13 | Any | 3 | | | -70-80% Energy; -40-50% Movespeed; +1-40% Bomb Pollen; hive +1-15% Bomb Pollen; hive +1-15% Buzz Bomb Pollen; hive +1-15% Blue Bomb Pollen; hive +1-15% Red Bomb Pollen; hive +1-5% Pollen; hive +1-5% White Pollen; hive +1-5% Blue Pollen; hive +1-5% Red Pollen
* Paper Angel | 8 | Any | 2 | Bomber Rascal Shy Photon | | +10-60% White Gather Amount; +1-23% Ability Pollen; ability Token Link; hive +1-10% Bee Ability Pollen; hive +1-10% Token Lifespan
* Peppermint Antennas | 7 | Any | 3 | | | +2-44% Convert Amount; +2-44% Gather Amount; +1-6% Ability Pollen; +1-6% Ability Rate; +1-2% Movespeed; hive +1-3% Bee Ability Rate
* Pinecone | 9 | Any | 2 | Bumble Stubborn Bucko Frosty Carpenter Bear | | +20-70% Convert Amount; +1-2% Ability Rate; hive +5-20% Pine Tree Forest Capacity; hive +5-20% Pine Tree Forest Pollen
* Poinsettia | 6 | Any | 2 | | Bee must know a "Boost" ability | +10-60% Red Gather Amount; +10-40% Gather Pollination Chance; hive +1-5% Bee Gather Pollen; hive +1-5% Red Pollen
* Reindeer Antlers | 8 | Any | 1 | Puppy | | +10-95% Convert Amount; +10-95% Ability Pollen; ability Focus; ability Reindeer Fetch; ability Baby Love; hive +1-10% Capacity; hive +1-10% Bond From Treats
* Single Mitten | 6 | Any | 3 | | Rare, Epic or Legendary bee | +5-50 Gather Amount; +10-75% Bomb Pollen; hive +7500-15000 Capacity; hive +1-5% Red Pollen
* Snow Tiara | 12 | Any | 1 | Cool Stubborn Shocked Frosty Diamond Windy | Bee must be Gifted | +10-65% Convert Amount; +10-65% Convert Rate At Hive; +10-65% Blue Gather Amount; +10-65% White Gather Amount; +1-2% Critical Chance; hive +5-20% Blue Field Capacity; hive +5-20% White Field Capacity; hive +1-10% Honey From Tokens
* Snowglobe | 7 | Any | 2 | Basic Bumble Cool Bucko Frosty Windy | | +30-90% Bomb Pollen; +1-2% Ability Rate; ability Snowglobe Shake; hive +1-20% Bomb Pollen
* Toy Drum | 7 | Any | 2 | Brave Demo Bucko Riley | | +10-60 Gather Amount; +1-25% Attack; -10-20% Energy; +1-2% Critical Chance; ability Haste; hive +1-10% Bee Ability Pollen
* Toy Horn | 9 | Any | 2 | Brave Rage Lion Cobalt Crimson | | +30-180 Convert Amount; +1-25% Ability Pollen; -10-20% Energy; +1-6% Ability Rate; ability Melody; hive +1-10% Bee Ability Pollen; hive +1-10% Convert Rate
* Warm Scarf | 5 | Any | 3 | Basic Rad Exhausted Frosty Shy | | +25-75% Convert Amount; +25-75% Energy; hive +5-20% Red Field Capacity; hive +5-20% White Field Capacity; hive +1-5% Capacity
"""


# What the game says about them, as far as that is known.
_SAYS = {
    "Camphor Lip Balm": "Soothes chapped lips with a slight cooling sensation.",
    "Electric Candle": "A battery powered candle that produces an acceptable flicker.",
    "Festive Wreath": "This ornate wreath was specially made to suit Festive Bee's tastes.",
    "Paper Angel": "Designs for this folded paper doll came to you in a dream.",
    "Pinecone": "A seed-producing organ produced by Conifer trees.",
    "Poinsettia": "A gorgeous red flower so vibrant it is reserved for a special time of the year.",
    "Reindeer Antlers": "These magic antlers and glowing-red nose help Puppy Bee guide you through darkness!",
    "Snowglobe": "Keep a little ball of winter wonder with you all year long.",
    "Toy Drum": "A small percussion instrument that keeps you in step.",
    "Toy Horn": "This tiny brass instrument can be heard from miles away.",
}


def _bonus(text: str) -> Bonus:
    if text.startswith("ability "):
        return Bonus("+Ability: ", text.removeprefix("ability "))
    hive = "[Hive Bonus] " if text.startswith("hive ") else ""
    sign, low, high, rest = re.fullmatch(r"([-+x])([\d.]+)-([\d.]+)(%? .+)", text.removeprefix("hive ")).groups()
    return Bonus(hive + sign, rest, float(low), float(high))


def _beequip(line: str) -> Beequip:
    name, level, color, limit, bees, needs, bonuses = [part.strip() for part in line.split("|")]
    beesmas, name = name.startswith("*"), name.removeprefix("* ")
    return Beequip(
        name, int(level), color, int(limit), tuple(bees.split()), needs, beesmas,
        tuple(_bonus(b.strip()) for b in bonuses.split(";")), _SAYS.get(name, ""),
    )  # fmt: skip


BEEQUIPS = {b.name: b for b in sorted(map(_beequip, _BEEQUIPS.strip().splitlines()), key=lambda b: b.name)}


def only_real(values: dict) -> dict:
    """The same bee, but without its beequip when that doesn't exist in the game."""
    return values | {"Beequip": ""} if values.get("Beequip") and values["Beequip"] not in BEEQUIPS else values


def without_gaps(values: dict, before: dict) -> dict:
    """The same, but when the macro didn't know one of the faces ("?"), the bees that can wear a beequip come from the list."""
    bees = values.get("OnlyFor")
    if not isinstance(bees, list) or all(isinstance(bee, str) and bee != "?" for bee in bees):
        return values
    known = BEEQUIPS.get((before | values).get("Beequip"))
    return values | {"OnlyFor": list(known.bees) if known else [bee for bee in bees if isinstance(bee, str) and bee != "?"]}


# ---------------------------------------------------------- hive combos


@dataclass(frozen=True)
class HiveCombo:
    """Bees that do something extra when they sit together in the right shape. All of them are in combos.json."""

    name: str
    bees: tuple[str, ...]  # "Gifted Riley"
    does: tuple[str, ...]
    at: tuple[tuple[int, int], ...] = ()  # where they are, counted from the first one: columns to the right and half rows down
    mutation: str = ""  # that all of them need
    reward: str = ""  # for discovering it
    amount: int = 0

    def places(self, bee: str, column: int, row: int) -> list[dict[tuple[int, int], str]]:
        """Which bee is in which slot when this one is here. There is more than one way when it has two of them."""
        found = []
        for name, (right, down) in zip(self.bees, self.at):
            left, top = column - right, 2 * row - column % 2 - down  # of the first bee
            cells = {(left + x, (top + y + (left + x) % 2) // 2): one for one, (x, y) in zip(self.bees, self.at)}
            if name.split()[-1] == bee and all(0 <= c < 5 and 0 <= r < 10 for c, r in cells):
                found.append(cells)
        return found


@lru_cache(maxsize=1)
def hive_combos() -> tuple[HiveCombo, ...]:
    known = json.loads(Path(__file__).with_name("combos.json").read_text(encoding="utf-8"))
    known = [HiveCombo(**{k: tuple(map(tuple, v)) if k == "at" else tuple(v) if isinstance(v, list) else v for k, v in one.items()}) for one in known]
    return tuple(sorted(known, key=lambda combo: combo.name.lower()))


def combo_named(title: str) -> HiveCombo | None:
    """The combo with this name. A letter of it can be misread."""
    letters = lambda name: re.sub("[^a-z0-9]", "", name.lower())
    names = {letters(combo.name): combo for combo in hive_combos()}
    close = get_close_matches(letters(title), names, 1, 0.8)
    return names[close[0]] if close else None


def combos_in(bees: dict[tuple[int, int], str]) -> list[tuple[HiveCombo, dict[tuple[int, int], str]]]:
    """The combos that these bees make, with where their bees are. No two combos have the same bees in the same shape."""
    found = []
    for combo in hive_combos():
        for (column, row), bee in bees.items():
            for cells in combo.places(bee, column, row) if combo.bees[0].split()[-1] == bee else ():
                if all(bees.get(cell) == name.split()[-1] for cell, name in cells.items()) and (combo, cells) not in found:
                    found.append((combo, cells))
    return found
