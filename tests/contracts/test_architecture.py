"""Protect the direction of dependencies across package boundaries."""

import ast
import shutil
import subprocess
import sys
from graphlib import TopologicalSorter
from importlib import import_module
from importlib.util import resolve_name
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
    "_scope": {"_command", "_subscription", "_view"},
    "_work": {"_command", "_subscription"},
    "_events": set(),
    "_render": {"style", "layout"},
    "_view": {"_input", "_events", "_render", "layout", "style"},
    "_app": {"_subscription", "_input", "_command", "_view", "style", "layout", "_render", "_events", "_runtime"},
    "_terminal": {"_input", "_events", "_render", "style"},
    "_runtime": {"layout", "_work", "_input", "_command", "_app", "_events", "_terminal"},
}


BUILTIN: dict[str, set[str]] = {
    "layout": set(),
    "effects": set(),
    "selection": set(),
    "widgets": {"layout"},
    "content": {"layout"},
    "shortcuts": {"layout"},
}


def test_module_ownership_and_unit_paths() -> None:
    for file in PACKAGE.rglob("*.py"):
        path = file.relative_to(PACKAGE)
        if file.name == "__init__.py":
            continue
        assert path.parts[0] in {"core", "builtin", "testing"}, path
        if path.parts[0] == "core":
            assert path.with_suffix("").parts[1] in DEPENDENCIES, path
        elif path.parts[0] == "builtin":
            assert path.parts[1] in BUILTIN, path
        if file.name != "_events.py":
            assert (UNIT / path.parent / f"test_{file.name}").is_file(), path


def test_internal_imports() -> None:
    """Core owns the runtime. A builtin feature can only use public APIs outside itself."""
    for file in PACKAGE.rglob("*.py"):
        path = file.relative_to(PACKAGE).with_suffix("")
        package = ".".join(("tubame", *path.parent.parts))
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if path.parts[0] == "builtin" and isinstance(node, ast.Attribute):
                assert not node.attr.startswith("_") or node.attr.startswith("__"), (path, node.attr)
            if isinstance(node, ast.Import):
                assert all(item.name.split(".")[0] != "tubame" for item in node.names), path
            if not isinstance(node, ast.ImportFrom):
                continue
            source = resolve_name("." * node.level + (node.module or ""), package)
            if source.split(".")[0] != "tubame":
                continue
            layer = path.parts[0]
            if layer == "core":
                assert source == "tubame.core" or source.startswith("tubame.core."), (path, source)
                owner = path.parts[1]
                if owner == "__init__":
                    continue
                targets = {source.split(".")[2]} if source != "tubame.core" else {item.name for item in node.names}
                assert targets <= DEPENDENCIES[owner] | {owner}, (path, targets)
            elif layer == "testing":
                assert source.startswith(("tubame.testing.", "tubame.core.")), (path, source)
            else:
                assert layer == "builtin" and path.parts[1] in BUILTIN, path
                feature = path.parts[1]
                if source.startswith(f"tubame.builtin.{feature}."):
                    continue
                allowed = {"tubame.core", "tubame.core.layout", "tubame.core.style"}
                allowed.update(f"tubame.builtin.{name}" for name in BUILTIN[feature])
                assert source in allowed, (path, source)
                assert {item.name for item in node.names} <= set(import_module(source).__all__), (path, source)


def test_builtin_features_are_acyclic() -> None:
    assert set(TopologicalSorter(BUILTIN).static_order()) == set(BUILTIN)


def test_core_works_without_builtin(tmp_path: Path) -> None:
    """Import and drive an isolated copy containing only the core and package marker."""
    target = tmp_path / "tubame"
    shutil.copytree(PACKAGE / "core", target / "core", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(PACKAGE / "__init__.py", target / "__init__.py")
    program = """
import sys
sys.path.insert(0, ".")
from tubame.core import App, Done, Group, Pressable, Size, Text
from tubame.core.layout import Stack
view = Group(Stack("y"), Pressable("ok", Text("OK"), on_press=1))
app = App(initial=0, view=lambda _: view, update=lambda _, msg: Done(msg))
state = app.start()
assert state.lines(Size(2, 1)) == ("OK",)
assert app.key(state, "\\r") == Done(1)
assert "tubame.builtin" not in sys.modules
"""
    subprocess.run([sys.executable, "-IS", "-c", program], cwd=tmp_path, check=True)


def test_core_unit_tests_are_independent() -> None:
    for file in (UNIT / "core").rglob("*.py"):
        assert "tubame.builtin" not in file.read_text(), file


def test_checklist_uses_only_core_and_the_standard_library() -> None:
    source = PACKAGE.parents[1] / "examples/gallery/src/gallery/checklist.py"
    for node in ast.walk(ast.parse(source.read_text())):
        if isinstance(node, ast.ImportFrom):
            assert not node.level
            modules = [node.module or ""]
        elif isinstance(node, ast.Import):
            modules = [item.name for item in node.names]
        else:
            continue
        for module in modules:
            assert module.split(".")[0] in sys.stdlib_module_names or module in {
                "tubame.core",
                "tubame.core.layout",
                "tubame.core.style",
            }, module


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
    assert {"counter", "gallery", "pulse", "gitstage"} == projects
    for package in projects:
        folder = root / "examples" / package
        source = folder / "src" / package
        assert (source / "__main__.py").is_file()
        assert (source / "main.py").is_file()
        assert (folder / "uv.lock").is_file()
        assert "python -m " + package in (folder / "README.md").read_text()
        assert any((folder / "tests").glob("test_*.py"))


def test_builtin_tests_use_public_core() -> None:
    for path in [*(UNIT / "builtin").rglob("*.py"), *(UNIT.parent / "support").glob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                assert all(not item.name.startswith("tubame.core._") for item in node.names), path
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("tubame.core"):
                assert node.module in {"tubame.core", "tubame.core.layout", "tubame.core.style"}, path
                assert {item.name for item in node.names} <= set(import_module(node.module).__all__), path
