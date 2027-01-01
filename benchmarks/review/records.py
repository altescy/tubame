from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Hunk:
    key: str
    side: str
    path: str
    title: str
    lines: tuple[str, ...]
    old: int = 0
    new: int = 0
    blocked: bool = False

    @property
    def file(self) -> tuple[str, str]:
        return self.side, self.path


@dataclass(frozen=True, slots=True)
class Snapshot:
    branch: str
    hunks: tuple[Hunk, ...]
    staged_only: bool = False
    files: tuple[tuple[int, int], ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Index contiguous file groups once for all views of this snapshot."""
        files: list[tuple[int, int]] = []
        start = 0
        while start < len(self.hunks):
            end = start + 1
            while end < len(self.hunks) and self.hunks[end].file == self.hunks[start].file:
                end += 1
            files.append((start, end))
            start = end
        object.__setattr__(self, "files", tuple(files))
