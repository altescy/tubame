"""Protect the direction of dependencies across package boundaries."""

import ast
from pathlib import Path

import tubame

PACKAGE = Path(tubame.__file__).parent
UNIT = Path(__file__).resolve().parents[1] / "unit"

# Allowed first-level siblings. Intra-package imports are local implementation details.
DEPENDENCIES: dict[str, set[str]] = {
    "events": set(),
    "style": set(),
    "layout": set(),
    "command": set(),
    "subscription": set(),
    "_work": {"command", "subscription"},
    "_events": set(),
    "_render": {"style", "layout"},
    "view": {"events", "_events", "_render", "layout", "style"},
    "content": {"style", "view"},
    "widgets": {"view", "style", "events"},
    "app": {"subscription", "events", "command", "view", "style", "layout", "_render", "_events", "_runtime"},
    "_terminal": {"events", "_events", "_render", "style"},
    "_runtime": {"_work", "events", "command", "app", "_events", "_terminal"},
}


def test_module_ownership_and_unit_paths() -> None:
    for file in PACKAGE.rglob("*.py"):
        relative = file.relative_to(PACKAGE)
        if relative.name == "__init__.py":
            continue
        owner = relative.with_suffix("").parts[0]
        assert owner in DEPENDENCIES, relative
        # Event records contain no logic; their behavior belongs to the driver tests.
        if owner != "_events":
            assert (UNIT / relative.parent / f"test_{relative.name}").is_file(), relative


def test_internal_imports() -> None:
    for file in PACKAGE.rglob("*.py"):
        path = file.relative_to(PACKAGE).with_suffix("")
        if path.parts == ("__init__",):
            continue
        owner = path.parts[0]
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert all(item.name.split(".")[0] != "tubame" for item in node.names), path
            if not isinstance(node, ast.ImportFrom):
                continue
            if not node.level:
                assert (node.module or "").split(".")[0] != "tubame", path
                continue
            if owner in ("widgets", "content") and node.level == 2:
                assert node.module in DEPENDENCIES[owner], path
                assert all(item.name in tubame.__all__ for item in node.names), path
            if node.level < len(path.parts):
                continue
            targets = {node.module.split(".")[0]} if node.module else {item.name for item in node.names}
            assert targets <= DEPENDENCIES[owner] | {owner}, (path, targets)
