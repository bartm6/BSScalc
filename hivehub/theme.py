"""Colours, fonts and the look of the window. All of it is measured on the menus of the game itself."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPainterPath, QPalette, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

INK = "#1B2A35"  # text
YELLOW, BODY = "#FFE85D", "#FFEA6D"  # the title of a bee panel, and the rest of it
TABS = "#FFEA6D", "#FFD884", "#DDE79A", "#B9E2D2", "#FFCBA0"  # the tabs Hive, Collectables, Character, Market and User, and their pages
ALBUM, MOSS, SLATE = "#D9CD43", "#BECBAE", "#8B9EAB"  # behind the stickers, the equipment and the beequips
# The tabs inside of a tab have almost the same colour as that one.
IN_COLLECTABLES = "#F8CC7C", "#F4C26E", "#EFB866"  # Hive combos, Stickers and Beequips
IN_CHARACTER = "#D3DE8C", "#C9D47E"  # Equipment and Honey
IN_MARKET = "#AEDBC9", "#A3D3C0", "#98CBB7"  # Stickers, Beequips and Your offers
IN_USER = "#F8BE95", "#F3B187"  # Beequips and Stickers
EDGE = "#615833"  # the lines around everything
OLIVE = "#8F8343"  # a tab that isn't open, and behind what you can change of a bee
OLIVE_EDGE = "#3A3620"  # around white letters on it
MENU, MENU_EDGE = "#A8B8C3", "#7E8D98"  # the menus at the left side of the game
BOX, STRIPE = "#D2E6F3", "#B2C5D0"  # the light boxes in a menu, and the darker stripes in those
SOFT = "#44545F"  # quieter text in a box
BOARD = "#9BCDD1"  # behind the hive
GROUP = "#F5F3D8"  # the bar above cards that belong together
GOLD, GOLD_DEEP = "#F2A50F", "#B9730A"  # the wood of the hive
FAINT = "#8C9AA4"  # can't be used right now
RED, BLUE = "#C8372D", "#3B82DC"  # the messages of the game


def font(size: float) -> QFont:
    return game_font("title", size)


GAME = {"title": "Bee Overpass", "code": "Bee Inconsolata", "plain": "Source Sans Pro", "bold": "Source Sans Pro", "text": "Bee Sans"}


def game_font(kind: str, size: float) -> QFont:
    """The fonts that look like the ones in the game."""
    f = QFont(GAME[kind])
    f.setPixelSize(max(1, round(size)))
    f.setBold(kind in ("bold", "text"))
    return f


def hexagon(centre: QPointF, height: float) -> QPainterPath:
    """A honeycomb cell with its point up."""
    r = height / 2
    corners = [
        QPointF(centre.x() + r * math.sin(math.radians(a)), centre.y() - r * math.cos(math.radians(a)))
        for a in range(0, 360, 60)
    ]
    path = QPainterPath()
    path.addPolygon(QPolygonF(corners))
    path.closeSubpath()
    return path


def draw_logo(p: QPainter, middle: QPointF, size: float) -> None:
    """A cell of the hive that is half full of honey."""
    p.fillPath(hexagon(middle, size * 0.98), QColor(EDGE))
    p.fillPath(hexagon(middle, size * 0.86), QColor(GOLD))
    inside = hexagon(middle, size * 0.64)
    p.fillPath(inside, QColor("#6E4A12"))
    p.save()
    p.setClipPath(inside)
    p.fillRect(QRectF(middle.x() - size, middle.y() - size * 0.08, size * 2, size), QColor(YELLOW))
    p.restore()


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        picture = QPixmap(size, size)
        picture.fill(Qt.GlobalColor.transparent)
        p = QPainter(picture)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_logo(p, QPointF(size / 2, size / 2), size)
        p.end()
        icon.addPixmap(picture)
    return icon


def dress(app: QApplication) -> None:
    """Give the program its look. The same on Windows 10 and 11, in light and dark mode."""
    for file in sorted((Path(__file__).parent / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))
    app.setStyle("Fusion")
    app.setFont(font(16))
    app.setWindowIcon(app_icon())
    palette, role = QPalette(), QPalette.ColorRole
    for part, colour in (
        (role.Window, BODY), (role.Base, "#FFFFFF"), (role.AlternateBase, BOX), (role.Button, "#FFFFFF"), (role.Text, INK),
        (role.WindowText, INK), (role.ButtonText, INK), (role.Highlight, "#F2C94C"), (role.HighlightedText, INK),
    ):  # fmt: skip
        palette.setColor(part, QColor(colour))
    for part in (role.Text, role.ButtonText, role.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, part, QColor(FAINT))
    app.setPalette(palette)
    app.setStyleSheet(_SHEET)


_SHEET = f"""
QWidget {{ color: {INK}; }}
#quiet {{ color: {SOFT}; }}
QToolTip {{ background: #12110A; border: 2px solid {EDGE}; color: #FFF5E1; padding: 5px 8px; font-size: 15px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: {STRIPE}; border: 2px solid {EDGE}; width: 26px; margin: 0 0 0 10px; }}
QScrollBar::handle:vertical {{ background: #EEF2F5; border-radius: 3px; min-height: 40px; margin: 1px; }}
QScrollBar::handle:vertical:hover {{ background: white; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent; border: 0; height: 0;
}}
"""
