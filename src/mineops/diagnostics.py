from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnosis:
    title: str
    cause: str
    action: str
    severity: str = "warning"


RULES = [
    ("UnsupportedClassVersionError", "The server was launched with an older Java release.", "Install/select the Java version MineOps recommends for this Minecraft version."),
    ("OutOfMemoryError", "The Java process ran out of heap memory.", "Raise the memory limit, reduce view distance, or remove a heavy plugin/mod."),
    ("Address already in use", "Another process is already using the server port.", "Stop the other Minecraft server or change server-port in server.properties."),
    ("Failed to bind to port", "Another process is already using the server port.", "Stop the other Minecraft server or change server-port in server.properties."),
    ("Mixin apply failed", "A mod's mixin could not be applied; this is commonly a version conflict.", "Match every mod to the exact Minecraft and loader version, then retry."),
    ("NoSuchMethodError", "A plugin or mod was built for an incompatible dependency/API.", "Update or remove the named plugin/mod and its dependency."),
    ("Could not load 'plugins", "A plugin could not load.", "Check the plugin's Minecraft/Paper version and read the named plugin's documentation."),
    ("Invalid or corrupt jarfile", "The downloaded server jar is incomplete or corrupt.", "Run Update again; MineOps keeps the prior jar as a rollback point."),
    ("eula.txt", "Minecraft's EULA has not been accepted.", "Open Configuration and set eula=true after reviewing the EULA."),
]


def diagnose(log_text: str) -> list[Diagnosis]:
    lower = log_text.lower()
    results = [Diagnosis(title, cause, action, "error") for marker, cause, action in RULES if marker.lower() in lower for title in [marker]]
    if "crash report" in lower and not results:
        results.append(Diagnosis("Crash report detected", "The server produced a crash report without a recognized signature.", "Open the latest report in crash-reports and inspect the first 'Caused by' section."))
    return results or [Diagnosis("No known crash signature", "No common fatal signature appears in the current log tail.", "Review the first ERROR/Exception line above the shutdown, or keep the log panel open while reproducing it.", "info")]
