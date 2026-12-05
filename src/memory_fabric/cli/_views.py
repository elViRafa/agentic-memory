"""Command line interface for Memory Fabric."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from memory_fabric.cli._output import _print_result


def run(args: argparse.Namespace, cwd: str, parser: argparse.ArgumentParser) -> int:
    if args.command == "digest":
        from memory_fabric.storage.digest import digest_memory, write_view_output

        digest = digest_memory(cwd, args.since)
        if args.out:
            path = write_view_output(Path(args.out).expanduser().resolve(), digest)
            _print_result({"path": str(path)}, args.json)
        elif args.json:
            _print_result({"text": digest}, True)
        else:
            print(digest, end="")
        return 0

    if args.command == "view":
        from memory_fabric.storage.digest import write_viewer

        _print_result({"path": str(write_viewer(cwd))}, args.json)
        return 0

    if args.command == "bootstrap":
        from memory_fabric.storage.bootstrap import bootstrap_steering

        result = bootstrap_steering(cwd, apply=args.apply)
        if args.json:
            _print_result(result, True)
        else:
            for draft in result["drafts"].values():
                print(draft.rstrip() + "\n")
            for section in result["preserved"]:
                print(f"Preserved {section}.")
            for warning in result["warnings"]:
                print(warning, file=sys.stderr)
        return int(bool(result["sync"] and not result["sync"].get("success")))

    return 1
