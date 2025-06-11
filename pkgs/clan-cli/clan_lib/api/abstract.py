from dataclasses import dataclass, field
from typing import Literal

from . import API


@dataclass
class FileFilter:
    title: str | None = field(default=None)
    mime_types: list[str] | None = field(default=None)
    patterns: list[str] | None = field(default=None)
    suffixes: list[str] | None = field(default=None)


@dataclass
class FileRequest:
    # Mode of the os dialog window
    mode: Literal["open_file", "select_folder", "save", "open_multiple_files"]
    # Title of the os dialog window
    title: str | None = field(default=None)
    # Pre-applied filters for the file dialog
    filters: FileFilter | None = field(default=None)
    initial_file: str | None = field(default=None)
    initial_folder: str | None = field(default=None)


@API.register_abstract
def cancel_task(task_id: str) -> None:
    """Cancel a task by its op_key."""
    msg = "cancel_task() is not implemented"
    raise NotImplementedError(msg)


@API.register_abstract
def list_tasks() -> list[str]:
    """List all tasks."""
    msg = "list_tasks() is not implemented"
    raise NotImplementedError(msg)


@API.register_abstract
def open_file(file_request: FileRequest) -> list[str] | None:
    """
    Abstract api method to open a file dialog window.
    It must return the name of the selected file or None if no file was selected.
    """
    msg = "open_file() is not implemented"
    raise NotImplementedError(msg)
