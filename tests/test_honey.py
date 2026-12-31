"""Reading the honey counter, keeping the readings, and what is next to the graph and below it."""
import time

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import QApplication

from hivehub import theme
from hivehub.honey import SIDES, Diary, number_in, scale_of, without_misreads
from hivehub.honey_tab import Graph, _steps, _thin, day, on_side, runs_of, spans


def test_numbers():
    for text, honey in {
        "12,345,678,901 (+23,456/sec)": 12_345_678_901,
        "0": 0,
        "950": 950,
        "12,34": None,
        "12,345,678,90": None,
        "800,500 ##": None,
        "Honey": None,
        "": None,
    }.items():
        assert number_in(text) == honey, text


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 1.75, 2])
@pytest.mark.parametrize("wide", [1280, 1920, 3440, 3840])
def test_how_big_the_game_draws_its_texts(scale, wide):
    """Also when Windows says something else. The dark fields behind the honey and the pollen show it."""
    top = np.full((240, wide, 3), (190, 150, 90), np.uint8)
    for around, colour in ((9, (225, 225, 225)), (0, (60, 45, 40))):
        for left, right in wide / 2 + SIDES.reshape(2, 2) * scale + np.array([-around, around]) * scale:
            top[round(22 * scale - around) : round(56 * scale + around), max(0, round(left)) : round(right)] = colour
    for windows in (1, 1.25, 1.5, 2, 3):
        assert scale_of(top, windows) == scale
        assert scale_of(np.full_like(top, 90), windows) == windows  # something else is in front of it


def test_the_diary(tmp_path):
    diary = Diary(tmp_path / "honey.txt")
    assert diary.add(1_000_000, 100) and diary.add(1_200_000, 130)
    assert not diary.add(1_200_000, 131), "the same number right after it isn't news"
    assert not diary.add(5, 160), "such a big jump has to be seen twice"
    assert diary.add(1_300_000, 190)
    assert [honey for _, honey in Diary(tmp_path / "honey.txt").readings] == [1_000_000, 1_200_000, 1_300_000]


def test_misreads_are_left_out():
    readings = [(0, 800_500_000_000), (30, 800_500), (60, 800_600_000_000)]
    assert [honey for _, honey in without_misreads(readings)] == [800_500_000_000, 800_600_000_000]


def test_the_numbers_next_to_the_graph():
    for honey, names in (
        (610_000_000_000, ["0", "100B", "200B", "300B", "400B", "500B", "600B", "700B"]),
        (190_000_000_000, ["0", "50B", "100B", "150B", "200B"]),
        (199_000_000_000, ["0", "50B", "100B", "150B", "200B", "250B"]),
        (9_000, ["0", "2K", "4K", "6K", "8K", "10K"]),
        (0, ["0", "20", "40", "60", "80", "100", "120"]),
    ):
        assert on_side(_steps(honey)) == names, honey
    for honey in (1, 99, 10_000, 1_234_567, 246_813_579_024, 9_999_999_999_999, 3 * 10**15):
        steps = _steps(honey)
        assert steps[0] == 0 and 4 <= len(steps) <= 9 and len(set(on_side(steps))) == len(steps)
        assert steps[-1] - honey > 0.14 * steps[1]  # the line never touches the top


@pytest.mark.parametrize("ago, wide, amount, last", [
    (6, 1200, 7, "Tue 29 Dec"), (6, 700, 7, "29 Dec"), (2, 1200, 3, "Tue 29 Dec"), (0, 1200, 1, "Tue 29 Dec"), (14, 1200, 15, "29 Dec"),
    (29, 1200, 15, "29 Dec"), (100, 1200, 15, "29 Dec"), (200, 1200, 15, "29 Dec"), (500, 1200, 17, "Dec 2026"), (3000, 1200, 17, "Dec 2026"),
])  # fmt: skip
def test_the_days_below_the_graph(ago, wide, amount, last):
    """In days, and never in hours. When there are too many of them it's one in a few days, and later the months."""
    now = time.mktime((2026, 12, 29, 15, 14, 0, 0, 0, -1))
    start = day(now, -ago) + 3 * 3600
    found = spans(start, now, wide)
    assert len(found) == amount and found[-1].words == last and found[-1].end == now
    assert len({one.words for one in found}) == amount and found[0].start >= start
    for one in found:
        starts = time.localtime(one.start)
        assert one.start == start or starts[3:6] == (0, 0, 0)
        assert f"{starts.tm_mday} {time.strftime('%b', starts)}" in one.words or time.strftime("%b %Y", starts) == one.words
        assert one.start < one.end <= day(one.start, 1) or "20" in one.words
    each = [(b.start - a.start) / (now - start) * wide for a, b in zip(found, found[1:])]
    assert all(room > 58 for room in each[1:]), "there is room for all those names"


def test_the_clock_changes():
    """In the night that the clock goes back or forward, a day still starts at midnight."""
    for month, date in ((3, 27), (10, 23)):
        noon = time.mktime((2026, month, date, 12, 0, 0, 0, 0, -1))
        for further in range(-3, 5):
            starts = time.localtime(day(noon, further))
            assert starts[3:6] == (0, 0, 0) and time.localtime(day(noon, further) - 1)[2] != starts[2]


def test_when_you_were_not_playing():
    readings = [(i * 30.0, i) for i in range(10)] + [(5000 + i * 30.0, 50 - i) for i in range(10)]
    assert [len(run) for run in runs_of(readings)] == [10, 10] and runs_of([]) == []
    many = [(i * 30.0, 10**9 + i % 7 - (10**8 if i == 500 else 0)) for i in range(5000)]
    few = _thin(many, 3000)
    assert len(few) <= 4 * 51 and few[0] == many[0] and few[-1] == many[-1] and many[500] in few and few == sorted(few)


def test_the_ball_is_only_there_with_the_mouse(app):
    """It shows which moment it's about, so not at the end of the line."""
    graph, now = Graph(), time.time()
    graph.resize(700, 400)
    graph.put([(now - 1800, 10_000_000), (now - 900, 40_000_000), (now - 60, 50_000_000)], now - 3600, now, False)
    graph.show()

    def ball() -> list[tuple[int, int]]:
        image, gold = graph.grab().toImage(), QColor(theme.GOLD).rgb()
        k = image.width() // graph.width()
        return [(x, y) for x in range(graph.width()) for y in range(graph.height()) if image.pixel(x * k, y * k) == gold]

    assert ball() == []
    for at, honey in graph.points:
        there = graph.place(at, honey)
        mouse, none = QPointF(there.x(), 200), Qt.MouseButton.NoButton
        QApplication.sendEvent(graph, QMouseEvent(QEvent.Type.MouseMove, mouse, graph.mapToGlobal(mouse), none, none, Qt.KeyboardModifier.NoModifier))
        found = ball()
        assert len(found) > 20 and all(abs(x - there.x()) < 8 and abs(y - there.y()) < 8 for x, y in found)
    graph.leaveEvent(None)
    assert ball() == []
    graph.close()
