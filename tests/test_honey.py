"""Reading the honey counter, and keeping the readings."""
from bbscalc.honey import Diary, number_in, without_misreads
from bbscalc.honey_tab import _steps, _thin, on_side, runs_of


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


def test_when_you_were_not_playing():
    readings = [(i * 30.0, i) for i in range(10)] + [(5000 + i * 30.0, 50 - i) for i in range(10)]
    assert [len(run) for run in runs_of(readings)] == [10, 10] and runs_of([]) == []
    many = [(i * 30.0, 10**9 + i % 7 - (10**8 if i == 500 else 0)) for i in range(5000)]
    few = _thin(many, 3000)
    assert len(few) <= 4 * 51 and few[0] == many[0] and few[-1] == many[-1] and many[500] in few and few == sorted(few)
