"""Allowlisted Windows application launcher."""

import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from backend.tools.registry import ToolSpec

# Allowlisted Windows applications -> candidate commands/paths (never arbitrary shell commands)
APP_REGISTRY: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"],
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "chrome.exe",
    ],
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "msedge.exe",
    ],
    "vscode": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"C:\Program Files\Microsoft VS Code\Code.exe",
        "code.cmd",
        "code.exe",
    ],
}

APP_ALIASES: dict[str, str] = {
    "vs code": "vscode",
    "visual studio code": "vscode",
    "code": "vscode",
    "calc": "calculator",
    "file explorer": "explorer",
    "files": "explorer",
    "google chrome": "chrome",
    "microsoft edge": "edge",
    "mspaint": "paint",
}


def _resolve_app_executable(app_key: str) -> str | None:
    for candidate in APP_REGISTRY[app_key]:
        expanded = os.path.expandvars(candidate)
        if Path(expanded).is_file():
            return expanded
        found = shutil.which(expanded)
        if found:
            return found
    return None


def open_application(app_name: str) -> dict[str, Any]:
    """Launch an allowlisted Windows desktop application safely without shell=True."""
    normalized = app_name.strip().lower()
    canonical = APP_ALIASES.get(normalized, normalized)
    if canonical not in APP_REGISTRY:
        supported = ", ".join(sorted(APP_REGISTRY.keys()))
        raise ValueError(f"Application '{app_name}' is not in the allowlist. Supported: {supported}.")

    exe = _resolve_app_executable(canonical)
    if not exe:
        raise FileNotFoundError(f"Could not find executable for '{canonical}' on this computer.")

    subprocess.Popen([exe], shell=False)
    return {"action": "open_application", "application": canonical, "executable": exe}


APPLICATION_TOOLS = [
    ToolSpec(
        name="open_application",
        description="Open an allowlisted Windows application: vscode, notepad, calculator, explorer, chrome, edge, or paint.",
        parameters={
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Application name (e.g. notepad, calculator, vscode, explorer, chrome, edge, paint).",
                }
            },
            "required": ["app_name"],
        },
        handler=open_application,
    )
]
