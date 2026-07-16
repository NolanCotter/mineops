from __future__ import annotations

import json
import os
from pathlib import Path

from .models import Server


class ServerStore:
    def __init__(self, workspace: Path | None = None) -> None:
        # Keeping state outside the source checkout makes the same build usable
        # locally, over SSH, and in a long-lived server/container volume.
        self.workspace = workspace or Path(os.environ.get("MINEOPS_HOME", Path.cwd()))
        self.path = self.workspace / ".mineops" / "servers.json"

    def list(self) -> list[Server]:
        if not self.path.exists():
            return []
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return [Server.from_dict(server) for server in payload]
        except (OSError, json.JSONDecodeError, TypeError):
            return []

    def save(self, servers: list[Server]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps([server.to_dict() for server in servers], indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def upsert(self, server: Server) -> None:
        servers = self.list()
        servers = [existing for existing in servers if existing.name != server.name]
        servers.append(server)
        self.save(sorted(servers, key=lambda item: item.name.lower()))

    def remove(self, name: str) -> None:
        self.save([server for server in self.list() if server.name != name])
