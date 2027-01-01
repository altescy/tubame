# Release checks

Design milestones are independent of distribution versions.
A candidate needs a maintainer-approved version,
destination and source commit. No command below publishes anything.

## Prepare a candidate

1. Review all tracked changes and `git status --short --untracked-files=all`.
   Include new modules, type fixtures, examples, data, guides, CI and tools.
   Start release verification from a fresh checkout of the approved commit.
2. Verify that the distribution declares `MIT AND Unicode-3.0` and includes
   the [Tubame license](../../LICENSE). Verify that the full Unicode notice
   remains in the [grapheme module](../../src/tubame/core/_render/grapheme.py).
3. Use `0.1.0` for the first public release and `v0.1.0` for its Git tag.
   For each release, set `project.version` in `pyproject.toml` to the approved
   PEP 440 version and run `uv lock`. Tag the tested commit as `v<version>`.
   Never reuse a published version.
4. Run the [development checks](../../CONTRIBUTING.md#development-checks)
   and require both supported operating systems and Python 3.13 and 3.14
   to pass [Checks](../../.github/workflows/checks.yml). Investigate skips.
   Review the [performance evidence](../../benchmarks/README.md) on comparable hosts.
   Verify the Gitstage remote tests with a different default branch on the host:

   ```sh
   GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=init.defaultBranch GIT_CONFIG_VALUE_0=master \
     uv run --project examples/gitstage --frozen pytest examples/gitstage/tests -k 'push_fetch_and_pull or remote_round_trip or branch_upstream_counts'
   ```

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
for guide in tutorial getting_started readme; do
  "$work/env/bin/python" "$work/$guide/check_counter.py"
done
```

The checker compares the package sources, typed marker, MIT license,
metadata and guide, and prints both SHA-256 digests. CI exercises the
installed wheel and verifies its public typing separately. For an independent
source install, repeat the environment and smoke checks with a new environment
and the `.tar.gz` file. Keep the authorized artifacts and hashes together.

## Check the first PyPI destination

1. Check [the project](https://pypi.org/project/tubame/) and the
   [simple index](https://pypi.org/simple/tubame/) again before release.
   A missing page does not reserve a name or establish permission to use it.
   If a project exists, confirm ownership before continuing.
2. Inspect the two artifacts locally. Run `uvx twine check --strict "$work"/dist/*`
   and `uv publish --dry-run --trusted-publishing never "$work"/dist/*`.
   Neither check verifies the publisher's identity.
3. For GitHub Actions, use a [pending trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
   for `tubame` with owner `altescy` and repository `tubame`. Confirm the
   exact release workflow filename and protected GitHub environment with
   the maintainer before registering them. A pending publisher does not
   reserve the name. TestPyPI has separate accounts and publisher settings.
4. Restrict the publishing environment to approved releases and require
   human approval. Grant `id-token: write` only to the publishing job.
   Keep checks and pull requests read-only. Review the two artifact hashes
   before approval; do not rebuild after approval.

## Manual checks and sign-off

- Run the [counter](../users/package.md) in a local UTF-8 terminal and over SSH.
  In both modes exercise Enter, Tab, resize, Ctrl+C and normal completion.
  Check cursor visibility, echo, prompt position and prior shell output.
- In Gallery check paste, selection, narrow wrapping, mouse input and
  wide glyphs. In Gitstage check keyboard and wheel scrolling at viewport
  boundaries. Record the host, terminal, font, Python and observed behavior.
- Draft notes for the tag on [GitHub Releases](https://github.com/altescy/tubame/releases).
  Summarize user-visible changes and include migration steps for breaking changes.
- Confirm the package index name and account ownership. Review the rendered
  package description, license, release notes, version and hashes. Obtain explicit
  publication approval. Publish only the verified pair to the approved
  destination, then install by exact version in a fresh environment and
  repeat the smoke test. Publish the release notes and record the tag and
  artifact hashes.
