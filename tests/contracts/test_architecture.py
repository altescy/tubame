"""Protect the direction of dependencies across package boundaries."""

import ast
from importlib import import_module
from pathlib import Path

import tubame

PACKAGE = Path(tubame.__file__).parent
UNIT = Path(__file__).resolve().parents[1] / "unit"

# Allowed first-level siblings. Intra-package imports are local implementation details.
DEPENDENCIES: dict[str, set[str]] = {
    "_input": set(),
    "style": set(),
    "layout": set(),
    "_command": set(),
    "_subscription": set(),
    "testing": {"_app", "_input", "_subscription", "layout"},
    "_scope": {"_command", "_subscription", "_view"},
    "_work": {"_command", "_subscription"},
    "_events": set(),
    "_render": {"style", "layout"},
    "_view": {"_input", "_events", "_render", "layout", "style"},
    "_content": {"style", "_view"},
    "_widgets": {"_view", "style", "_input"},
    "_app": {"_subscription", "_input", "_command", "_view", "style", "layout", "_render", "_events", "_runtime"},
    "_terminal": {"_input", "_events", "_render", "style"},
    "_runtime": {"layout", "_work", "_input", "_command", "_app", "_events", "_terminal"},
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
            if owner in ("_widgets", "_content") and isinstance(node, ast.Attribute):
                # Public views must not expose a shortcut into private routing or geometry.
                assert node.attr not in {"_routes", "_project", "_has_focus"}, (path, node.attr)
            if isinstance(node, ast.Import):
                assert all(item.name.split(".")[0] != "tubame" for item in node.names), path
            if not isinstance(node, ast.ImportFrom):
                continue
            if not node.level:
                assert (node.module or "").split(".")[0] != "tubame", path
                continue
            if owner in ("_widgets", "_content") and node.level == 2:
                assert node.module in DEPENDENCIES[owner], path
                source = import_module(f"tubame.{node.module}")
                for item in node.names:
                    assert item.name in tubame.__all__, path
                    assert getattr(source, item.name) is getattr(tubame, item.name), (path, item.name)
            if node.level < len(path.parts):
                continue
            targets = {node.module.split(".")[0]} if node.module else {item.name for item in node.names}
            assert targets <= DEPENDENCIES[owner] | {owner}, (path, targets)


def test_example_boundaries() -> None:
    """Keep the learning paths self-contained and framework tests independent."""
    root = Path(__file__).resolve().parents[2]
    for suite in ("unit", "integration"):
        for path in (root / "tests" / suite).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    assert (node.module or "").split(".")[0] != "examples", path
                elif isinstance(node, ast.Import):
                    assert all(alias.name.split(".")[0] != "examples" for alias in node.names), path
    projects = {p.parent.name for p in (root / "examples").glob("*/pyproject.toml")}
    assert {"counter", "gallery", "workbench", "pulse", "review"} <= projects
    for package in projects:
        folder = root / "examples" / package
        source = folder / "src" / package
        assert (source / "__main__.py").is_file()
        assert (source / "main.py").is_file()
        assert (folder / "uv.lock").is_file()
        assert "python -m " + package in (folder / "README.md").read_text()
        assert any((folder / "tests").glob("test_*.py"))
