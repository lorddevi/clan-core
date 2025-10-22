"""Terminal User Interface (TUI) for Clan AI chat."""

import re
import shutil
import sys
import textwrap
from types import ModuleType
from typing import cast

try:  # pragma: no cover - best effort optional dependency
    import readline as _readline_module  # type: ignore[import]
except ImportError:  # pragma: no cover - Windows without readline
    _readline_module = None  # type: ignore[assignment]

from clan_lib.llm.schemas import ConversationHistory

READLINE_MODULE: ModuleType | None = cast("ModuleType | None", _readline_module)

# TUI Configuration
CHAT_UI_ENABLED = sys.stdin.isatty() and sys.stdout.isatty()
READLINE_ENABLED = CHAT_UI_ENABLED and READLINE_MODULE is not None
COLOR_ENABLED = sys.stdout.isatty()
GREEN = "\033[32m" if COLOR_ENABLED else ""
RED = "\033[31m" if COLOR_ENABLED else ""
RESET = "\033[0m" if COLOR_ENABLED else ""

if READLINE_ENABLED:
    assert READLINE_MODULE is not None  # noqa: S101
    READLINE_MODULE.set_history_length(1000)


def clear_screen() -> None:
    """Clear the terminal screen when in TTY mode."""
    if not CHAT_UI_ENABLED:
        return
    print("\033[2J\033[H", end="", flush=True)


def chat_width() -> int:
    """Calculate chat box width bounded for readability."""
    terminal_width = shutil.get_terminal_size((80, 20)).columns
    return max(48, min(terminal_width, 100))


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from text to measure visible width correctly."""
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def wrap_lines(content: str, width: int) -> list[str]:
    """Wrap message content into lines that fit inside the chat box."""
    wrapped: list[str] = []
    for paragraph in content.splitlines() or [""]:
        if not paragraph:
            wrapped.append("")
            continue
        wrapped.extend(textwrap.wrap(paragraph, width, break_long_words=False) or [""])
    if not wrapped:
        wrapped.append("")
    return wrapped


def format_message(role: str, content: str, width: int, mode: str | None = None) -> str:
    """Format a single chat message inside an ASCII box."""
    inner_width = width - 4
    role_label = role.capitalize()
    if role == "assistant" and mode:
        role_label = f"{role_label} [{mode}]"
    top_border = "+" + "-" * (width - 2) + "+"
    header = f"| {role_label:<{inner_width}} |"
    body_lines = []
    for line in wrap_lines(content, inner_width):
        visible_len = len(strip_ansi(line))
        padding = max(inner_width - visible_len, 0)
        body_lines.append(f"| {line}{' ' * padding} |")
    bottom_border = "+" + "-" * (width - 2) + "+"
    return "\n".join([top_border, header, *body_lines, bottom_border])


def render_chat(history: ConversationHistory, tip: str | None = None) -> None:
    """Render the chat conversation with an optional status tip."""
    if not CHAT_UI_ENABLED:
        return
    width = chat_width()
    clear_screen()
    header = f"{' Clan AI Chat ':=^{width}}"
    print(header)
    print()
    if not history:
        placeholder = format_message("assistant", "How can I help you?", width)
        print(placeholder)
        print()
    else:
        for message in history:
            print(
                format_message(
                    message["role"],
                    message["content"],
                    width,
                    message.get("mode"),
                )
            )
            print()
    if tip:
        print(f"{tip:^{width}}")
    print()


def render_progress(
    conversation_history: ConversationHistory, user_message: str, status: str
) -> None:
    """Render chat preview with the current user message and a status line."""
    if not CHAT_UI_ENABLED:
        return
    preview_history: ConversationHistory = [
        *conversation_history,
        {"role": "user", "content": user_message},
    ]
    render_chat(preview_history, tip=status)


def prompt_user_input(conversation_history: ConversationHistory) -> str:
    """Prompt the user for input, using the chat UI when available."""
    if CHAT_UI_ENABLED:
        render_chat(
            conversation_history,
            tip="Enter your message (leave empty to exit).",
        )
        try:
            user_text = input("You> ")
            if READLINE_ENABLED and user_text:
                assert READLINE_MODULE is not None  # noqa: S101
                READLINE_MODULE.add_history(user_text)
            return user_text.strip()
        except EOFError:
            return ""

    print("Your response (or Ctrl+D to exit): ", end="", file=sys.stderr, flush=True)
    try:
        return sys.stdin.readline().strip()
    except EOFError:
        return ""


def prompt_confirmation(conversation_history: ConversationHistory) -> bool:
    """Prompt the user to confirm applying inventory changes."""
    question = "Should I write these changes to inventory.json? (y/N)"
    conversation_history.append({"role": "assistant", "content": question})

    if CHAT_UI_ENABLED:
        render_chat(conversation_history, tip="Confirm changes.")
        try:
            answer = input("Confirm> ").strip()
            if READLINE_ENABLED and answer:
                assert READLINE_MODULE is not None  # noqa: S101
                READLINE_MODULE.add_history(answer)
        except EOFError:
            answer = ""
    else:
        print(question, file=sys.stderr)
        print("Confirm (y/N): ", end="", file=sys.stderr, flush=True)
        try:
            answer = sys.stdin.readline().strip()
        except EOFError:
            answer = ""

    normalized = answer.strip()
    recorded_answer = normalized or "[no response]"
    conversation_history.append({"role": "user", "content": recorded_answer})
    return normalized.lower() in {"y", "yes"}


def render_error(error_msg: str) -> None:
    """Render an error message without clearing the screen."""
    # Don't clear the screen - just print the error
    print(f"\n{RED}Error:{RESET} {error_msg}", file=sys.stderr)
