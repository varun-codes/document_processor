"""Command-line interface.

Usage:
    python -m src sample_data/documents.json
    python -m src sample_data/documents.json --format json --output summary.json

Exit codes: 0 all records valid, 1 some records invalid, 2 input could not be loaded.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .processor import ProcessorError, process_file
from .validator import ValidationContext

EXIT_OK, EXIT_INVALID_RECORDS, EXIT_LOAD_ERROR = 0, 1, 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="document_processor",
        description="Validate document metadata from JSON and produce a processing summary.",
    )
    parser.add_argument("input", type=Path, help="JSON file of document metadata records")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="output format")
    parser.add_argument("--output", type=Path, help="write the summary to this file instead of stdout")
    parser.add_argument("--no-records", action="store_true", help="omit per-record issue details")
    
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    context = ValidationContext()

    try:
        summary = process_file(args.input, context=context)
    except ProcessorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_LOAD_ERROR

    if args.format == "json":
        rendered = json.dumps(summary.to_dict(include_records=not args.no_records), indent=2)
    else:
        rendered = summary.to_text(show_records=not args.no_records)

    if args.output:
        try:
            args.output.write_text(rendered + "\n", encoding="utf-8")
            print(f"Summary written to {args.output}", file=sys.stderr)
        except OSError as exc:
            print(f"error: Could not write to {args.output}: {exc}", file=sys.stderr)
            return EXIT_LOAD_ERROR
    else:
        print(rendered)

    return EXIT_OK if summary.invalid_records == 0 else EXIT_INVALID_RECORDS


if __name__ == "__main__":
    sys.exit(main())
