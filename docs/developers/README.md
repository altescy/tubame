# Developing Tubame

Start with [Contributing](../../CONTRIBUTING.md) for setup, coding conventions
and development checks. Use the [application guides](../users/README.md)
to see how a change affects callers.

## Design and implementation

- [Specification](specification.md): the source of truth for observable
  behavior and supported platforms. Update it when a public contract changes.
- [Implementation plan](implementation.md): design decisions,
  [module ownership](implementation.md#module-ownership) and
  [acceptance criteria](implementation.md#acceptance-matrix).
- [Architecture review](architecture-review.md): background and proposals
  for v1.0. Check the specification for current decisions.

## Verification and releases

- [Development checks](../../CONTRIBUTING.md#development-checks): run the
  type checker, tests and build.
- [Benchmarks](../../benchmarks/README.md): compare rendering and interaction costs.
- [Release checks](release.md): verify distribution contents and test the
  installed package before tagging. Publish release notes on
  [GitHub Releases](https://github.com/altescy/tubame/releases).
