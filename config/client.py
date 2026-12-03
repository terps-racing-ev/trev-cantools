"""Client for the application config CAN protocol used by VCU firmware."""

from __future__ import annotations

import math
import time

from drivers.common import CanError, ReplyTimeout, receive_reply, send_frame


REQUEST_BASE = 0xC00000
REPLY_BASE = 0xC10000
DEFAULT_TIMEOUT = 5.0
STATUS_NAMES = {
    1: "EEPROM_NOT_FOUND",
    2: "EEPROM_INVALID_ARGUMENT",
    3: "EEPROM_NOT_INITIALIZED",
    4: "EEPROM_FLASH_ERROR",
}


class ConfigError(CanError):
    """The board replied with a nonzero EEPROM status."""

    def __init__(self, status: int, board_id: int, address: int):
        self.status = status
        self.board_id = board_id
        self.address = address
        reason = STATUS_NAMES.get(status, "Unknown EEPROM status")
        super().__init__(f"Board {board_id}, address 0x{address:02X} returned {reason} ({status}).")


def _validate_uint(value: int, maximum: int, label: str) -> None:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"{label} must be an integer from 0 through {maximum}.")


def _validate_timeout(timeout: float) -> None:
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Timeout must be finite and positive.")


def _exchange(bus, board_id: int, address: int, payload: bytes,
              reply_length: int, timeout: float) -> bytes:
    _validate_uint(board_id, 0xFF, "Board ID")
    _validate_uint(address, 0xFF, "Virtual address")
    _validate_timeout(timeout)
    target = (board_id << 8) | address

    # A pre-existing reply could match because the protocol has no sequence number.
    # Bound the drain so continuous CAN traffic cannot delay a request indefinitely.
    drain_deadline = time.monotonic() + 0.05
    try:
        for _ in range(256):
            if time.monotonic() >= drain_deadline or bus.recv(timeout=0) is None:
                break
    except Exception as exc:
        raise CanError(f"CAN receive failed: {exc}") from exc

    send_frame(bus, REQUEST_BASE | target, payload)
    try:
        reply = receive_reply(bus, REPLY_BASE | target, timeout, expected_length=reply_length)
    except ReplyTimeout as exc:
        action = "write acknowledgement" if payload else "read reply"
        message = f"No {action} from board {board_id}, address 0x{address:02X}."
        if payload:
            message += " The write may have committed. Read the address before retrying."
        raise ReplyTimeout(message) from exc
    if reply[0] != 0:
        raise ConfigError(reply[0], board_id, address)
    return reply


def read_variable(bus, board_id: int, address: int,
                  timeout: float = DEFAULT_TIMEOUT) -> int:
    """Read the unsigned 16-bit value returned by the board for a virtual address."""
    reply = _exchange(bus, board_id, address, b"", 3, timeout)
    return int.from_bytes(reply[1:], "little")


def write_variable(bus, board_id: int, address: int, value: int,
                   timeout: float = DEFAULT_TIMEOUT) -> None:
    """Write an unsigned 16-bit value and return after the board acknowledges it."""
    _validate_uint(value, 0xFFFF, "Value")
    _exchange(bus, board_id, address, value.to_bytes(2, "little"), 1, timeout)
