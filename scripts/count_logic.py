"""Count executable source lines, excluding imports, comments and docstrings.

This is a transparent volume estimate, not a substitute for teacher review.
Provider wiring, CLI, visualization and tests are reported separately.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIRING = {"providers.py", "cli.py", "reporting.py", "__main__.py", "__init__.py"}
totals = {"core": 0, "wiring_and_plots": 0, "tests": 0}
for folder in (ROOT / "src/judgebias", ROOT / "tests"):
    for path in sorted(folder.glob("*.py")):
        source = path.read_text()
        tree = ast.parse(source)
        excluded = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                excluded.update(range(node.lineno, node.end_lineno + 1))
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                if isinstance(node.value.value, str):
                    excluded.update(range(node.lineno, node.end_lineno + 1))
        count = sum(bool(line.strip()) and not line.lstrip().startswith("#") and i not in excluded
                    for i, line in enumerate(source.splitlines(), 1))
        category = "tests" if folder.name == "tests" else (
            "wiring_and_plots" if path.name in WIRING else "core")
        totals[category] += count
        print(f"{category:18} {path.name:24} {count:4}")
print(totals)
