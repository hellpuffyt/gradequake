"""Mechanical mutants of two correct scorers, so that nobody chose the defects.

Each mutant differs from the original in one syntax node: a comparison or
condition is reversed, ``and`` becomes ``or``, a number is changed by one, a string
method call is dropped, or one character of a string is deleted.
"""

import ast
import copy
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

REFERENCE = Path(__file__).with_name("reference.py")
SECOND = Path(__file__).with_name("second.py")
REVERSED: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.In: ast.NotIn, ast.NotIn: ast.In,
}  # fmt: skip


def variants(node: ast.AST) -> Iterator[ast.AST]:
    """Replacements for one node."""
    if isinstance(node, ast.Compare):
        new = copy.deepcopy(node)
        new.ops[0] = REVERSED[type(node.ops[0])]()
        yield new
    elif isinstance(node, ast.BoolOp):
        new_op = copy.deepcopy(node)
        new_op.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        yield new_op
    elif isinstance(node, ast.If):
        new_if = copy.deepcopy(node)
        new_if.test = ast.UnaryOp(ast.Not(), new_if.test)
        yield new_if
    elif isinstance(node, ast.Constant) and type(node.value) is int:
        yield ast.Constant(node.value + 1)
        yield ast.Constant(node.value - 1)
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        for i in range(len(node.value)):
            yield ast.Constant(node.value[:i] + node.value[i + 1 :])
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and not (isinstance(node.func.value, ast.Name) and node.func.value.id == "re")
    ):
        yield node.func.value


class Swap(ast.NodeTransformer):
    def __init__(self, index: int, new: ast.AST) -> None:
        self.index, self.new, self.seen = index, new, -1

    def visit(self, node: ast.AST) -> Any:
        self.seen += 1
        if self.seen == self.index:
            return self.new
        return self.generic_visit(node)


def _order(tree: ast.AST) -> list[ast.AST]:
    """Nodes in the order Swap visits them."""
    nodes = [tree]
    for child in ast.iter_child_nodes(tree):
        nodes += _order(child)
    return nodes


def mutants(source: Path) -> Iterator[tuple[str, Callable[[str, str], bool]]]:
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for scope_node in ast.walk(tree):  # a change in a docstring is not a mutant
        if isinstance(scope_node, (ast.Module, ast.FunctionDef)) and ast.get_docstring(scope_node):
            scope_node.body = scope_node.body[1:]
    programs: set[str] = set()
    names: Counter[str] = Counter()
    for index, node in enumerate(_order(tree)):
        for new in variants(node):
            changed = ast.fix_missing_locations(Swap(index, new).visit(copy.deepcopy(tree)))
            if ast.unparse(changed) in programs:
                continue  # deleting any one of four # characters gives the same program
            programs.add(ast.unparse(changed))
            scope: dict[str, Any] = {}
            try:
                exec(compile(changed, "mutant", "exec"), scope)
            except (SyntaxError, ValueError):
                continue
            before = ast.unparse(node).splitlines()[0]
            after = ast.unparse(new).splitlines()[0]
            name = f"line {getattr(node, 'lineno', 0)}: {before}  ->  {after}"
            names[name] += 1
            yield f"{name} ({names[name]})" if names[name] > 1 else name, scope["score"]
