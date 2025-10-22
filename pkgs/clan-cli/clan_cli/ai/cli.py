"""CLI entry point for the Clan AI assistant."""

import argparse
import contextlib
import logging
import sys
from pathlib import Path

from clan_lib.llm.service import create_llm_model, run_llm_service
from clan_lib.service_runner import create_service_manager

from . import workflow

log = logging.getLogger(__name__)


def ai_command(args: argparse.Namespace) -> None:
    """Run the AI service suggestion tool."""
    # Handle --print and --print_tools flags
    if args.print or args.print_tools:
        workflow.print_schemas(
            args.model, args.flake, args.select if args.print else None
        )
        sys.exit(0)

    # Get user request
    user_request = workflow.get_user_request(args.request)
    if not user_request:
        log.info("Error: No request provided")
        sys.exit(1)

    # Start LLM service
    service_manager = create_service_manager()
    try:
        if args.model == "ollama":
            log.info("Starting LLM service...")
            run_llm_service()

            log.info("Setting up LLM model...")
            create_llm_model()

        # Run the main conversation workflow
        trace_file = Path(args.trace_file) if args.trace_file else None
        if trace_file:
            try:
                trace_file.parent.mkdir(parents=True, exist_ok=True)
                trace_file.write_text("[]\n", encoding="utf-8")
            except OSError:
                log.exception("Failed to prepare trace file for writing")
                sys.exit(1)
        workflow.run_conversation_loop_simplified(
            args.flake, user_request, args.model, trace_file
        )

    except KeyboardInterrupt:
        log.info("\nInterrupted by user")
        sys.exit(130)
    finally:
        if args.model == "ollama":
            log.info("Stopping LLM service...")
            with contextlib.suppress(Exception):
                service_manager.stop_service("ollama")


def register_parser(parser: argparse.ArgumentParser) -> None:
    """Register the AI subcommand parser."""
    parser.add_argument(
        "request",
        nargs="?",
        help="User request for the LLM (if not provided, reads from stdin)",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the JSON output",
    )
    parser.add_argument(
        "--print-tools",
        action="store_true",
        help="Print available tools/function schemas and exit",
    )
    parser.add_argument(
        "--select",
        type=str,
        help="Select a specific service by name",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print",
        help="Print the selected service (use with --select)",
    )
    parser.add_argument(
        "--model",
        type=str,
        choices=["openai", "ollama", "claude"],
        default="claude",
        help="Model format for schemas (default: claude)",
    )
    parser.add_argument(
        "--trace-file",
        type=str,
        help="Path to write LLM interaction traces for debugging",
    )

    parser.set_defaults(func=ai_command)
