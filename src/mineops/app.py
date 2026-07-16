from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, OptionList, Static, TabbedContent, TabPane, TextArea

from .deploy import docker_compose, systemd_unit
from .diagnostics import diagnose
from .models import Server
from .operations import MineOpsError, ServerOperations
from .store import ServerStore


class NewServerScreen(ModalScreen[Server | None]):
    CSS = """
    NewServerScreen { align: center middle; background: $surface 80%; }
    #new-dialog { width: 72; height: auto; max-height: 95%; padding: 1 2; background: $panel; border: tall $primary; }
    #new-dialog Input { margin: 0 0 1 0; }
    #new-actions { height: 3; align: right middle; }
    """

    def __init__(self, workspace: Path) -> None:
        super().__init__()
        self.workspace = workspace

    def compose(self) -> ComposeResult:
        with Container(id="new-dialog"):
            yield Label("Create a managed server", classes="title")
            yield Label("Name")
            yield Input(placeholder="survival", id="name")
            yield Label("Distribution (vanilla, paper, purpur, fabric, forge, neoforge)")
            yield Input(value="paper", id="distribution")
            yield Label("Minecraft version")
            yield Input(value="1.21.4", id="version")
            yield Label("Memory in MB")
            yield Input(value="2048", id="memory")
            yield Label("SSH target (optional, e.g. user@host; creates a remote profile)")
            yield Input(placeholder="minecraft@play.example.com", id="remote")
            with Horizontal(id="new-actions"):
                yield Button("Cancel", id="cancel")
                yield Button("Create", variant="primary", id="create")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        try:
            name = self.query_one("#name", Input).value.strip()
            distribution = self.query_one("#distribution", Input).value.strip().lower()
            version = self.query_one("#version", Input).value.strip()
            memory = int(self.query_one("#memory", Input).value)
            remote = self.query_one("#remote", Input).value.strip() or None
            if not name.replace("-", "").replace("_", "").isalnum() or not name:
                raise ValueError("Name can use letters, numbers, hyphens, and underscores")
            if distribution not in {"vanilla", "paper", "purpur", "fabric", "forge", "neoforge"}:
                raise ValueError("Choose a listed distribution")
            if memory < 512:
                raise ValueError("Use at least 512 MB")
            path = self.workspace / "servers" / name
            self.dismiss(Server(name, distribution, version, str(path), remote=remote, memory_mb=memory, created_at=datetime.now(UTC).isoformat()))
        except ValueError as exc:
            self.notify(str(exc), severity="error")


class ConfirmScreen(ModalScreen[bool]):
    CSS = """
    ConfirmScreen { align: center middle; background: $surface 80%; }
    #confirm-dialog { width: 68; height: auto; padding: 1 2; background: $panel; border: tall $warning; }
    #confirm-actions { height: 3; align: right middle; }
    """
    def __init__(self, question: str) -> None:
        super().__init__()
        self.question = question
    def compose(self) -> ComposeResult:
        with Container(id="confirm-dialog"):
            yield Label(self.question)
            with Horizontal(id="confirm-actions"):
                yield Button("Cancel", id="no")
                yield Button("Continue", variant="warning", id="yes")
    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


class MineOps(App[None]):
    TITLE = "MineOps"
    SUB_TITLE = "Minecraft operations, with guardrails"
    CSS = """
    Screen { background: #10161f; color: #d7e2ed; }
    Header { background: #172434; color: #eaf5ff; }
    Footer { background: #172434; }
    #layout { height: 1fr; }
    #sidebar { width: 42; min-width: 35; padding: 1; background: #14202d; border-right: solid #28445c; }
    #server-list { height: 1fr; background: #14202d; color: #d7e2ed; }
    #main { width: 1fr; padding: 1 2; }
    .title { text-style: bold; color: #76d7c4; margin-bottom: 1; }
    .muted { color: #91a5b8; }
    .metric { width: 1fr; height: 5; padding: 1; margin: 0 1 1 0; background: #192a39; border: solid #28445c; }
    .metric Label { color: #76d7c4; }
    Button { margin: 0 1 1 0; }
    #actions { height: 4; }
    #log, #diagnosis { height: 1fr; min-height: 12; background: #0b1016; border: solid #28445c; padding: 1; overflow: auto; }
    #properties { height: 1fr; min-height: 22; }
    #artifact-path { width: 1fr; }
    DataTable { height: 1fr; }
    """
    BINDINGS = [("n", "new_server", "New server"), ("r", "refresh", "Refresh"), ("q", "quit", "Quit")]

    def __init__(self) -> None:
        super().__init__()
        self.store = ServerStore()
        self.ops = ServerOperations()
        self.servers: list[Server] = []
        self.current: Server | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="layout"):
            with VerticalScroll(id="sidebar"):
                yield Label("SERVERS", classes="title")
                yield OptionList(id="server-list")
                yield Button("+ Create server", id="new", variant="primary")
            with VerticalScroll(id="main"):
                yield Label("No server selected", id="server-title", classes="title")
                yield Static("Create a server to begin.", id="server-meta", classes="muted")
                with Horizontal(id="actions"):
                    yield Button("Start", id="start", variant="success")
                    yield Button("Stop", id="stop", variant="error")
                    yield Button("Restart", id="restart")
                    yield Button("Safe update", id="update", variant="primary")
                    yield Button("Delete", id="delete", variant="error")
                with TabbedContent(initial="overview"):
                    with TabPane("Overview", id="overview"):
                        with Horizontal():
                            yield Static("STATUS\n—", id="status", classes="metric")
                            yield Static("RAM / CPU\n—", id="resources", classes="metric")
                            yield Static("TPS / PLAYERS\n—", id="game", classes="metric")
                            yield Static("STORAGE\n—", id="storage", classes="metric")
                        yield Label("Live log", classes="title")
                        yield Static("No log yet.", id="log")
                    with TabPane("Configuration", id="configuration"):
                        yield Label("server.properties", classes="title")
                        yield TextArea(id="properties")
                        yield Button("Save configuration", id="save-properties", variant="primary")
                    with TabPane("Backups", id="backups"):
                        yield Label("Recovery points", classes="title")
                        yield DataTable(id="backup-table")
                        with Horizontal():
                            yield Button("Create backup", id="backup", variant="primary")
                            yield Button("Rollback selected", id="rollback", variant="warning")
                    with TabPane("Artifacts", id="artifacts"):
                        yield Label("Install a local plugin, mod, or modpack archive", classes="title")
                        with Horizontal():
                            yield Input(placeholder="C:\\downloads\\plugin.jar", id="artifact-path")
                            yield Button("Add plugin", id="plugin")
                            yield Button("Add mod", id="mod")
                            yield Button("Add modpack", id="modpack")
                    with TabPane("Diagnostics", id="diagnostics"):
                        yield Label("Crash diagnosis", classes="title")
                        yield Static("Select a server to inspect its log.", id="diagnosis")
                    with TabPane("Deploy & Remote", id="deploy"):
                        yield Label("Remote target", classes="title")
                        yield Static("No SSH target configured.", id="remote-info")
                        with Horizontal():
                            yield Button("Remote status", id="remote-status")
                            yield Button("Export compose", id="compose")
                            yield Button("Export systemd", id="systemd")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#backup-table", DataTable)
        table.add_columns("Backup", "Size")
        self.load_servers()
        self.set_interval(2, self.refresh_current)

    def load_servers(self) -> None:
        self.servers = self.store.list()
        server_list = self.query_one("#server-list", OptionList)
        server_list.clear_options()
        server_list.add_options([server.label for server in self.servers])
        if self.servers and not self.current:
            self.select_server(self.servers[0])

    def select_server(self, server: Server) -> None:
        self.current = server
        self.query_one("#server-title", Label).update(server.name)
        remote = f" · SSH {server.remote}" if server.remote else " · local"
        self.query_one("#server-meta", Static).update(f"{server.distribution.title()} {server.version} · {server.memory_mb} MB{remote}\nFolder: {server.path}")
        self.query_one("#properties", TextArea).text = self.ops.properties(server)
        self.query_one("#remote-info", Static).update(f"SSH target: {server.remote}\nRemote actions operate on systemd service mineops-{server.name}." if server.remote else "No SSH target configured. Create a server with an SSH target to manage a remote systemd service.")
        self.refresh_backups()
        self.refresh_current()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_index < len(self.servers):
            self.select_server(self.servers[event.option_index])

    def action_new_server(self) -> None:
        self.push_screen(NewServerScreen(self.store.workspace), self.create_server)

    def create_server(self, server: Server | None) -> None:
        if not server:
            return
        try:
            if server.remote:
                server.path.mkdir(parents=True, exist_ok=True)
            else:
                self.notify(f"Installing {server.distribution.title()} {server.version}…", timeout=6)
                self.ops.create(server)
            self.store.upsert(server)
            self.current = server
            self.load_servers()
            self.select_server(server)
            self.notify("Server profile created. Set eula=true in Configuration before first start.", severity="information", timeout=8)
        except (MineOpsError, OSError) as exc:
            self.notify(str(exc), severity="error", timeout=10)

    def action_refresh(self) -> None:
        self.refresh_current()
        self.notify("Refreshed", timeout=2)

    def refresh_current(self) -> None:
        if not self.current:
            return
        stats = self.ops.stats(self.current)
        self.query_one("#status", Static).update(f"STATUS\n{'RUNNING' if stats.running else 'STOPPED'}" + (f" · PID {stats.pid}" if stats.pid else ""))
        self.query_one("#resources", Static).update(f"RAM / CPU\n{stats.ram_mb:.0f} MB · {stats.cpu_percent:.0f}%")
        self.query_one("#game", Static).update(f"TPS / PLAYERS\n{stats.tps} · {stats.players}")
        self.query_one("#storage", Static).update(f"STORAGE\n{stats.storage_mb:.1f} MB")
        log = "\n".join(stats.log_tail) or "No log yet. MineOps will tail logs after the server starts."
        self.query_one("#log", Static).update(log)
        diagnoses = diagnose(log)
        self.query_one("#diagnosis", Static).update("\n\n".join(f"[{item.severity.upper()}] {item.title}\n{item.cause}\nNext: {item.action}" for item in diagnoses))

    def refresh_backups(self) -> None:
        table = self.query_one("#backup-table", DataTable)
        table.clear()
        if not self.current:
            return
        for backup in self.ops.backups(self.current):
            table.add_row(backup.name, f"{backup.stat().st_size / 1024 / 1024:.1f} MB", key=str(backup))

    def require_server(self) -> Server | None:
        if not self.current:
            self.notify("Select or create a server first", severity="warning")
        return self.current

    def on_button_pressed(self, event: Button.Pressed) -> None:
        action = event.button.id
        if action == "new":
            self.action_new_server(); return
        server = self.require_server()
        if not server:
            return
        try:
            if action == "start": self.ops.start(server); self.notify("Start requested")
            elif action == "stop": self.ops.stop(server); self.notify("Stop requested")
            elif action == "restart": self.ops.restart(server); self.notify("Restart requested")
            elif action == "update": self.ops.update(server); self.store.upsert(server); self.notify("Update complete; pre-update backup is available")
            elif action == "backup": self.ops.backup(server); self.refresh_backups(); self.notify("Backup created")
            elif action == "save-properties": self.ops.save_properties(server, self.query_one("#properties", TextArea).text); self.notify("Configuration saved")
            elif action in {"plugin", "mod", "modpack"}:
                path = Path(self.query_one("#artifact-path", Input).value.strip())
                result = self.ops.add_artifact(server, path, "plugin" if action == "plugin" else "mod" if action == "mod" else "modpack")
                self.notify(f"Added {result.name}")
            elif action == "compose": self.export(server, "docker-compose.yml", docker_compose(server)); self.notify("docker-compose.yml exported")
            elif action == "systemd": self.export(server, f"mineops-{server.name}.service", systemd_unit(server)); self.notify("systemd unit exported")
            elif action == "remote-status": self.notify(self.ops.remote(server, "status") or "Remote service is active", timeout=8)
            elif action == "delete": self.push_screen(ConfirmScreen(f"Delete {server.name} and every file in {server.path}?"), self.delete_server)
            elif action == "rollback": self.rollback_selected()
        except (MineOpsError, OSError) as exc:
            self.notify(str(exc), severity="error", timeout=10)
        self.refresh_current()

    def rollback_selected(self) -> None:
        if not self.current:
            return
        table = self.query_one("#backup-table", DataTable)
        if table.cursor_row is None or table.row_count == 0:
            raise MineOpsError("Select a backup first")
        key = table.get_row_at(table.cursor_row)[0]
        archive = self.current.path / "backups" / str(key)
        self.push_screen(ConfirmScreen(f"Restore {archive.name}? MineOps will first create a pre-rollback backup."), lambda yes: self.finish_rollback(yes, archive))

    def finish_rollback(self, yes: bool, archive: Path) -> None:
        if yes and self.current:
            try:
                self.ops.rollback(self.current, archive)
                self.refresh_backups()
                self.notify("Rollback completed")
            except MineOpsError as exc:
                self.notify(str(exc), severity="error")

    def delete_server(self, yes: bool) -> None:
        if yes and self.current:
            try:
                name = self.current.name
                self.ops.delete(self.current)
                self.store.remove(name)
                self.current = None
                self.load_servers()
                self.notify(f"Deleted {name}")
            except MineOpsError as exc:
                self.notify(str(exc), severity="error")

    def export(self, server: Server, name: str, content: str) -> None:
        destination = server.path / name
        destination.write_text(content, encoding="utf-8")


def main() -> None:
    MineOps().run()


if __name__ == "__main__":
    main()
