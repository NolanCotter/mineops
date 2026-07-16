from __future__ import annotations

from .models import Server


def docker_compose(server: Server) -> str:
    return f'''services:
  {server.name}:
    image: eclipse-temurin:21-jre
    working_dir: /data
    volumes:
      - {server.path.as_posix()}:/data
    ports:
      - "25565:25565"
    restart: unless-stopped
    command: ["java", "-Xms{server.memory_mb}M", "-Xmx{server.memory_mb}M", "-jar", "server.jar", "nogui"]
'''


def systemd_unit(server: Server) -> str:
    java = server.java_path or "java"
    return f'''[Unit]
Description=MineOps - {server.name}
After=network.target

[Service]
WorkingDirectory={server.path}
ExecStart={java} -Xms{server.memory_mb}M -Xmx{server.memory_mb}M -jar server.jar nogui
Restart=on-failure
RestartSec=10
User=minecraft

[Install]
WantedBy=multi-user.target
'''
