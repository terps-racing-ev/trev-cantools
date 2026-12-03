"""Command-line access to application configuration variables."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from drivers.adapter import add_adapter_arguments, open_bus
from drivers.common import CanError, ReplyTimeout

from .client import ConfigError, DEFAULT_TIMEOUT, _validate_timeout, _validate_uint, read_variable, write_variable


def _uint_arg(maximum: int, label: str):
    def parse(text: str) -> int:
        text = text.strip()
        try:
            value = int(text, 16 if text.lower().startswith("0x") else 10)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{label} must be a decimal or 0x-prefixed integer.") from exc
        try:
            _validate_uint(value, maximum, label)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from exc
        return value

    return parse


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read or write a virtual config address over a PEAK PCAN or CANable adapter."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    read_parser = commands.add_parser("read", help="read the current value")
    read_many_parser = commands.add_parser("read-many", help="read several addresses on one connection")
    write_parser = commands.add_parser("write", help="write a value and wait for its acknowledgement")
    for command in (read_parser, read_many_parser, write_parser):
        command.add_argument("--board-id", required=True, type=_uint_arg(0xFF, "Board ID"))
        add_adapter_arguments(command)
        command.add_argument("--bitrate", type=int, default=500_000,
                             help="CAN bitrate in bits/second (default: %(default)s)")
        command.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                             help="reply timeout in seconds (default: %(default)s)")
    for command in (read_parser, write_parser):
        command.add_argument("--address", required=True, type=_uint_arg(0xFF, "Virtual address"))
    read_many_parser.add_argument("--address", required=True, action="append",
                                  type=_uint_arg(0xFF, "Virtual address"),
                                  help="virtual address (repeat for each address)")
    write_parser.add_argument("--value", required=True, type=_uint_arg(0xFFFF, "Value"))
    args = parser.parse_args(argv)
    try:
        _validate_timeout(args.timeout)
    except ValueError as exc:
        parser.error(str(exc))
    if args.bitrate <= 0:
        parser.error("--bitrate must be greater than zero")

    try:
        with open_bus(args.adapter, args.channel, args.bitrate) as bus:
            if args.command == "read-many":
                results = []
                for address in args.address:
                    try:
                        value = read_variable(bus, args.board_id, address, args.timeout)
                        results.append({"address": address, "value": value})
                    except (ConfigError, ReplyTimeout) as exc:
                        results.append({"address": address, "error": str(exc)})
                response = {"board_id": args.board_id, "results": results}
            else:
                if args.command == "read":
                    value = read_variable(bus, args.board_id, args.address, args.timeout)
                else:
                    value = args.value
                    write_variable(bus, args.board_id, args.address, value, args.timeout)
                response = {"board_id": args.board_id, "address": args.address, "value": value}
    except CanError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(response))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
