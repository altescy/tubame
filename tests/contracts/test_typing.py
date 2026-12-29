"""Compile deliberate type errors separately from the strict positive suite."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def test_rejected_programs(tmp_path: Path) -> None:
    checker = shutil.which("pyright")
    if not checker:
        pytest.skip("requires the locked Pyright executable")
    fixture = Path(__file__).with_name("typing") / "invalid.py.txt"
    source = fixture.read_text()
    expected = sorted(
        (i, rule)
        for i, s in enumerate(source.splitlines())
        if "# expect " in s
        for rule in s.split("# expect ")[1].split()
    )
    assert len(expected) >= 10
    (tmp_path / "invalid.py").write_text(source)
    config = {
        "typeCheckingMode": "strict",
        "pythonVersion": "3.13",
        "extraPaths": [str(Path(__file__).resolve().parents[2] / "src")],
    }
    (tmp_path / "pyrightconfig.json").write_text(json.dumps(config))
    proc = subprocess.run(
        [checker, "--pythonpath", sys.executable, "--outputjson"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=45,
        check=False,
    )
    assert proc.returncode == 1, proc.stderr
    diagnostics = json.loads(proc.stdout)["generalDiagnostics"]
    actual = sorted((d["range"]["start"]["line"], d.get("rule", "")) for d in diagnostics)
    assert actual == expected
