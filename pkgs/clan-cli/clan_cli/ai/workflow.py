"""Core workflow logic for Clan AI interactions."""

import difflib
import json
import logging
import sys
import traceback
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from clan_lib.errors import ClanError
from clan_lib.flake.flake import Flake
from clan_lib.llm.orchestrator import get_llm_turn
from clan_lib.llm.schemas import (
    aggregate_ollama_function_schemas,
    aggregate_openai_function_schemas,
)
from clan_lib.persist.inventory_store import InventorySnapshot, InventoryStore
from clan_lib.services.modules import create_service_instance

from . import tui

if TYPE_CHECKING:
    from clan_lib.llm.llm_types import NextAction
    from clan_lib.llm.schemas import ConversationHistory, SessionState
    from clan_lib.nix_models.clan import (
        InventoryInstance,
        InventoryInstanceModuleType,
        InventoryInstanceRolesType,
        InventoryInstancesType,
    )

log = logging.getLogger(__name__)


def print_schemas(
    model: Literal["openai", "ollama", "claude"],
    flake: Flake,
    select: str | None = None,
) -> None:
    """Print service schemas and exit."""
    if model == "ollama":
        ollama_tools = aggregate_ollama_function_schemas(flake).tools
        if select:
            selected_ollama = next(
                (t for t in ollama_tools if t["function"]["name"] == select),
                None,
            )
            if selected_ollama is None:
                log.info(f"Error: Service '{select}' not found")
                sys.exit(1)
            log.info(json.dumps(selected_ollama, indent=2))
        else:
            log.info(json.dumps(ollama_tools, indent=2))
    else:
        openai_tools = aggregate_openai_function_schemas(flake).tools
        if select:
            selected_openai = next(
                (t for t in openai_tools if t["name"] == select),
                None,
            )
            if selected_openai is None:
                log.info(f"Error: Service '{select}' not found")
                sys.exit(1)
            log.info(json.dumps(selected_openai, indent=2))
        else:
            log.info(json.dumps(openai_tools, indent=2))


def get_user_request(request_arg: str | None) -> str:
    """Get user request from argument, TUI prompt, or stdin."""
    if request_arg:
        return request_arg

    if tui.CHAT_UI_ENABLED:
        return tui.prompt_user_input([])

    log.info("Enter your request (press Ctrl+D when done):")
    return sys.stdin.read().strip()


def generate_inventory_diff(
    current_inventory: InventorySnapshot,
    proposed_instances: list["InventoryInstance"],
) -> str:
    """Generate a colored diff of inventory changes."""
    preview_inventory = deepcopy(current_inventory)
    instances_preview: InventoryInstancesType = preview_inventory.setdefault(
        "instances", {}
    )

    for instance in proposed_instances:
        module_data = instance.get("module", {})
        roles_data_raw = instance.get("roles")
        if roles_data_raw is None:
            roles_typed = cast("InventoryInstanceRolesType", {})
        else:
            roles_typed = roles_data_raw
        instance_name = module_data.get("name", "unknown")

        sanitized_module = cast(
            "InventoryInstanceModuleType",
            {key: value for key, value in module_data.items() if value is not None},
        )
        instance_entry: InventoryInstance = {
            "module": sanitized_module,
            "roles": roles_typed,
        }
        instances_preview[instance_name] = instance_entry

    current_instances_json = json.dumps(
        current_inventory.get("instances", {}), indent=2, sort_keys=True
    )
    preview_instances_json = json.dumps(instances_preview, indent=2, sort_keys=True)

    diff_lines = list(
        difflib.unified_diff(
            current_instances_json.splitlines(),
            preview_instances_json.splitlines(),
            fromfile="current instances",
            tofile="proposed instances",
            lineterm="",
        )
    )

    if not diff_lines:
        return "No changes detected for inventory instances."

    colored_lines = []
    for line in diff_lines:
        if tui.COLOR_ENABLED and line.startswith("+") and not line.startswith("+++"):
            colored_lines.append(f"{tui.GREEN}{line}{tui.RESET}")
        elif tui.COLOR_ENABLED and line.startswith("-") and not line.startswith("---"):
            colored_lines.append(f"{tui.RED}{line}{tui.RESET}")
        else:
            colored_lines.append(line)

    diff_output = "\n".join(colored_lines)
    return f"Proposed inventory.json diff (instances):\n{diff_output}"


def apply_inventory_changes(
    flake: Flake,
    proposed_instances: list["InventoryInstance"],
) -> list[str]:
    """Apply proposed inventory changes and return any errors."""
    errors: list[str] = []
    for instance in proposed_instances:
        module_ref_raw = instance.get("module", {})
        roles_ref_raw = instance.get("roles", {})

        module_ref = cast(
            "InventoryInstanceModuleType",
            dict(module_ref_raw),
        )
        roles_ref = cast(
            "InventoryInstanceRolesType",
            dict(roles_ref_raw),
        )

        try:
            create_service_instance(
                flake,
                module_ref,
                roles_ref,
            )
        except ClanError as err:
            errors.append(str(err))
        except Exception as err:
            log.exception(f"Unexpected error applying instance {module_ref}")
            errors.append(str(err))

    return errors


def run_conversation_loop_simplified(
    flake: Flake,
    user_request: str,
    provider: Literal["openai", "ollama", "claude"],
    trace_file: Path | None = None,
) -> None:
    """Run conversation loop using process_chat_turn.

    Args:
        flake: The Flake object representing the clan configuration
        user_request: The initial user request
        provider: The LLM provider to use
        trace_file: Optional path to write LLM interaction traces for debugging

    """
    conversation_history: ConversationHistory = []
    current_request = user_request
    session_state: SessionState | None = None

    try:
        while True:
            # Call process_chat_turn
            result = get_llm_turn(
                user_request=current_request,
                flake=flake,
                conversation_history=conversation_history,
                provider=provider,
                trace_file=trace_file,
                session_state=session_state,
                execute_next_action=False,
            )

            # Auto-execute any pending operations
            while result.next_action:
                next_action: NextAction = result.next_action
                tui.render_progress(
                    conversation_history,
                    current_request,
                    next_action["description"],
                )
                result = get_llm_turn(
                    user_request="",  # No new message, just executing
                    flake=flake,
                    conversation_history=list(result.conversation_history),
                    provider=provider,
                    trace_file=trace_file,
                    session_state=result.session_state,
                    execute_next_action=True,
                )

            # Update conversation history (convert tuple to list)
            conversation_history = list(result.conversation_history)
            session_state = result.session_state if result.session_state else None

            # Handle errors
            if result.error:
                tui.render_error(result.error)
                sys.exit(1)

            # If LLM proposed instances, show diff and prompt for confirmation
            if result.proposed_instances:
                inventory_store = InventoryStore(flake)
                current_inventory = inventory_store.read()

                # Cast to InventoryInstance list for type safety (convert tuple to list)
                proposed_instances = cast(
                    "list[InventoryInstance]", list(result.proposed_instances)
                )

                # Generate diff
                diff_preview = generate_inventory_diff(
                    current_inventory, proposed_instances
                )

                # Update conversation with diff
                conversation_history.append(
                    {"role": "assistant", "content": diff_preview}
                )
                tui.render_chat(conversation_history, tip="Proposed changes ready.")
                log.info(diff_preview)

                # Prompt for confirmation
                should_apply = tui.prompt_confirmation(conversation_history)

                if should_apply:
                    tui.render_chat(conversation_history, tip="Writing inventory...")
                    errors = apply_inventory_changes(flake, proposed_instances)

                    if errors:
                        error_message = (
                            "Failed to apply some changes:\n- " + "\n- ".join(errors)
                        )
                        conversation_history.append(
                            {"role": "assistant", "content": error_message}
                        )
                        tui.render_chat(conversation_history, tip="Errors encountered.")
                        log.info(error_message)
                    else:
                        success_msg = (
                            "Applied proposed changes to inventory.json. "
                            "Review the git diff to inspect the updates."
                        )
                        conversation_history.append(
                            {"role": "assistant", "content": success_msg}
                        )
                        tui.render_chat(conversation_history, tip="Changes written.")
                        log.info(success_msg)
                else:
                    decline_msg = "Okay, leaving inventory.json unchanged."
                    conversation_history.append(
                        {"role": "assistant", "content": decline_msg}
                    )
                    tui.render_chat(conversation_history, tip="Changes skipped.")
                    log.info(decline_msg)

                break

            # If LLM asked a question, prompt for follow-up
            if result.requires_user_response:
                if not tui.CHAT_UI_ENABLED:
                    log.info(f"\nAssistant: {result.assistant_message}\n")

                # Conversation history already updated in result
                follow_up = tui.prompt_user_input(conversation_history)
                if not follow_up:
                    log.info("\nNo response provided, exiting.")
                    sys.exit(0)
                current_request = follow_up
            else:
                # No instances and no question - unexpected
                log.warning("LLM did not provide actionable response")
                break

    except ClanError as e:
        # For ClanErrors, just display the error message in the TUI
        error_msg = str(e)
        conversation_history.append(
            {"role": "assistant", "content": f"Error: {error_msg}"}
        )
        tui.render_error(error_msg)
        sys.exit(1)
    except Exception:  # noqa: BLE001 - Intentionally catch all exceptions to display stack trace
        # For other exceptions, display full stack trace without clearing screen
        stack_trace = traceback.format_exc()
        print(f"\n{tui.RED}An unexpected error occurred:{tui.RESET}", file=sys.stderr)
        print(stack_trace, file=sys.stderr)
        sys.exit(1)
