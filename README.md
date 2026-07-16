# MineOps

MineOps is a terminal UI for the parts of Minecraft server management that are usually painful: installing the right server binary, matching Java, safe updates, backups, diagnostics, and remote administration.

## What it does

- Creates Vanilla, Paper, Purpur, Fabric, Forge, and NeoForge server profiles.
- Detects local Java and explains when the selected Minecraft version needs a different release.
- Starts, stops, restarts, and deletes local servers.
- Edits `server.properties` without leaving the terminal.
- Adds plugins, mods, modpacks, or any local artifact to the appropriate server folder.
- Creates timestamped backups and restores them with a one-click rollback.
- Watches server logs, gathers live process/RAM/CPU/storage statistics, and explains common crash signatures.
- Updates the server jar with an automatic pre-update recovery point.
- Runs remote lifecycle commands over SSH and exports Docker Compose or systemd files.

## Install

```bash
pip install -e .
mineops
```

The first screen lets you create a server. For a runnable local server, select a distribution and version, accept the EULA in the editor, then use Start.

## Notes

MineOps keeps its registry in `.mineops/servers.json` in the current directory. Server files live in `servers/` by default. The application deliberately creates recovery points before destructive update operations; it never removes a server without confirmation.

Remote actions use your existing `ssh` command and SSH configuration. Java downloads and distribution metadata use the public Paper, Purpur, Fabric, Forge, NeoForge, and Mojang APIs where available.

## Development

```bash
pip install -e '.[dev]'
pytest
```
