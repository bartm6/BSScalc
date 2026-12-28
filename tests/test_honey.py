"""Reading the honey counter, and keeping the readings."""
from bbscalc.honey import Diary, number_in, without_misreads
from bbscalc.honey_tab import _between, _steps, _thin, on_side, runs_of


def test_numbers():
    for text, honey in {
        "41,393,221,977 (+17,372/sec)": 41_393_221_977,
        "0": 0,
        "950": 950,
        "12,34": None,
        "41,393,221,97": None,
        "800,500 ##": None,
        "Honey": None,
        "": None,
    }.items():
        assert number_in(text) == honey, text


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
    for low, high, names in (
        (156_290_000_000, 157_075_000_000, ["156.2B", "156.4B", "156.6B", "156.8B", "157.0B", "157.2B"]),
        (40_000_000_000, 594_000_000_000, ["0", "200B", "400B", "600B"]),
        (0, 0, ["0", "25", "50", "75", "100"]),
        (900, 9_000, ["0", "2.5K", "5.0K", "7.5K", "10.0K"]),
    ):
        assert on_side(_steps(*_between(low, high))) == names
    for honey in (1, 99, 10_000, 1_234_567, 157_075_720_307, 9_999_999_999_999, 3 * 10**15):
        steps = _steps(*_between(honey, honey))
        assert steps[0] <= honey <= steps[-1] and 2 <= len(steps) <= 8 and len(set(on_side(steps))) == len(steps)


def test_when_you_were_not_playing():
    readings = [(i * 30.0, i) for i in range(10)] + [(5000 + i * 30.0, 50 - i) for i in range(10)]
    assert [len(run) for run in runs_of(readings)] == [10, 10] and runs_of([]) == []
    many = [(i * 30.0, 10**9 + i % 7 - (10**8 if i == 500 else 0)) for i in range(5000)]
    few = _thin(many, 3000)
    assert len(few) <= 4 * 51 and few[0] == many[0] and few[-1] == many[-1] and many[500] in few and few == sorted(few)
