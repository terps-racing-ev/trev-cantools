"""Send and receive extended CAN frames on any python-can bus."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass


LOG = logging.getLogger("trev_cantools.can")


class CanError(Exception):
    """A CAN adapter connection or frame I/O error."""


class ReplyTimeout(CanError):
    """No matching CAN reply arrived before the deadline."""


@dataclass(frozen=True)
class Adapter:
    """A detected CAN adapter and the channel used to open it."""

    kind: str
    channel: str
    description: str = ""

    def __str__(self) -> str:
        name = "PCAN" if self.kind == "pcan" else "CANable"
        label = f"{name} {self.channel}"
        return f"{label} ({self.description})" if self.description else label


def _load_can_module():
    try:
        import can
    except ImportError as exc:
        raise CanError(
            "python-can is missing; install it with "
            "python -m pip install -r requirements.txt"
        ) from exc
    return can


def send_frame(bus, arbitration_id: int, payload: bytes) -> None:
    can = _load_can_module()
    message = can.Message(
        arbitration_id=arbitration_id,
        is_extended_id=True,
        data=payload,
    )
    LOG.debug("TX request id=0x%08X dlc=%d", arbitration_id, len(payload))
    try:
        bus.send(message, timeout=1.0)
    except Exception as exc:
        raise CanError(f"CAN transmit failed: {exc}") from exc


def receive_reply(bus, expected_id: int, timeout: float, *,
                  expected_length: int | None = None) -> bytes:
    """Return a matching extended frame, optionally requiring a classic data frame and exact DLC."""
    LOG.debug("Waiting for RX id=0x%08X timeout=%gs", expected_id, timeout)
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            LOG.debug("RX timeout id=0x%08X", expected_id)
            raise ReplyTimeout(
                f"Timed out waiting for reply on extended ID 0x{expected_id:08X}. "
                "Check the CAN bitrate and wiring."
            )
        try:
            message = bus.recv(timeout=remaining)
        except Exception as exc:
            raise CanError(f"CAN receive failed: {exc}") from exc
        if message is None:
            continue
        # CANable (gs_usb) adapters echo each transmitted frame back with is_rx False.
        if message.is_rx is False:
            continue
        if LOG.isEnabledFor(logging.DEBUG) and (
            message.is_error_frame or
            (message.is_extended_id and message.arbitration_id == expected_id)
        ):
            LOG.debug("RX frame %s", message)
        if not message.is_extended_id or message.arbitration_id != expected_id:
            continue
        if expected_length is not None and (
            message.is_remote_frame or message.is_error_frame or message.is_fd
            or message.dlc != expected_length or len(message.data) != expected_length
        ):
            continue
        return bytes(message.data)
