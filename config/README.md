# Application configuration over CAN

Use the board ID and virtual address to read or write a raw unsigned 16-bit
value. Board IDs and addresses are 0–255. Callers handle the variable names,
types, and board-specific ranges.

## Command line

Run these commands from the `trev-cantools` root with a PEAK PCAN or
CANable (candleLight firmware) adapter attached and the board's application
firmware running. Adapter setup and auto-detection are described in
`flasher/README.md`.

```powershell
python -m pip install -r requirements.txt
python -m config read --board-id 0 --address 0x01
python -m config read-many --board-id 0 --address 0x01 --address 0x02
python -m config write --board-id 0 --address 0x01 --value 1000
```

All commands accept `--adapter` (`auto`, `pcan`, or `canable`; default
`auto`), `--channel` (PCAN channel name or CANable device index; default: the
detected adapter), `--bitrate` (default `500000`), and `--timeout` (default 5
seconds). With auto-detection, the chosen adapter is printed on stderr, so
stdout stays JSON only. On success, stdout contains a
single JSON object, for example `{"board_id": 0, "address": 1, "value": 1000}`.
For a write, the value is echoed after the board acknowledges it. Errors go to
stderr with exit code 1 for CAN or board errors and 2 for invalid arguments.

`read-many` uses one CAN connection for the requested addresses. It returns
`{"board_id":0,"results":[{"address":1,"value":1000},{"address":2,"error":"..."}]}`.
An address timeout or board rejection appears in its result. A connection
or transport failure exits with code 1.

## Python

```python
from config import read_variable, write_variable
from drivers.adapter import open_bus

# Or open_bus("pcan", "PCAN_USBBUS1", 500_000) / open_bus("canable", "0", 500_000).
with open_bus("auto", None, 500_000) as bus:
    current = read_variable(bus, board_id=0, address=1)
    write_variable(bus, board_id=0, address=1, value=1000)
```

The caller owns the bus. Give the config client its own receive queue,
serialize calls on that bus, and use one config client per board.
A board rejection raises `config.ConfigError` with the
numeric `status`, `board_id`, and `address`. A missing reply raises
`drivers.common.ReplyTimeout`. A write timeout can occur after the board saves
the value. Read the address before retrying.

## Wire format

All frames are extended classic CAN data frames. `BB` is the board ID and
`AA` is the virtual address.

| Frame | CAN ID | Payload |
| --- | --- | --- |
| Read request | `0xC0BBAA` | Empty |
| Write request | `0xC0BBAA` | Value low byte, value high byte |
| Read reply | `0xC1BBAA` | Status, value low byte, value high byte |
| Write reply | `0xC1BBAA` | Status |

Status 0 indicates success. Replies carry no transaction identifier, so a
late or repeated reply can match a later request to the same board and address.
