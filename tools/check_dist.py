"""Verify a fresh Tubame build and extract its two installed-user examples."""

import argparse
import hashlib
import re
import sys
import tarfile
import tomllib
from email.parser import BytesHeaderParser
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise SystemExit(reason)


def check(directory: Path, *, local: bool) -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    version = project["version"]
    stem = f"tubame-{version}"
    wheel = directory / f"{stem}-py3-none-any.whl"
    source = directory / f"{stem}.tar.gz"
    require(
        {p for p in directory.iterdir() if not p.name.startswith(".")} == {wheel, source},
        f"Expected only {wheel.name} and {source.name} in {directory}",
    )
    expected = {
        path.relative_to(ROOT / "src").as_posix(): path.read_bytes()
        for path in (ROOT / "src/tubame").rglob("*")
        if path.suffix == ".py" or path.name == "py.typed"
    }
    require("tubame/py.typed" in expected, "Missing type marker")
    require(b"UNICODE LICENSE V3" in expected["tubame/_render/grapheme.py"], "Missing Unicode notice")
    with ZipFile(wheel) as archive, tarfile.open(source) as tar:
        info = f"{stem}.dist-info/"
        files = [name for name in archive.namelist() if not name.startswith(info) and not name.endswith("/")]
        require(sorted(files) == sorted(expected), "Unexpected wheel payload")
        sources = [item.name for item in tar if item.isfile() and item.name.startswith(f"{stem}/src/")]
        require(sorted(sources) == sorted(f"{stem}/src/{name}" for name in expected), "Unexpected sdist payload")
        meta = archive.read(info + "METADATA")

        def read(name: str) -> bytes:
            stream = tar.extractfile(f"{stem}/{name}")
            if stream is None:
                raise SystemExit(f"Missing sdist file: {name}")
            return stream.read()

        require(meta == read("PKG-INFO"), "Wheel and source metadata differ")
        for name, data in expected.items():
            require(data == archive.read(name) == read("src/" + name), f"Payload mismatch: {name}")
        guide = read(project["readme"])
        require(guide == (ROOT / project["readme"]).read_bytes() and meta.endswith(guide), "Stale package guide")
    headers = BytesHeaderParser().parsebytes(meta)
    for header, value in (("Name", "tubame"), ("Version", version), ("Requires-Python", ">=3.13")):
        require(headers[header] == value, f"Unexpected {header}")
    require("Requires-Dist" not in headers, "Unexpected runtime dependency")
    if not headers["License-Expression"]:
        require(local, "Release blocked: missing project license expression")
        print("Local build only: project license is not declared.", file=sys.stderr)
    elif not local:
        license_file = ROOT / "LICENSE"
        require(license_file.is_file(), "Release blocked: expected LICENSE")
        with ZipFile(wheel) as built, tarfile.open(source) as sdist:
            notice = sdist.extractfile(f"{stem}/LICENSE")
            require(
                notice is not None
                and notice.read() == license_file.read_bytes() == built.read(f"{stem}.dist-info/licenses/LICENSE"),
                "Project license mismatch",
            )
    snippets = re.findall(r"^```python\n(.*?)^```$", guide.decode(), re.MULTILINE | re.DOTALL)
    require(len(snippets) == 2, "Expected a standalone counter and its test")
    examples = directory.parent / "tutorial"
    examples.mkdir()
    for name, body in zip(("counter.py", "check_counter.py"), snippets, strict=True):
        (examples / name).write_text(body, encoding="utf-8")
    print(f"Checked {len(expected)} package files")
    for artifact in (wheel, source):
        print(hashlib.sha256(artifact.read_bytes()).hexdigest(), artifact.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--local", action="store_true", help="allow a development build without a project license")
    args = parser.parse_args()
    check(args.directory, local=args.local)
