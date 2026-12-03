---
name: trev-can-flashing
description: Flash STM32F4 application firmware over CAN through the TREV bootloader, and read or change bootloader metadata (board ID, active slot, image versions, bootloader version) with the trev-cantools `flasher` CLI and a PEAK PCAN or CANable adapter. Use when the user asks to flash, update, or reprogram a TREV board over CAN, check which firmware slot or version a board runs, read the bootloader version, or change a board's ID.
---

# Flashing over CAN with trev-cantools

The `flasher` package talks to the TREV F4 CAN bootloader through a PEAK PCAN
or CANable adapter, detected automatically. `flasher/README.md` holds the full protocol; this skill covers how to
run it safely.

## Before running anything

1. Find the `trev-cantools` root (the folder containing `flasher/`, `config/`,
   and `drivers/`). In Trevware firmware projects it is the
   `flashing/trev-cantools` submodule. If that folder is empty, run
   `git submodule update --init flashing/trev-cantools` from the firmware repo.
2. Run every command from the `trev-cantools` root. The packages import
   `drivers` as a top-level module, so `python -m flasher` fails elsewhere.
3. Install dependencies once: `python -m pip install -r requirements.txt`.
   A PEAK PCAN adapter also needs the PCAN-Basic driver. A CANable must run
   candleLight (gs_usb) firmware and needs no other driver.
4. Get the board ID. In a Trevware project it is `board_id` in
   `trevware.config.yaml` at the firmware repo root. Confirm it with the user
   if more than one board shares the bus.
5. Close other programs that hold the CAN adapter (for example the GUIs in a
   firmware repo's `tools/` folder). An adapter usually cannot be opened
   twice.

## Every command resets the board

Each `flasher` command first sends a reset frame on
`0xD00000 | (board_id << 8)`, so the board drops out of its application into
the bootloader. The bootloader jumps back to the app after 5 seconds without
a bootloader command. Even `read` and `version` interrupt the running
firmware. Tell the user before running any `flasher` command against a board
that may be in use, such as one on a powered car.

## Commands

All commands take `--board-id` (0-255) and the connection options
`--adapter` (`auto`, `pcan`, or `canable`; default `auto`), `--channel`
(PCAN channel name or CANable device index), `--bitrate` (default `500000`),
and `--timeout` (default 1 second). With `auto`, the command prints the
adapter it picked on stderr; see `flasher/README.md` for the selection rules. Exit code 0 means success, 1 a CAN, protocol,
or image error (message on stderr starting with `error:`), and 2 bad
arguments.

| Goal | Command |
| --- | --- |
| Read metadata record and bootloader version | `python -m flasher read --board-id N` |
| Read bootloader version only | `python -m flasher version --board-id N` |
| Flash firmware | `python -m flasher flash --board-id N --image-version V --bank-a A.bin --bank-b B.bin` |
| Enter flash state only (erases a slot) | `python -m flasher start-flash --board-id N --image-version V` |
| Change board ID | `python -m flasher set-board-id --board-id N --new-board-id M` |

Read-only commands (`read`, `version`) need no confirmation beyond the reset
warning above.

## Flashing firmware

1. Confirm the target board ID and image version with the user. The image
   version is a 32-bit integer saved in the slot's metadata. Trevware projects
   keep it as `firmware_version` in `trevware.config.yaml`.
2. Build both bank images. The bootloader picks the inactive slot, so the tool
   needs a binary linked for each slot: slot A at `0x08020000`, slot B at
   `0x08060000`. In a Trevware project, run
   `make -f flashing/STM32Make.make bank-a bank-b` from the firmware repo root
   (add `DEBUG=0` for a release build). The outputs are
   `build/debug/bank-a/<TARGET>-bank-a.bin` and
   `build/debug/bank-b/<TARGET>-bank-b.bin` (`build/release/...` when
   `DEBUG=0`). `<TARGET>` is the `TARGET` in `flashing/STM32Make.make`.
3. Check that both files exist, are not empty, and are at most 256 KiB
   (262144 bytes). Use the `.bin` files, not `.elf` or `.hex`.
4. Run the flash from the `trev-cantools` root, with paths relative to it or
   absolute:

   ```powershell
   python -m flasher flash --board-id 1 --image-version 42 `
     --bank-a ..\..\build\debug\bank-a\VCU-Firmware-bank-a.bin `
     --bank-b ..\..\build\debug\bank-b\VCU-Firmware-bank-b.bin
   ```

   A progress bar on stderr tracks the transfer. Success ends with
   `Image written: <size> bytes, CRC-32 0x..., slot A|B.`
   Every `flash` run also writes a debug log and prints its path on stderr as
   `CAN flash debug log: <path>`. The log goes to the firmware project's
   `flashing/can-flash.log`, or to the file given with `--debug-log PATH`.
   Each flash overwrites the previous log. If a flash fails or stalls, read
   that log right away, before another flash replaces it, and give the user
   its path.
5. Verify with `python -m flasher read --board-id N`. `active_slot` should be
   the slot the flash reported, and `image_version_a` or `image_version_b`
   should hold the new version. Remember this read resets the board again.

The previous valid image stays in the other slot as a fallback, so a failed or
interrupted flash leaves the board bootable. If the new image fails its CRC or
vector table check at boot, the bootloader runs the other valid slot.

Do not run `start-flash` on its own unless the user asks for it. It erases the
inactive slot and leaves the board in the flashing state without writing an
image.

## Changing a board ID

`set-board-id` saves a new ID to flash, and the board stops answering on the
old ID. Confirm both IDs with the user, and check that no other board on the
bus already uses the new ID (`python -m flasher version --board-id M` should
time out). Always pass `--new-board-id`: without it the command waits for
input at an interactive prompt. After the change, update `board_id` in the
project's `trevware.config.yaml` if the user wants the firmware project to
match.

## Troubleshooting

| Error | Likely cause and fix |
| --- | --- |
| `Could not open PCAN channel` | Adapter unplugged, PCAN-Basic driver missing, wrong `--channel`, or another program holds the channel. After `No PCAN or CANable adapter detected`, the text in parentheses says why detection failed. |
| `Could not open CANable device N` | Another program holds the CANable, or the index is wrong. |
| `Found more than one CAN adapter` | Pick one with `--adapter pcan --channel PCAN_USBBUSn` or `--adapter canable --channel N`. |
| `CANable support is missing` | Run `python -m pip install -r requirements.txt`. |
| `python-can is missing` | Run `python -m pip install -r requirements.txt`. |
| `No start-flash reply ... waiting for slot erase` | Wrong board ID, wrong bitrate, missing bus termination, board unpowered, or the board firmware lacks a bootloader. Slot erase can be slow; retry with `--timeout 3`. |
| `Timed out waiting for reply on extended ID 0x00B1....` | Same checks as above. The board may also have changed ID. |
| `The device has no valid configuration record yet.` | The bootloader has never written metadata. Flash an image first. |
| `Device rejected data at offset ...` | The board failed to program or verify a frame. Retry the flash; the other slot is still intact. |
| `Device rejected the image size or CRC-32.` | The transfer was corrupted or the image exceeds the slot. Rebuild and retry. |
| `Image is N bytes; maximum supported size is 262144 bytes.` | The image does not fit a slot. Reduce code size or use a release build. |
