from pathlib import Path

from mineops.diagnostics import diagnose
from mineops.java import required_java
from mineops.models import Server
from mineops.store import ServerStore


def test_java_requirements() -> None:
    assert required_java("1.16.5") == 8
    assert required_java("1.18.2") == 17
    assert required_java("1.21.4") == 21


def test_diagnostics_identifies_memory_issue() -> None:
    issue = diagnose("java.lang.OutOfMemoryError: Java heap space")[0]
    assert "memory" in issue.cause.lower()


def test_store_round_trip(tmp_path: Path) -> None:
    store = ServerStore(tmp_path)
    server = Server("test", "paper", "1.21.4", str(tmp_path / "servers" / "test"))
    store.upsert(server)
    assert store.list()[0].name == "test"


def test_store_uses_server_workspace_environment(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MINEOPS_HOME", str(tmp_path / "mineops-data"))
    assert ServerStore().workspace == tmp_path / "mineops-data"
