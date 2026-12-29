"""The right side of the window: the card of the bee that you clicked, with its beequip, or a list to choose from."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from .cards import BeeCard, BeequipCard, Card
from .draw import as_list
from .facts import BEEQUIPS, BEES, MUTATIONS, with_step
from .hive import Hive
from .pickers import BeePicker, BeequipPicker, MutationPicker

GAP = 22  # between the two cards, at 150%


class Side(QWidget):
    """Shows what the hive has in the selected cell, and puts back what you change."""

    def __init__(self, hive: Hive) -> None:
        super().__init__()
        self.hive = hive
        self.bee, self.beequip = BeeCard(self), BeequipCard(self)
        self.pickers: dict[str, Card] = {"bee": BeePicker(self), "mutation": MutationPicker(self), "beequip": BeequipPicker(self)}
        self._choosing = ""  # which of the lists is open
        self.editing = False  # whether the card shows its tab Edit
        self._with_beequip = False  # whether you clicked the beequip of the bee, to see its card too
        self._level = 15  # a new bee starts with the level that you used last
        self.corner = QSize(0, 0)  # how big the button in the top right corner is
        self.setMinimumWidth(300)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        hive.picked.connect(self.open)
        hive.changed.connect(self.refresh)
        self.bee.clicked.connect(self._on_bee)
        self.bee.typed.connect(self._on_level)
        self.beequip.clicked.connect(self._on_beequip)
        self.beequip.typed.connect(self._on_bonus)
        self.pickers["bee"].clicked.connect(self._on_new_bee)
        self.pickers["mutation"].clicked.connect(self._on_new_mutation)
        self.pickers["beequip"].clicked.connect(self._on_new_beequip)

    # ---------------------------------------------------------- what is open

    @property
    def values(self) -> dict:
        return self.hive.cells.get(self.hive.selected, {})

    def open(self, cell: tuple[int, int] | None) -> None:
        """Show a cell of the hive, or nothing."""
        self.bee.stop_asking()  # what you were typing belongs to the bee before it
        self.beequip.stop_asking()
        self.hive.select(cell)
        self._with_beequip = False
        self._choosing = "bee" if cell and not self.values.get("Bee") else ""
        if cell is None:
            self.editing = False  # the next card starts with its numbers again
        self.refresh()

    def edit(self, on: bool) -> None:
        """Show the tab Edit of the card, or the one with the numbers."""
        if on != self.editing:
            self.bee.stop_asking()
            self.beequip.stop_asking()
            self.editing = on
            self.refresh()

    def close_one(self) -> None:
        """Close what you opened last."""
        if self._choosing and self.values:
            self._choose("")
        elif self._with_beequip:
            self._show_beequip(False)
        else:
            self.open(None)

    def _show_beequip(self, on: bool) -> None:
        self._with_beequip = on
        self.refresh()

    def _choose(self, what: str) -> None:
        self._choosing = what
        self.refresh()

    def _change(self, **values) -> None:
        if self.values:
            self.hive.change(self.hive.selected, **values)

    def refresh(self) -> None:
        values, cell = self.values, self.hive.selected
        if cell is None or not values and self._choosing != "bee":
            self._choosing = ""
        shown = []
        if self._choosing:
            shown = [self.pickers[self._choosing]]
        elif values.get("Level"):
            shown = [self.bee, self.beequip] if self._with_beequip and values.get("Beequip") else [self.bee]
        combos = [(c.title, list(c.texts)) for c in self.hive.combos if cell in c.cells]
        for card in (self.bee, self.beequip, *self.pickers.values()):
            if card not in shown and card.isAncestorOf(self.focusWidget() or self):
                self.setFocus()  # otherwise a button at the bottom gets it
            if card in shown:
                card.put(values | {"Combos": combos, "Type": values.get("Type") or BEES.get(values.get("Bee"), "")})
            card.setVisible(card in shown)
        self.bee.changing = self.beequip.changing = self.editing
        self._arrange(shown)
        self.update()

    # ---------------------------------------------------------- places

    def resizeEvent(self, _) -> None:
        self.refresh()

    def _arrange(self, shown: list[Card]) -> None:
        """The cards are in the middle of the height, but never behind the button in the corner."""
        if not shown:
            return
        rooms = [card.room() for card in shown]
        k, places = self._places(rooms, 1)
        corner = QRectF(self.width() - self.corner.width() - 10, 0, self.corner.width() + 10, self.corner.height() + 10)
        if any(corner.intersects(QRectF(x, y, w * k, h * k)) for (x, y), (w, h) in zip(places, rooms)):
            k, places = self._places(rooms, corner.height())
        for card, (x, y) in zip(shown, places):
            card.fit(k, x, y)

    def _places(self, rooms: list[tuple[float, float]], top: float) -> tuple[float, list[tuple[float, float]]]:
        """The size and the places of the cards, with nothing above `top`. The beequip goes below the bee, or next to it
        when it gets bigger there."""
        width, height = self.width() - 2, self.height() - 1 - top
        gaps = GAP * (len(rooms) - 1)
        below = min(1 / 1.5, width / max(w for w, _ in rooms), height / (sum(h for _, h in rooms) + gaps))
        beside = min(1 / 1.5, width / (sum(w for w, _ in rooms) + gaps), height / max(h for _, h in rooms))
        middle = lambda high: max(top, (self.height() - high) / 2)
        places = []
        if below >= beside * 0.98:
            y = middle((sum(h for _, h in rooms) + gaps) * below)
            for w, h in rooms:
                places.append((1 + max(0, (rooms[0][0] - w) * below), y))  # it lines up with the yellow panel of the bee
                y += (h + GAP) * below
            return below, places
        x = 1.0
        for w, h in rooms:
            places.append((x, middle(h * beside)))
            x += (w + GAP) * beside
        return beside, places

    def paintEvent(self, _) -> None:
        if self._choosing or self.values.get("Level"):
            return
        p = QPainter(self)
        p.setPen(QColor(theme.INK))
        p.setFont(theme.font(20))
        words = "Click a bee to see its card." if self.hive.cells else "Press Collect data to read your own hive,\nor click a slot to fill it in yourself."
        p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, words)

    # ---------------------------------------------------------- what you click on

    def _on_bee(self, part: str) -> None:
        values = self.values
        if part == "close":
            self.open(None)
        elif part in ("numbers", "change"):
            self.edit(part == "change")
        elif part == "show":
            self._show_beequip(not self._with_beequip)
        elif part in ("-level", "+level"):
            self._on_level("", str(int(values["Level"]) + (1 if part[0] == "+" else -1)))
        elif part == "type:level":
            self.bee.ask(part, str(values["Level"]))
        elif part == "gifted":
            self._change(Gifted="" if values.get("Gifted") else "yes")
        elif part in ("-mutation", "+mutation"):
            self._change(Mutation=with_step(str(values["Mutation"]), 1 if part[0] == "+" else -1))
        elif part in ("mutation", "beequip"):
            self._choose(part)
        elif part == "other":
            self._choose("bee")
        elif part == "remove":
            cell = self.hive.selected
            self.open(None)
            self.hive.remove(cell)

    def _on_level(self, _, text: str) -> None:
        if text.isdigit():
            self._level = min(25, max(1, int(text)))
            self._change(Level=self._level)

    def _on_beequip(self, part: str) -> None:
        bonuses = list(as_list(self.values.get("Modifiers")))
        name, _, rest = part.partition(":")
        if part == "close":
            self._show_beequip(False)
        elif part == "beequip":
            self._choose("beequip")
        elif part == "off":
            self._take_off()
        elif name == "stars":
            now = str(self.values.get("Potential", ""))
            self._change(Potential="0/5" if rest == "1" and now == "1/5" else f"{rest}/5")
        elif name in ("-bonus", "+bonus"):
            bonuses[int(rest)] = with_step(str(bonuses[int(rest)]), 1 if name[0] == "+" else -1)
            self._change(Modifiers=bonuses)
        elif name == "drop":
            del bonuses[int(rest)]
            self._change(Modifiers=bonuses)
        elif name == "type":
            self.beequip.ask(part, str(bonuses[int(rest.split(":")[1])]), 24)
        elif name == "add":
            bonus = next((b for b in BEEQUIPS[self.values["Beequip"]].bonuses if b.title == rest), None)
            self._change(Modifiers=bonuses + [bonus.text() if bonus else rest])  # it can be one of several abilities

    def _on_bonus(self, part: str, text: str) -> None:
        bonuses, number = list(as_list(self.values.get("Modifiers"))), int(part.split(":")[2])
        if number < len(bonuses):
            bonuses[number : number + 1] = [text[:80]] if text else []
            self._change(Modifiers=bonuses)

    # ---------------------------------------------------------- what you choose from a list

    def _on_new_bee(self, bee: str) -> None:
        if bee == "close":
            self.close_one()
            return
        cell, before = self.hive.selected, self.values
        self._choosing = ""
        if before.get("Bee") == bee:
            self.refresh()
            return
        # the numbers belonged to the bee before it
        kept = {k: before[k] for k in ("Level", "Gifted", "Mutation") if before.get(k)}
        new = {"Level": self._level, "Gifted": "", "Mutation": ""} | kept | {"Bee": bee}
        self.editing = True  # there are no numbers of it, but you can choose its level and the rest
        self.hive.fill({**self.hive.without_combos(cell), cell: new}, {cell})

    def _on_new_mutation(self, number: str) -> None:
        self._choosing = ""
        if number == "close":
            self.refresh()
        else:
            self._change(Mutation="" if number == "none" else MUTATIONS[int(number)].text())

    def _on_new_beequip(self, name: str) -> None:
        self._choosing = ""
        if name == "close" or name == self.values.get("Beequip"):
            self.refresh()
            return
        self._take_off()
        new = BEEQUIPS[name]
        self._with_beequip = True
        self._change(
            Beequip=name, BeequipLevel=new.level, BeequipColor=new.color, BeequipLimit=new.limit, Potential="5/5",
            BeequipTag="Beesmas" if new.beesmas else "", OnlyFor=list(new.bees), Needs=new.needs, Modifiers=[],
        )  # fmt: skip

    def _take_off(self) -> None:
        self._with_beequip = False
        cell = self.hive.selected
        about = ("Beequip", "Potential", "OnlyFor", "Needs", "Modifiers", "Waxes", "WaxKinds")
        rest = {k: v for k, v in self.values.items() if not k.startswith("Beequip") and k not in about}
        self.hive.fill({**self.hive.cells, cell: rest}, {cell})
