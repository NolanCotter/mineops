from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

Distribution = Literal["vanilla", "paper", "purpur", "fabric", "forge", "neoforge"]


@dataclass
class Server:
    name: str
    distribution: Distribution
    version: str
    directory: str
    build: str | None = None
    java_path: str | None = None
    remote: str | None = None
    memory_mb: int = 2048
    created_at: str = ""
    notes: str = ""

    @property
    def path(self) -> Path:
        return Path(self.directory)

    @property
    def label(self) -> str:
        build = f" #{self.build}" if self.build else ""
        remote = " · remote" if self.remote else ""
        return f"{self.name}  {self.distribution.title()} {self.version}{build}{remote}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Server":
        allowed = {field.name for field in __import__("dataclasses").fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in allowed})


@dataclass
class ProcessStats:
    running: bool = False
    pid: int | None = None
    ram_mb: float = 0
    cpu_percent: float = 0
    storage_mb: float = 0
    players: str = "—"
    tps: str = "—"
    log_tail: list[str] = field(default_factory=list)
