"""The round over the hive: it points at a bee, reads the text about it, clicks for its bond, and goes to the next one."""
import threading

import numpy as np
import pytest
from test_macro import Picture

from hivehub import files
from hivehub.macro import Macro
from hivehub.tools import Finished, Tools

# In place of everything that needs the real game. Only the lowest two slots of each column are unlocked. What is in them
# is in `bees`: [name, beequip and mutation next to the hive, and on its panel, how often its panel doesn't open]. When the
# game is slow there is also how many looks the tags of the last bee are still there, and which ones those are.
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

def case_beequips():
    add(Did="case")
    return True

def look_at_equipment():
    add(Did="equipment")

def storage_beequips():
    add(Did="storage")
    return True

def equipment_problems():
    return []

def find_hive():
    return [look(), 1, 0, 0, [2] * 5]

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
    name, words = bees[(column, row)][:2]
    if "unreadable" in words:
        return None
    beequip = "Beret" if "beequip" in words else ""
    return {"name": name, "level": 9, "mutation": "+1 Energy" if "mutation" in words else "", "beequip": beequip, "combos": [], "gifted": True}

now = None

def open_bee(bee):
    global now
    now = bees[(bee["column"], bee["row"])]
    add(Did=f"open {bee['column']} {bee['row']}")
    now[3] -= 1
    if now[3] >= 0:
        return None
    bee["name"], bee["level"] = now[0], 9
    return "panel"

def tags_beside_panel():
    if len(now) > 4 and now[4]:
        now[4] -= 1
        return now[5]
    return now[2]

def mutation_on_tag():
    return "+2 Attack"

def look_at_beequip(bee):
    global name_on_screen
    name_on_screen = "Beret" if bee["beequip"] == "Beret" else "Kazoo"
    return "screen"

def bond_on(p):
    return p

def add_beequip(column, row, p):
    add(Row=row + 1, Column=column + 1, Modifiers=[p])

'''


def collect(bees, different=""):
    """Everything that it did in the game, what the window knows about every slot, and how it ended. Something in the game can also
    be different than in PRETEND."""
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
    macro = Macro(f"{first}{PRETEND}\nbees = {bees}\n{different}\n{last}", Tools.names())
    with pytest.raises(Finished) as end:
        macro.play(tools.words(), lambda: tools.wait(0), tools.close)
    assert not tools.mishaps
    return did, {place: cell for place, cell in cells.items() if place[1] > 7}, end.value


def test_one_round_and_then_what_went_wrong():
    bees = {
        (0, 8): ["Rad", [], [], 0],
        (0, 9): ["Shy", ["unreadable"], ["mutation"], 0],
        (1, 9): ["Fire", [], [], 1],  # its panel doesn't open the first time
        (2, 8): ["Cool", ["beequip"], ["beequip"], 0],
        (2, 9): ["Bear", [], ["beequip"], 0],  # the text about it came without the rest
        (3, 8): ["Demo", ["mutation"], ["mutation"], 0],
        (3, 9): ["Lion", ["unreadable"], [], 9],  # nothing works
        (4, 8): ["Honey", [], [], 0],
        (4, 9): ["Riley", [], [], 0],
    }  # there is no bee in 1 8
    did, cells, end = collect(bees)
    first = [f"{what} {column} {row}" for column, row in [(0, 8), (0, 9), (1, 8), *list(bees)[2:]] for what in ("point", "open")]
    first.remove("open 1 8")
    assert did[: len(first)] == first
    assert did[len(first) :] == ["point 3 9", "open 3 9", "point 1 9", "open 1 9", "stickers", "case", "equipment", "storage"]
    assert {place: cell.get("Bee") for place, cell in cells.items()} == {place: bee[0] for place, bee in bees.items()} | {(3, 9): "?"}
    assert {place for place, cell in cells.items() if cell.get("Bond")} == set(bees) - {(3, 9)}
    assert {place: cell["Beequip"] for place, cell in cells.items() if cell.get("Beequip")} == {(2, 8): "Beret", (2, 9): "Kazoo"}
    assert cells[2, 8]["Modifiers"] == cells[2, 9]["Modifiers"] == ["screen"]
    assert cells[0, 9]["Mutation"] == "+2 Attack" and cells[3, 8]["Mutation"] == "+1 Energy"
    assert (end.ok, end.title, end.detail) == (True, "Finished inspecting your hive", "1 couldn't be read, see the ?")


def test_the_tags_of_the_last_bee_do_not_count():
    """With a slow game those are still there for a moment when the panel of the next bee opens."""
    both = ["mutation", "beequip"]
    bees = {
        (0, 8): ["Puppy", both, both, 0],
        (0, 9): ["Spicy", ["mutation"], ["mutation"], 0, 5, both],
        (1, 9): ["Fire", [], [], 0, 5, ["mutation"]],
        (2, 9): ["Rage", ["unreadable"], ["mutation"], 0, 5, both],
    }
    did, cells, end = collect(bees)
    assert [one for one in did if one.startswith("open")] == ["open 0 8", "open 0 9", "open 1 9", "open 2 9"]  # and nothing again
    assert {place: (cell["Mutation"], cell["Beequip"]) for place, cell in cells.items()} == {
        (0, 8): ("+1 Energy", "Beret"), (0, 9): ("+1 Energy", ""), (1, 9): ("", ""), (2, 9): ("+2 Attack", ""),
    }  # fmt: skip
    assert "Modifiers" not in cells[0, 9] and (end.ok, end.detail) == (True, "")


@pytest.mark.parametrize("part, words", [("collect_stickers", "not all stickers could be read"), ("case_beequips", "your Beequip Case couldn't be read"), ("storage_beequips", "the Beequip Storage couldn't be read"), ("equipment_problems", "not all stats could be read")])
def test_what_it_says_when_a_part_did_not_work(part, words):
    did, cells, end = collect({(0, 8): ["Rad", [], [], 0]}, f"book_opened = True\ndef {part}():\n    return {[words] if part == 'equipment_problems' else False}")
    assert (end.ok, end.title, end.detail) == (True, "Finished inspecting your hive", words) and cells[0, 8]["Bee"] == "Rad"


@pytest.mark.parametrize("different, title", [
    ("def find_hive():\n    return None", "Couldn't find the bees on your screen."),
    ("", "Couldn't read your bees."),
])  # fmt: skip
def test_the_stickers_do_not_need_the_hive(different, title):
    """When the hive doesn't work out, it does everything that doesn't need that anyway, and then it says what went wrong."""
    did, cells, end = collect({}, different)
    assert did[-3:] == ["stickers", "case", "equipment"] and (end.ok, end.title) == (False, title)
    assert not any(cell.get("Bee") for cell in cells.values())
