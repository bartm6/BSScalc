"""Reading the honey counter, and keeping the readings."""
from bbscalc.honey import Diary, number_in, without_misreads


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
