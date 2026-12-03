"""Choose and open a CAN adapter: PEAK PCAN, CANable, or whichever is attached."""

from __future__ import annotations

import argparse
import logging
import sys
from contextlib import contextmanager
from typing import Sequence

from . import canable, pcan
from .common import Adapter, CanError


LOG = logging.getLogger("trev_cantools.adapter")
ADAPTER_CHOICES = ("auto", "pcan", "canable")
_DRIVERS = {"pcan": pcan, "canable": canable}


def add_adapter_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--adapter",
        choices=ADAPTER_CHOICES,
        default="auto",
        help="CAN adapter type; auto uses the attached PCAN or CANable (default: %(default)s)",
    )
    parser.add_argument(
        "--channel",
        help=(
            "PCAN channel name such as PCAN_USBBUS1, or CANable device index "
            "such as 0 (default: PCAN_USBBUS1 or 0; with auto, the detected adapter)"
        ),
    )


def _detect() -> tuple[list[Adapter], list[str]]:
    adapters: list[Adapter] = []
    problems: list[str] = []
    for kind, driver in _DRIVERS.items():
        try:
            adapters.extend(driver.detect_adapters())
        except CanError as exc:
            LOG.debug("Skipped %s detection: %s", kind, exc)
            problems.append(str(exc))
    return adapters, problems


def detect_adapters() -> list[Adapter]:
    """Return every attached PCAN channel and CANable device that can be found."""
    return _detect()[0]


def choose_adapter(channel: str | None, adapters: Sequence[Adapter]) -> Adapter:
    """Pick the adapter whose channel matches, else the only one attached."""
    if channel is not None:
        matches = [adapter for adapter in adapters if adapter.channel == channel]
        if len(matches) == 1:
            return matches[0]
    if len(adapters) == 1:
        return adapters[0]
    if not adapters:
        raise CanError("No PCAN or CANable adapter found.")
    listing = "; ".join(str(adapter) for adapter in adapters)
    raise CanError(
        f"Found more than one CAN adapter: {listing}. "
        "Select one with --adapter and --channel."
    )


def resolve_adapter(adapter: str, channel: str | None) -> Adapter:
    """Return the adapter to open, detecting attached hardware when adapter is auto."""
    if adapter in _DRIVERS:
        return Adapter(adapter, channel or _DRIVERS[adapter].DEFAULT_CHANNEL)
    if adapter != "auto":
        raise CanError(f"Unknown CAN adapter {adapter!r}; use one of {', '.join(ADAPTER_CHOICES)}.")

    adapters, problems = _detect()
    if not adapters:
        # Some PCAN-Basic versions cannot list channels, so fall back to the
        # PCAN channel these tools opened before detection existed.
        fallback = Adapter("pcan", channel or pcan.DEFAULT_CHANNEL)
        details = f" ({' '.join(problems)})" if problems else ""
        print(f"No PCAN or CANable adapter detected{details}. Trying {fallback}.", file=sys.stderr)
        LOG.debug("No adapter detected; falling back to %s", fallback)
        return fallback

    chosen = choose_adapter(channel, adapters)
    print(f"Using {chosen} (auto-detected).", file=sys.stderr)
    LOG.debug("Auto-detected %s from %s", chosen, [str(item) for item in adapters])
    return chosen


@contextmanager
def open_bus(adapter: str = "auto", channel: str | None = None, bitrate: int = 500_000):
    """Open the selected or detected adapter and always shut it down on exit."""
    chosen = resolve_adapter(adapter, channel)
    with _DRIVERS[chosen.kind].open_bus(chosen.channel, bitrate) as bus:
        yield bus
