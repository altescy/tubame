# Release checks

The design milestones in the [changelog](../CHANGELOG.md) are independent
of distribution versions. A candidate needs a maintainer-approved version,
license, destination and source commit. No command below publishes anything.

## Prepare a candidate

1. Review all tracked changes and `git status --short --untracked-files=all`.
   Include new modules, type fixtures, examples, data, guides, CI and tools.
   Start release verification from a fresh checkout of the approved commit.
2. Confirm the project license with the rights holder. Set its SPDX expression
   in `project.license`, include `LICENSE` through `project.license-files`
   and retain the Unicode notice in the generated grapheme module.
3. Give the first candidate a PEP 440 version such as `1.0.0rc1` only after
   approval. Use `1.0.0rc2` for a replacement and `1.0.0` for the final build.
   Update the lock and changelog together. Match the intended `v<version>`
   tag to the tested commit. Never reuse a published version.
4. Run the [development checks](../CONTRIBUTING.md#development-checks)
   and require both supported operating systems and Python 3.13 and 3.14
   to pass [Checks](../.github/workflows/checks.yml). Investigate skips.
   Review the [performance evidence](../benchmarks/README.md) on comparable hosts.

## Inspect an isolated build

From the repository root, use a new directory for each run:

```sh
set -eu
work=$(mktemp -d)
uv lock --check
uv build --out-dir "$work/dist"
uv run --frozen python tools/check_dist.py "$work/dist"
uv venv "$work/env"
uv pip install --no-deps --python "$work/env/bin/python" "$work"/dist/*.whl
"$work/env/bin/python" "$work/tutorial/check_counter.py"
```

For development before license approval, add `--local` to the checker
command. This prints a warning and cannot establish release readiness.
The checker compares the package sources, typed marker, Unicode notice,
metadata and guide, and prints both SHA-256 digests. CI exercises the
installed wheel and verifies its public typing separately. For an independent
source install, repeat the environment and smoke checks with a new environment
and the `.tar.gz` file. Keep the authorized artifacts and hashes together.

## Manual checks and sign-off

- Run the [counter](package.md) in a local UTF-8 terminal and over SSH.
  In both modes exercise Enter, Tab, resize, Ctrl+C and normal completion.
  Check cursor visibility, echo, prompt position and prior shell output.
- In Gallery check paste, selection, narrow wrapping, mouse input and
  wide glyphs. In Review check keyboard and wheel scrolling at viewport
  boundaries. Record the host, terminal, font, Python and observed behavior.
- Confirm the package index name and account ownership. Review the rendered
  package description, license, changelog, version and hashes. Obtain explicit
  publication approval. Publish only the verified pair to the approved
  destination, then install by exact version in a fresh environment and
  repeat the smoke test. Record the tag and artifact hashes.
