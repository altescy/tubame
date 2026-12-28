"""Internal event vocabulary shared by controls and the runtime."""

from dataclasses import dataclass

type Path = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Emit[M]:
    value: M


@dataclass(frozen=True, slots=True)
class End:
    error: Exception


@dataclass(frozen=True, slots=True)
class Resize:
    """The viewport is invalid; read current dimensions before drawing."""

    settled: bool = True
