# Bootloader config CLI

Bootloader requests use extended CAN IDs of the form `0xB0BBCC` and replies
use `0xB1BBCC`. `BB` is the board ID (0–255), and `CC` is the command byte.
Set-board-ID requests use `0xB0BB05` and receive a reply on `0xB1BB05`
with the original board ID in `BB`.

The tools work with a PEAK PCAN adapter or a CANable running candleLight
(gs_usb) firmware. A PCAN adapter needs the PEAK PCAN-Basic driver on the
host. A CANable needs no extra driver on Windows: candleLight firmware
installs WinUSB automatically, and `libusb-package` supplies libusb. From the
`trev-cantools` root, install the Python dependencies and run the commands
below.

```powershell
python -m pip install -r requirements.txt
```

## Selecting an adapter

By default (`--adapter auto`) each command lists the attached PCAN channels
and CANable devices and prints the one it uses on stderr, for example
`Using CANable 0 (canable gs_usb, serial 0046...) (auto-detected).`

- If `--channel` names a detected adapter, that adapter is used.
- Otherwise, if exactly one adapter is attached, it is used, even when
  `--channel` names a PCAN channel that is not attached. This lets callers
  that always pass `--channel PCAN_USBBUS1` work with a CANable.
- If more than one adapter is attached and none matches `--channel`, the
  command lists them and exits. Pick one with `--adapter` and `--channel`.
- If nothing is detected, the command tries the PCAN channel
  (`--channel`, default `PCAN_USBBUS1`), because some PCAN-Basic versions
  cannot list channels.

Use `--adapter pcan` or `--adapter canable` to skip detection. With
`--adapter pcan`, `--channel` is a PCAN channel name (default
`PCAN_USBBUS1`). With `--adapter canable`, `--channel` is the CANable device
index (default `0`).

Only candleLight firmware is supported. A CANable that still runs the stock
slcan firmware appears as a serial COM port and will not be detected; flash
candleLight onto it first.

Each command sends one zero-length extended reset frame on
`0xD00000 | (board_id << 8)` (`0xD00300` for board ID 3), then waits 100 ms
before sending its first bootloader request.

Read the newest metadata record and bootloader version:

```powershell
python -m flasher read --board-id 1
```

Read only the bootloader version:

```powershell
python -m flasher version --board-id 1
```

This sends a zero-length extended CAN data frame on `0xB0BB06`.
The bootloader replies on `0xB1BB06` with the version as a
32-bit little endian value.

Set a device's board ID (the `--board-id` value is its current ID):

```powershell
python -m flasher set-board-id --board-id 1 --new-board-id 2
```

Omit `--new-board-id` to enter the new ID at a prompt:

```powershell
python -m flasher set-board-id --board-id 1
```

Start the flash state and report the selected target slot:

```powershell
python -m flasher start-flash --board-id 1 --image-version 42
```

Both `start-flash` and `flash` send start-flash requests repeatedly after the
reset delay, waiting up to 50 ms (or `--timeout`, if shorter) between requests
for up to one second. A valid start-flash reply
stops the retries and lets flashing continue. If no reply arrives during the
burst, the tool stops sending requests and waits up to `--timeout` more seconds
(default 1) for the reply: the bootloader erases the target slot before replying.
If this wait also expires, the command ends with an error before any image data
is sent.

Each start-flash request is an extended CAN data frame on
`0xB0BB01` with DLC 4: the required 32-bit image version in
little endian byte order. The bootloader
saves it as `image_version` for the selected slot in the metadata record.
The board replies on `0xB1BB01` with its ID and selected slot
(`0` = A, `1` = B) after erasing that slot, then enters `FLASHING`.

Write the inactive bank selected by the bootloader. Supply both bank images
because the tool does not know which slot is inactive until the device replies;
each binary must be linked for its named slot. The tool sends only the matching
image in one flash transaction, waiting for an ACK after every 8-byte frame,
then sends that image's size and CRC-32:

```powershell
python -m flasher flash --board-id 1 --image-version 42 --bank-a .\firmware_a.bin --bank-b .\firmware_b.bin
```

The firmware erases the inactive slot, programs and verifies each frame, then
checks the final image CRC before marking the slot valid and active in metadata.
Any previously valid image in the other slot remains available as a fallback.
A progress bar tracks bytes acknowledged by the device, elapsed transfer time,
and average throughput in decimal KB/s. Each image is limited to 256 KiB,
matching either two-sector slot.

After five seconds without a bootloader command, the device checks the active
image's CRC and vector table and jumps to it. If that image is invalid, it
tries the other valid slot; if neither slot contains a valid app, it stays in
the bootloader. Each binary must be linked for the slot address returned by
`start-flash` (slot A: `0x08020000`, slot B: `0x08060000`).

Select the adapter, bitrate, or reply timeout with `--adapter`, `--channel`,
`--bitrate`, and `--timeout`. Defaults are auto-detection, 500000 bits/s, and
1 second for replies outside the one-second start-flash retry window.
The script uses extended CAN data frames and waits for each response before
sending the next command, retrying start-flash as described above.

Each `flash` run writes `can-flash.log` and prints its path. Each run
overwrites the previous log, so only the latest flash is kept.
Trevware stores it in the firmware project's `flashing/` directory. When using
a standalone `trev-cantools` checkout, the CLI creates `flashing/` under the
working directory. Use `--debug-log PATH` to write it elsewhere; that file is
also overwritten.

The file is flushed during the transfer and records the selected slot, image
size and CRC, write offsets, CAN transmit attempts and replies, and any timeout
or cleanup failure. If a transfer stalls or exits early, share that run's log.
