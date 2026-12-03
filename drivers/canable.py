"""Open CANable adapters running candleLight (gs_usb) firmware through python-can."""

from __future__ import annotations

import logging
from contextlib import contextmanager

from .common import Adapter, CanError, _load_can_module


LOG = logging.getLogger("trev_cantools.canable")
DEFAULT_CHANNEL = "0"
INSTALL_HINT = "install it with python -m pip install -r requirements.txt"


def _load_gs_usb():
    try:
        import usb.backend.libusb1
        from gs_usb.gs_usb import GsUsb
    except ImportError as exc:
        raise CanError(f"CANable support is missing; {INSTALL_HINT}") from exc

    # pyusb caches the first libusb1 backend it loads, and gs_usb asks for
    # the default one. Loading the copy bundled in libusb-package first means
    # Windows hosts do not need a separate libusb-1.0.dll on PATH.
    try:
        import libusb_package
    except ImportError:
        LOG.debug("libusb-package is missing; using the system libusb")
    else:
        usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)
    return GsUsb


def _describe(device) -> str:
    # String descriptors can be unreadable (for example without permission),
    # so fall back to the USB location.
    try:
        product = device.gs_usb.product or "gs_usb device"
        serial = device.serial_number
        return f"{product}, serial {serial}" if serial else product
    except Exception:
        return f"USB bus {device.bus} address {device.address}"


def detect_adapters() -> list[Adapter]:
    """Return attached gs_usb devices in the order python-can indexes them."""
    gs_usb = _load_gs_usb()
    try:
        devices = gs_usb.scan()
    except Exception as exc:
        raise CanError(f"Could not scan USB for CANable adapters: {exc}") from exc
    adapters = [
        Adapter("canable", str(index), _describe(device))
        for index, device in enumerate(devices)
    ]
    LOG.debug("Detected CANable devices: %s", [str(adapter) for adapter in adapters])
    return adapters


def _device_index(channel: str) -> int:
    try:
        index = int(channel, 10)
    except (TypeError, ValueError):
        index = -1
    if index < 0:
        raise CanError(
            f"CANable channel {channel!r} is not a device index; use 0 for the "
            "first CANable, 1 for the second, and so on."
        )
    return index


@contextmanager
def open_bus(channel: str, bitrate: int):
    """Open a CANable by device index and always shut it down on exit."""
    index = _device_index(channel)
    can = _load_can_module()
    _load_gs_usb()
    LOG.debug("Opening CANable device=%d bitrate=%d", index, bitrate)
    try:
        bus = can.Bus(interface="gs_usb", channel=index, bitrate=bitrate)
    except Exception as exc:
        raise CanError(f"Could not open CANable device {index}: {exc}") from exc
    try:
        yield bus
    finally:
        LOG.debug("Shutting down CANable device=%d", index)
        try:
            bus.shutdown()
        finally:
            _release_usb(bus)


def _release_usb(bus) -> None:
    # python-can stops the device but keeps its USB handle open. WinUSB
    # handles are exclusive, so release it to let the device be opened again.
    try:
        import usb.util

        usb.util.dispose_resources(bus.gs_usb.gs_usb)
    except Exception as exc:
        LOG.debug("Could not release CANable USB handle: %s", exc)
