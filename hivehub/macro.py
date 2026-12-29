"""Macro files: small scripts that say what to do in the game.

A macro looks like Python, but it can only use the words from tools.py and the few below. Everything
else is refused before it starts. So a macro can press keys, move the mouse and look at the Roblox
window, and it can't get to anything else on the computer.
"""
from __future__ import annotations

import ast
import re
from typing import Callable

FIRST_LINE = "# HiveHub"

_PARTS = (
    ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.If, ast.While, ast.For, ast.Break, ast.Continue, ast.Pass,
    ast.FunctionDef, ast.Return, ast.Global, ast.arguments, ast.arg, ast.Call, ast.keyword, ast.Name, ast.Load,
    ast.Store, ast.Constant, ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.UnaryOp,
    ast.Not, ast.USub, ast.BoolOp, ast.And, ast.Or, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.IfExp, ast.List, ast.Tuple, ast.Dict, ast.Subscript, ast.Slice,
    ast.Attribute, ast.JoinedStr, ast.FormattedValue, ast.ListComp, ast.GeneratorExp, ast.comprehension, ast.Lambda,
)  # fmt: skip
_PLAIN = {
    f.__name__: f
    for f in (
        range, len, min, max, abs, round, int, float, str, bool, list, dict, sorted, reversed, sum, any, all,
        enumerate, zip,
    )
}  # fmt: skip
_AFTER_A_DOT = set(
    "text x y w h lower upper title strip split splitlines startswith endswith replace find count join append extend "
    "insert pop remove index sort reverse copy get items keys values update isdigit name stacked".split()
)


class NotAMacro(ValueError):
    """The file can't be used. The message says why."""


class Macro:
    def __init__(self, text: str, words: set[str]) -> None:
        """Checks the text. `words` are the names of everything in tools.py."""
        self.text = text.replace("\r\n", "\n").lstrip("\ufeff")
        if not self.text.startswith(FIRST_LINE):
            raise NotAMacro("It isn't a macro for HiveHub.")
        name = re.search(r"^# name: *(.+?) *$", self.text, re.M)
        self.name = name[1][:60] if name else "Macro"
        try:
            tree = ast.parse(self.text)
        except (SyntaxError, ValueError) as problem:
            raise NotAMacro(f"There's a mistake in line {getattr(problem, 'lineno', None) or 1}.") from None
        _check(tree, words)
        self._code = compile(ast.fix_missing_locations(_Stoppable().visit(tree)), "<macro>", "exec")

    def play(self, words: dict, moment: Callable[[], object], after: Callable[[], object] = lambda: None) -> None:
        """Run it. `moment` is called again and again, so that it can always be stopped, and `after` when it's done.

        Everything that it remembered is gone right after that, also all pictures.
        """
        remembered = {"__builtins__": {}} | _PLAIN | words | {"_moment": moment}
        try:
            exec(self._code, remembered)
        finally:
            after()
            remembered.clear()


def line_of(problem: BaseException) -> int | None:
    """The line of the macro where something went wrong."""
    line, step = None, problem.__traceback__
    while step:
        if step.tb_frame.f_code.co_filename == "<macro>":
            line = step.tb_lineno
        step = step.tb_next
    return line


def _check(tree: ast.Module, words: set[str]) -> None:
    known, used = set(words) | set(_PLAIN), {}
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 1)
        if not isinstance(node, _PARTS) or getattr(node, "decorator_list", None):
            raise NotAMacro(f"Line {line} does something a macro can't do.")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (str, int, float, bool, type(None))):
            raise NotAMacro(f"Line {line} does something a macro can't do.")
        if isinstance(node, ast.Attribute) and (node.attr not in _AFTER_A_DOT or not isinstance(node.ctx, ast.Load)):
            raise NotAMacro(f"Line {line} does something a macro can't do.")
        names = [getattr(node, k, None) for k in ("id", "arg", "name")] + list(getattr(node, "names", []))
        if any(isinstance(n, str) and n.startswith("_") for n in names):
            raise NotAMacro(f"Line {line} does something a macro can't do.")
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                used.setdefault(node.id, line)
            else:
                known.add(node.id)
        elif isinstance(node, ast.FunctionDef):
            known.add(node.name)
        elif isinstance(node, ast.arg):
            known.add(node.arg)
    new = sorted(set(used) - known, key=used.get)
    if new:
        raise NotAMacro(f"It needs a newer version of HiveHub ({', '.join(new[:3])}, line {used[new[0]]}).")


class _Stoppable(ast.NodeTransformer):
    """Puts a check in every loop and function, so that F3 also stops a macro that goes round in circles."""

    def _add(self, node):
        self.generic_visit(node)
        node.body.insert(0, ast.Expr(ast.Call(ast.Name("_moment", ast.Load()), [], [])))
        return node

    visit_While = visit_For = visit_FunctionDef = _add
