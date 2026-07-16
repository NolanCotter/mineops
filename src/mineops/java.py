from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class JavaInstallation:
    executable: str
    major: int | None
    raw_version: str


def required_java(minecraft_version: str) -> int:
    """Return Mojang's broadly applicable Java baseline for a release line."""
    parts = minecraft_version.split(".")
    try:
        minor = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return 21
    if minor >= 20 and minecraft_version not in {"1.20", "1.20.1", "1.20.2", "1.20.3", "1.20.4"}:
        return 21
    if minor >= 18:
        return 17
    if minor >= 17:
        return 16
    return 8


def detect_java() -> list[JavaInstallation]:
    candidates = ["java", "java21", "java-21", "java17", "java-17", "java16", "java8"]
    found: list[JavaInstallation] = []
    seen: set[str] = set()
    for candidate in candidates:
        executable = shutil.which(candidate)
        if not executable or executable in seen:
            continue
        seen.add(executable)
        try:
            result = subprocess.run([executable, "-version"], capture_output=True, text=True, timeout=8)
            raw = (result.stderr or result.stdout).splitlines()[0]
            match = re.search(r'"(\d+)(?:\.|\")', raw)
            major = int(match.group(1)) if match else None
            if major == 1:
                legacy = re.search(r'"1\.(\d+)', raw)
                major = int(legacy.group(1)) if legacy else major
            found.append(JavaInstallation(executable, major, raw))
        except (OSError, subprocess.SubprocessError, IndexError):
            continue
    return found


def choose_java(version: str) -> JavaInstallation | None:
    needed = required_java(version)
    installations = detect_java()
    return next((item for item in installations if item.major and item.major >= needed), installations[0] if installations else None)
