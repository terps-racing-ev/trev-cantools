---
name: trev-can-config
description: Read and write TREV board application config variables (EEPROM-backed 16-bit values at virtual addresses) over CAN with the trev-cantools `config` CLI or Python API and a PEAK PCAN or CANable adapter. Use when the user asks to read, check, change, set, or back up a config value, parameter, or setting on a running TREV board, such as a task delay or debug mode on the VCU.
---

# Config management over CAN with trev-cantools

The `config` package reads and writes raw unsigned 16-bit values at virtual
addresses 0-255 on a board running its application firmware. It knows nothing
about variable names, types, or ranges; those come from the firmware project.
`config/README.md` holds the full wire format.

## Before running anything

1. Find the `trev-cantools` root (the folder containing `flasher/`, `config/`,
   and `drivers/`). In Trevware firmware projects it is the
   `flashing/trev-cantools` submodule. If that folder is empty, run
   `git submodule update --init flashing/trev-cantools` from the firmware repo.
2. Run every command from the `trev-cantools` root. The packages import
   `drivers` as a top-level module, so `python -m config` fails elsewhere.
3. Install dependencies once: `python -m pip install -r requirements.txt`.
   A PEAK PCAN adapter also needs the PCAN-Basic driver. A CANable must run
   candleLight (gs_usb) firmware and needs no other driver.
4. Get the board ID. In a Trevware project it is `board_id` in
   `trevware.config.yaml` at the firmware repo root.
5. Close other programs that hold the CAN adapter (for example
   `tools/pcan_config.py` in a firmware repo). An adapter usually cannot be
   opened twice.
6. The board must be running its application, not the bootloader. After any
   `flasher` command, wait at least 5 seconds for the bootloader to jump back
   to the app.

## Map names to addresses

Look for the firmware project's variable table before touching any address.
In Trevware projects it is `config.json` at the firmware repo root:

```json
{ "values": [
  { "name": "CTRL CAN Manager Task Delay (ms)", "address": 1,
    "data_type": "uint16", "default_value": 10, "min_value": 0, "max_value": 1000 }
] }
```

- Resolve the user's variable name to its `address`. If no entry matches, ask
  instead of guessing an address.
- `data_type` is `uint16` or `bool`. A `bool` is stored as 0 or 1.
- Report values with their names and types, not only raw numbers.
- If the project has no table, work with raw addresses only when the user
  supplies them.

## Commands

All commands take `--board-id` (0-255), `--adapter` (`auto`, `pcan`, or
`canable`; default `auto`), `--channel` (PCAN channel name or CANable device
index), `--bitrate` (default `500000`), and `--timeout` (default 5
seconds). Board IDs, addresses, and values accept decimal or `0x` hex.

```powershell
python -m config read --board-id 0 --address 0x01
python -m config read-many --board-id 0 --address 1 --address 2 --address 3
python -m config write --board-id 0 --address 0x01 --value 1000
```

On success, stdout is one JSON object:

- `read` and `write`: `{"board_id": 0, "address": 1, "value": 1000}`
- `read-many`: `{"board_id": 0, "results": [{"address": 1, "value": 1000}, {"address": 2, "error": "..."}]}`

Exit code 0 means success, 1 a CAN or board error (message on stderr starting
with `error:`), and 2 bad arguments. A per-address timeout or rejection in
`read-many` appears in that address's `error` field and still exits 0, so
check each result.

Use `read-many` to read several addresses or to dump the whole table, since
it opens the CAN channel once.

## Writing a value

A write saves the value to the board's EEPROM, and it persists across resets.

1. Resolve the address and check the new value against the table's
   `min_value` and `max_value` (0 or 1 for `bool`). The CLI only enforces
   0-65535. The firmware rejects values outside its own limits with
   `EEPROM_INVALID_ARGUMENT`, and those limits can be stricter than the
   table's (in VCU firmware they live in `Core/Src/data/config.c`).
2. Read the current value first and show the user the change
   (name, address, old value, new value). Get confirmation before writing,
   unless the user already gave the exact value and board.
3. Run `write`. Success means the board acknowledged the value.
4. Read the address back to confirm it changed.

If a write times out, the board may still have saved the value. Read the
address before retrying instead of repeating the write blindly.

## Python API

For scripts that need more than the CLI:

```python
from config import ConfigError, read_variable, write_variable
from drivers.adapter import open_bus
from drivers.common import ReplyTimeout

with open_bus("auto", None, 500_000) as bus:
    current = read_variable(bus, board_id=0, address=1)
    write_variable(bus, board_id=0, address=1, value=1000)
```

The caller owns the bus. Serialize calls on it and use one client per board.
`ConfigError` carries `status`, `board_id`, and `address`; `ReplyTimeout` means
no reply arrived. Replies carry no transaction ID, so a late reply can match a
later request to the same board and address.

## Board status codes

| Status | Name | Meaning |
| --- | --- | --- |
| 1 | `EEPROM_NOT_FOUND` | The firmware does not define that address. Check the address against the table and the firmware's own config list. Unwritten but defined addresses read back as their firmware default, not as this error. |
| 2 | `EEPROM_INVALID_ARGUMENT` | The value is outside the firmware's min/max for that address. The firmware's limits can differ from the project table. |
| 3 | `EEPROM_NOT_INITIALIZED` | The board's EEPROM emulation has not started. Check the firmware. |
| 4 | `EEPROM_FLASH_ERROR` | Writing flash failed on the board. Retry once, then report it. |

## Troubleshooting

| Error | Likely cause and fix |
| --- | --- |
| `Could not open PCAN channel` | Adapter unplugged, PCAN-Basic driver missing, wrong `--channel`, or another program holds the channel. After `No PCAN or CANable adapter detected`, the text in parentheses says why detection failed. |
| `Could not open CANable device N` | Another program holds the CANable, or the index is wrong. |
| `Found more than one CAN adapter` | Pick one with `--adapter pcan --channel PCAN_USBBUSn` or `--adapter canable --channel N`. |
| `CANable support is missing` | Run `python -m pip install -r requirements.txt`. |
| `No read reply from board N, address 0x..` | Wrong board ID or bitrate, board unpowered, board still in the bootloader, or firmware without config-over-CAN support. |
| `No write acknowledgement ...` | Same as above, but the value may have been saved. Read before retrying. |
