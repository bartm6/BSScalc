"""The macro that is in the program, and what a macro isn't allowed to do."""
import pytest

from bbscalc import files
from bbscalc.macro import Macro, NotAMacro
from bbscalc.tools import Tools


def test_the_macro_is_fine():
    Macro(files.built_in(), Tools.names())


@pytest.mark.parametrize("line", ["import os", "open('a')", "().__class__", "look().pixels", "unknown_word()", "while"])
def test_a_macro_can_only_use_its_own_words(line):
    with pytest.raises(NotAMacro):
        Macro(f"# BBScalc\n{line}\n", Tools.names())


def test_another_file_is_not_a_macro():
    with pytest.raises(NotAMacro):
        Macro("print('hello')", Tools.names())
