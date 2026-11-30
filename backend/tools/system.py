"""Basic safe system operations (date/time and allowlisted user folders)."""

from datetime import datetime
import os
from pathlib import Path
from typing import Any

from backend import config
from backend.tools.registry import ToolSpec

ALLOWED_FOLDERS: dict[str, Path] = {
    "home": Path.home(),
    "desktop": Path.home() / "Desktop",
    "documents": Path.home() / "Documents",
    "downloads": Path.home() / "Downloads",
    "pictures": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "project": config.BASE_DIR,
}


def get_current_datetime() -> dict[str, Any]:
    """Return the current local date and time."""
    now = datetime.now()
    return {
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%I:%M %p"),
        "day": now.strftime("%A"),
        "iso": now.isoformat(timespec="seconds"),
    }


def open_folder(folder_name: str) -> dict[str, Any]:
    """Open an allowlisted Windows user folder in File Explorer."""
    key = folder_name.strip().lower()
    target = ALLOWED_FOLDERS.get(key)
    if target is None:
        supported = ", ".join(sorted(ALLOWED_FOLDERS.keys()))
        raise ValueError(f"Folder '{folder_name}' is not allowlisted. Supported: {supported}.")
    if not target.exists():
        raise FileNotFoundError(f"Folder '{target}' does not exist.")
    os.startfile(str(target))
    return {"action": "open_folder", "folder": key, "path": str(target)}


SYSTEM_TOOLS = [
    ToolSpec(
        name="get_current_datetime",
        description="Get the current local date, day of the week, and time.",
        parameters={"type": "object", "properties": {}, "required": []},
        handler=get_current_datetime,
    ),
    ToolSpec(
        name="open_folder",
        description="Open a common Windows folder: desktop, documents, downloads, pictures, music, home, or project.",
        parameters={
            "type": "object",
            "properties": {
                "folder_name": {
                    "type": "string",
                    "description": "Folder name (desktop, documents, downloads, pictures, music, home, or project).",
                }
            },
            "required": ["folder_name"],
        },
        handler=open_folder,
    ),
]
