"""Constitution rule 2: a float must never touch money. This test fails the build if
any app code uses the name `float` or a float literal like 0.05."""

import ast
from pathlib import Path

SRC = Path(__file__).parent.parent / "src" / "kinsenas"


def find_floats(source: str) -> list[int]:
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id == "float":
            lines.append(node.lineno)
        elif isinstance(node, ast.Constant) and isinstance(node.value, float):
            lines.append(node.lineno)
    return lines


def test_detector_catches_floats():
    assert find_floats("x = 0.05") == [1]
    assert find_floats("def f(x: float): pass") == [1]
    assert find_floats("y = float('1')") == [1]
    assert find_floats("from decimal import Decimal\nz = Decimal('0.05')") == []


def test_app_code_has_no_floats():
    offenders = {
        str(path.relative_to(SRC)): found
        for path in SRC.rglob("*.py")
        if (found := find_floats(path.read_text(encoding="utf-8")))
    }
    assert offenders == {}, f"float found in app code (file: lines): {offenders}"
