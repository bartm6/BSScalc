"""The two rounds over the hive: first it points at every bee, and then it clicks on all of them."""
import threading

import numpy as np
import pytest
from test_macro import Picture

from bbscalc import files
from bbscalc.macro import Macro
from bbscalc.tools import Finished, Tools

# In place of everything that needs the real game. Only the lowest two slots of each column are unlocked. What is in them
# is in `bees`: [name, beequip and mutation next to the hive, and on its panel, how often its panel doesn't open].
PRETEND = '''
def nothing(sure=False):
    return None

close_side_panel = go_to_hive = off_the_hive = close_panel = next_to_the_hive = panel_top = nothing

def click(x=None, y=0, quick=False):
    return

def honey():
    return 5

def collect_stickers():
    add(Did="stickers")
    return True

def find_hive(p):
    return [1, 0, 0, [2] * 5]

def level_in(column, row, before=True):
    return 0

def combo_colour(p, column, row):
    return None

def lit(p, place, column, row):
    return False

def has_level(column, row):
    return (column, row) in bees

def is_plain(column, row):
    return (column, row) == (1, 8)

def point_at(column, row, seconds):
    add(Did=f"point {column} {row}")
    return "text" if (column, row) in bees else None

def read_text(text, column, row):
    name, words, tags, fails = bees[(column, row)]
    if "unreadable" in words:
        return None
    beequip = "Beret" if "beequip" in words else ""
    return {"name": name, "level": 9, "mutation": "+1 Energy" if "mutation" in words else "", "beequip": beequip, "combos": [], "gifted": True}

now = None

def open_bee(bee, most):
    global now
    now = bees[(bee["column"], bee["row"])]
    add(Did=f"open {bee['column']} {bee['row']}")
    now[3] -= 1
    if now[3] >= 0:
        return None
    bee["name"], bee["level"] = now[0], 9
    return "panel"

def tags_beside_panel():
    return now[2]

def mutation_on_tag():
    return "+2 Attack"

def look_at_beequip(bee):
    global name_on_screen
    name_on_screen = "Beret" if bee["beequip"] == "Beret" else "Kazoo"
    return "screen"

def read_panel(column, row, p):
    add(Row=row + 1, Column=column + 1, Energy=p)

def add_beequip(column, row, p):
    add(Row=row + 1, Column=column + 1, Modifiers=[p])

'''


def collect(bees):
    """Everything that it did in the game, what the window knows about every slot, and how it ended."""
    did, cells = [], {}

    def tell(name, **details):
        values = details.get("values", {})
        did.extend([values["Did"]] if "Did" in values else [])
        if "Row" in values:
            cells.setdefault((values["Column"] - 1, values["Row"] - 1), {}).update(values)

    game = Picture(np.zeros((1080, 1920, 3), np.uint8))
    game.let_go = lambda: None
    tools = Tools(game, game, None, threading.Event(), tell)
    first, last = files.built_in().split("# ---------- what it does")
    macro = Macro(f"{first}{PRETEND}\nbees = {bees}\n{last}", Tools.names())
    with pytest.raises(Finished) as end:
        macro.play(tools.words(), lambda: tools.wait(0), tools.close)
    assert not tools.mishaps
    return did, {place: cell for place, cell in cells.items() if place[1] > 7}, end.value


def test_two_rounds_and_then_what_went_wrong():
    bees = {
        (0, 8): ["Rad", [], [], 0],
        (0, 9): ["Shy", ["unreadable"], ["mutation"], 0],
        (2, 8): ["Fire", [], [], 1],  # its panel doesn't open the first time
        (2, 9): ["Cool", ["beequip"], ["beequip"], 0],
        (3, 8): ["Bear", [], ["beequip"], 0],  # the text about it came without the rest
        (3, 9): ["Demo", ["mutation"], ["mutation"], 0],
        (4, 8): ["Lion", ["unreadable"], [], 9],  # nothing works
        (4, 9): ["Honey", [], [], 0],
    }  # and without bees: 1 8, which has one even colour, and 1 9
    did, cells, end = collect(bees)
    places = [f"{column} {row}" for column, row in bees]
    first = [f"point {column} {row}" for column in range(5) for row in (8, 9)]
    first.insert(3, "point 1 9")  # without a text it points at it once more
    assert did[:11] == first and did[11:19] == [f"open {place}" for place in places]
    assert did[19:] == ["point 1 9", "point 1 9", "point 2 8", "open 2 8", "point 4 8", "open 4 8", "stickers"]
    assert {place: cell.get("Bee") for place, cell in cells.items()} == {place: bee[0] for place, bee in bees.items()} | {(1, 9): "?", (4, 8): "?"}
    assert {place for place, cell in cells.items() if cell.get("Energy")} == set(bees) - {(4, 8)}
    assert {place: cell["Beequip"] for place, cell in cells.items() if cell.get("Beequip")} == {(2, 9): "Beret", (3, 8): "Kazoo"}
    assert cells[2, 9]["Modifiers"] == cells[3, 8]["Modifiers"] == ["screen"]
    assert cells[0, 9]["Mutation"] == "+2 Attack" and cells[3, 9]["Mutation"] == "+1 Energy"
    assert (end.ok, end.title, end.detail) == (True, "Finished collecting data", "2 couldn't be read, see the ?")
