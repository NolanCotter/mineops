from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tarfile
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .java import choose_java
from .models import ProcessStats, Server


class MineOpsError(RuntimeError):
    pass


class ServerOperations:
    def __init__(self) -> None:
        self.processes: dict[str, subprocess.Popen] = {}

    def create(self, server: Server) -> Server:
        path = server.path
        if path.exists() and any(path.iterdir()):
            raise MineOpsError(f"{path} is not empty")
        path.mkdir(parents=True, exist_ok=True)
        for folder in ("plugins", "mods", "backups"):
            (path / folder).mkdir(exist_ok=True)
        (path / "eula.txt").write_text("# Set this to true after reading https://aka.ms/MinecraftEULA\neula=false\n", encoding="utf-8")
        props = path / "server.properties"
        if not props.exists():
            props.write_text("motd=A MineOps server\nserver-port=25565\nmax-players=20\nonline-mode=true\n", encoding="utf-8")
        java = choose_java(server.version)
        server.java_path = java.executable if java else None
        self.install(server)
        return server

    def _download(self, url: str, destination: Path) -> None:
        try:
            with httpx.stream("GET", url, follow_redirects=True, timeout=90) as response:
                response.raise_for_status()
                with destination.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        handle.write(chunk)
        except httpx.HTTPError as exc:
            raise MineOpsError(f"Download failed: {exc}") from exc

    def _json(self, url: str) -> dict | list:
        try:
            response = httpx.get(url, follow_redirects=True, timeout=25)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MineOpsError(f"Could not retrieve installer metadata: {exc}") from exc

    def resolve_download(self, server: Server) -> str:
        version = server.version
        if server.distribution == "paper":
            builds = self._json(f"https://api.papermc.io/v2/projects/paper/versions/{version}/builds")
            build = builds["builds"][-1]
            server.build = str(build["build"])
            return f"https://api.papermc.io/v2/projects/paper/versions/{version}/builds/{build['build']}/downloads/{build['downloads']['application']['name']}"
        if server.distribution == "purpur":
            return f"https://api.purpurmc.org/v2/purpur/{version}/latest/download"
        if server.distribution == "vanilla":
            manifest = self._json("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
            item = next((x for x in manifest["versions"] if x["id"] == version), None)
            if not item:
                raise MineOpsError(f"Minecraft version {version} was not found")
            detail = self._json(item["url"])
            return detail["downloads"]["server"]["url"]
        if server.distribution == "fabric":
            loader = self._json(f"https://meta.fabricmc.net/v2/versions/loader/{version}")[0]
            server.build = loader["loader"]["version"]
            return f"https://meta.fabricmc.net/v2/versions/loader/{version}/{loader['loader']['version']}/{loader['launcherMeta']['version']}/server/jar"
        if server.distribution == "forge":
            promos = self._json("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")["promos"]
            build = promos.get(f"{version}-latest") or promos.get(f"{version}-recommended")
            if not build:
                raise MineOpsError(f"Forge does not publish an automatic installer for {version}")
            server.build = str(build)
            full = f"{version}-{build}"
            return f"https://maven.minecraftforge.net/net/minecraftforge/forge/{full}/forge-{full}-installer.jar"
        if server.distribution == "neoforge":
            xml = httpx.get("https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml", timeout=25).text
            prefix = ".".join(version.split(".")[1:]) + "."
            releases = re.findall(r"<version>([^<]+)</version>", xml)
            candidates = [release for release in releases if release.startswith(prefix)]
            if not candidates:
                raise MineOpsError(f"NeoForge does not publish an automatic installer for {version}")
            build = sorted(candidates, key=lambda item: [int(x) for x in re.findall(r"\d+", item)])[-1]
            server.build = build
            return f"https://maven.neoforged.net/releases/net/neoforged/neoforge/{build}/neoforge-{build}-installer.jar"
        raise MineOpsError("Unknown distribution")

    def install(self, server: Server) -> Path:
        if server.distribution in {"forge", "neoforge"}:
            installer = server.path / "loader-installer.jar"
            self._download(self.resolve_download(server), installer)
            java = server.java_path or "java"
            result = subprocess.run([java, "-jar", str(installer), "--installServer", str(server.path)], cwd=server.path, capture_output=True, text=True, timeout=180)
            if result.returncode:
                raise MineOpsError(result.stderr[-600:] or "Loader installer failed")
            return installer
        destination = server.path / "server.jar"
        url = self.resolve_download(server)
        temporary = destination.with_suffix(".downloading")
        self._download(url, temporary)
        temporary.replace(destination)
        return destination

    def start(self, server: Server) -> None:
        if server.remote:
            self.remote(server, "start")
            return
        if server.name in self.processes and self.processes[server.name].poll() is None:
            raise MineOpsError("Server is already running")
        jar = server.path / "server.jar"
        run_bat, run_sh = server.path / "run.bat", server.path / "run.sh"
        if not jar.exists() and not run_bat.exists() and not run_sh.exists():
            raise MineOpsError("No server startup file is present; run Install or Update first")
        java = server.java_path or "java"
        log = (server.path / "logs").mkdir(exist_ok=True) or (server.path / "logs" / "latest.log")
        handle = log.open("a", encoding="utf-8")
        if run_bat.exists() and os.name == "nt":
            command = ["cmd", "/c", "run.bat", "nogui"]
        elif run_sh.exists() and os.name != "nt":
            command = ["sh", "run.sh", "nogui"]
        else:
            command = [java, f"-Xms{server.memory_mb}M", f"-Xmx{server.memory_mb}M", "-jar", "server.jar", "nogui"]
        self.processes[server.name] = subprocess.Popen(command, cwd=server.path, stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.PIPE, text=True)

    def command(self, server: Server, command: str) -> None:
        process = self.processes.get(server.name)
        if not process or process.poll() is not None or not process.stdin:
            raise MineOpsError("Server is not running from MineOps")
        process.stdin.write(command.rstrip() + "\n")
        process.stdin.flush()

    def stop(self, server: Server) -> None:
        if server.remote:
            self.remote(server, "stop")
            return
        self.command(server, "stop")

    def restart(self, server: Server) -> None:
        self.stop(server)
        time.sleep(2)
        self.start(server)

    def remote(self, server: Server, action: str) -> str:
        if not server.remote:
            raise MineOpsError("This server has no SSH target")
        result = subprocess.run(["ssh", server.remote, f"sudo systemctl {action} mineops-{server.name}"], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise MineOpsError(result.stderr.strip() or "Remote SSH action failed")
        return result.stdout

    def backup(self, server: Server, label: str = "manual") -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        archive = server.path / "backups" / f"{stamp}-{label}.zip"
        excluded = {"backups", "logs"}
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for item in server.path.rglob("*"):
                if item.is_file() and not excluded.intersection(item.relative_to(server.path).parts):
                    bundle.write(item, item.relative_to(server.path))
        return archive

    def backups(self, server: Server) -> list[Path]:
        return sorted((server.path / "backups").glob("*.zip"), reverse=True)

    def rollback(self, server: Server, archive: Path) -> None:
        if not archive.is_file():
            raise MineOpsError("Backup archive was not found")
        self.backup(server, "before-rollback")
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(server.path)

    def update(self, server: Server) -> None:
        self.backup(server, "before-update")
        existing = server.path / "server.jar"
        fallback = server.path / "server.jar.previous"
        if existing.exists():
            shutil.copy2(existing, fallback)
        try:
            self.install(server)
        except Exception:
            if fallback.exists():
                shutil.copy2(fallback, existing)
            raise

    def add_artifact(self, server: Server, source: Path, kind: str) -> Path:
        if not source.is_file():
            raise MineOpsError("Select a local .jar or .zip file")
        target_dir = server.path / ("plugins" if kind == "plugin" else "mods" if kind == "mod" else "modpacks")
        target_dir.mkdir(exist_ok=True)
        target = target_dir / source.name
        shutil.copy2(source, target)
        return target

    def properties(self, server: Server) -> str:
        path = server.path / "server.properties"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def save_properties(self, server: Server, content: str) -> None:
        (server.path / "server.properties").write_text(content, encoding="utf-8")

    def stats(self, server: Server) -> ProcessStats:
        path = server.path
        usage = sum(item.stat().st_size for item in path.rglob("*") if item.is_file()) / 1024 / 1024 if path.exists() else 0
        process = self.processes.get(server.name)
        stats = ProcessStats(running=bool(process and process.poll() is None), pid=process.pid if process and process.poll() is None else None, storage_mb=usage)
        log = path / "logs" / "latest.log"
        if log.exists():
            try:
                stats.log_tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]
                joined = "\n".join(stats.log_tail[-20:])
                players = re.search(r"There are (\d+) of a max", joined)
                tps = re.search(r"TPS: \[?([\d.,]+)", joined)
                stats.players = players.group(1) if players else "—"
                stats.tps = tps.group(1) if tps else "—"
            except OSError:
                pass
        if stats.pid:
            try:
                import psutil
                proc = psutil.Process(stats.pid)
                stats.ram_mb = proc.memory_info().rss / 1024 / 1024
                stats.cpu_percent = proc.cpu_percent()
            except (ImportError, OSError):
                pass
        return stats

    def delete(self, server: Server) -> None:
        if server.name in self.processes and self.processes[server.name].poll() is None:
            raise MineOpsError("Stop the server before deleting it")
        shutil.rmtree(server.path)
