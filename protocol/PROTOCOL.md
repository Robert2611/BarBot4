# BarBot protocol

<!-- Generated from protocol/protocol.yaml by protocol/generate.py. Do not edit. -->

The Raspberry Pi talks to the mainboard over Bluetooth serial in text lines.
The mainboard talks to the extension boards over I2C. This page lists the
values both sides share. The transcripts in `transcripts/` pin the exact
exchange on the wire.

## Lines

- **Request:** `<Command> [p1] [p2]…`, ended by `\r` or `.`. Parameters are whole numbers.
- **Answers:** `ACK <cmd> [value]`, `NAK <cmd>`, `DONE <cmd>`, `ERROR <cmd> <code> <parameter>`.
- **Heartbeat:** `STATUS IDLE` or `STATUS <running command>` after 300 ms without a line.
- **Do** commands answer `ACK`, later `DONE` or `ERROR`. Only one runs at a time; while it
  runs, every line except `ABORT` is ignored. `ABORT` while nothing runs is answered with NAK.
- **Set** commands answer `ACK` or `NAK`. **Get** commands answer `ACK <cmd> <value>`.
- Until homing has finished, every line is ignored.

## Commands

Ranges are inclusive. A value outside them is answered with `NAK`.

| Command | Type | Parameters | Since | Description |
|---|---|---|---|---|
| `Delay` | Do | `duration` 1..4999 ms |  | Test command, finishes after the given time. |
| `Draft` | Do | `port` 0..11<br>`weight` 1..399 g |  | Pump the weight from a port into the glass. `ERROR` parameter: the weight still missing, in g. |
| `Crush` | Do | `weight` 1..399 g |  | Crush ice into the glass. `ERROR` parameter: the weight still missing, in g. |
| `Sugar` | Do | `weight` 1..399 g |  | Dispense sugar into the glass. `ERROR` parameter: the weight still missing, in g. |
| `Mix` | Do | `duration` ≥ 1 s |  | Stir the drink. Durations above 255 s stir for 255 s. |
| `Clean` | Do | `port` 0..11<br>`duration` 101..10000 ms |  | Run one pump for the given time, without weighing. |
| `Straw` | Do | none |  | Drop a straw into the glass. |
| `Home` | Do | none (more are ignored) |  | Move the platform to its home position. |
| `Move` | Do | `position` 0..4999 mm |  | Move the platform to a position. |
| `PlatformLED` | Set | `mode` 0..9 |  | Set the LED mode of the platform (platform_led_modes). The board waits for the balance board; NAK if it doesn't answer. |
| `SetSpeed` | Set | `speed` 1..4999 mm/s |  | Maximum speed of the platform. |
| `SetAccel` | Set | `acceleration` 1..4999 mm/s² |  | Maximum acceleration of the platform. |
| `SetBalanceCalibration` | Set | `factor` not 0 |  | Calibration factor of the balance. |
| `SetBalanceOffset` | Set | `offset` any |  | Offset (tare) of the balance. |
| `SetPumpPower` | Set | `power` 1..100 % |  | Power of the pumps for the following drafts. |
| `SetLED` | Set | `mode` 0..9 |  | Set the mode of the LED strip (led_modes). |
| `IsIdle` | Get | none (more are ignored) | v4.4.0 | Whether no command runs. Value: 1 when idle, else 0. |
| `GetFirmwareVersion` | Get | none (more are ignored) |  | The firmware version. Value: the version encoded as in firmware_version. |
| `GetWeight` | Get | none (more are ignored) |  | The weight on the balance. Value: the weight in g. |
| `HasGlas` | Get | none (more are ignored) |  | Whether a glass stands on the platform. Value: 1 when the weight is above the glass minimum, else 0. |
| `GetConnectedBoards` | Get | none (more are ignored) |  | Ping the extension boards. Value: one bit per answering board, bit n for I2C address n. |

## Error codes

Sent by the mainboard in `ERROR <cmd> <code> <parameter>`. They are never renumbered.

| Code | Firmware (`BarBotState_t`) | Python (`ErrorType`) | Meaning |
|---|---|---|---|
| 33 | `ErrorIngredientEmpty` | `INGREDIENT_EMPTY` | The weight stopped rising while drafting. |
| 34 | `ErrorCommunicationToBalance` | `BALANCE_COMMUNICATION` | The balance board sent no data. |
| 35 | `ErrorI2C` | `I2C` | An extension board did not answer on the I2C bus. |
| 36 | `ErrorStrawsEmpty` | `STRAWS_EMPTY` | The straw board reported no success. |
| 37 | `ErrorGlasRemoved` | `GLAS_REMOVED` | The glass was taken off the platform. |
| 38 | `ErrorMixingFailed` | `MIXING_FAILED` | The mixer reported no success. |
| 39 | `ErrorCrusherCoverOpen` | `CRUSHER_COVER_OPEN` | The crusher cover is open. |
| 40 | `ErrorCrusherTimeout` | `CRUSHER_TIMEOUT` | Crushing took too long. |
| 41 | `ErrorCommandAborted` | `COMMAND_ABORTED` | The Pi sent ABORT. |
| 42 | `ErrorSugarDispenserTimeout` | `SUGAR_DISPENSER_TIMEOUT` | Dispensing sugar took too long. |

The Pi reports these itself; they never appear on the wire:

| Code | Python (`ErrorType`) | Meaning |
|---|---|---|
| 0 | `NONE` | No error. |
| 101 | `COMM_ERROR` | Nothing arrived |
| 102 | `SEND_FAILED` | The command could not be sent. |
| 103 | `NO_RESULT_SENT` | A Get command was acknowledged without a value. |
| 104 | `WRONG_ANSWER` | The answer was not a valid message. |
| 105 | `NACK_RECEIVED` | The board refused the command (NAK). |
| 106 | `ANSWER_FOR_WRONG_COMMAND` | The answer belongs to another command. |

## LED strip modes (`SetLED`)

| Value | Name |
|---|---|
| 0 | `LED_TYPE_OFF` |
| 1 | `LED_TYPE_CONTINOUS` |
| 2 | `LED_TYPE_BLINK` |
| 3 | `LED_TYPE_RAINBOW` |
| 4 | `LED_TYPE_POSITION_WATERFALL` |
| 5 | `LED_TYPE_DRAFT_POSITION` |

## Platform LED modes (`PlatformLED`)

| Value | Name |
|---|---|
| 0 | `BALANCE_LED_TYPE_OFF` |
| 1 | `BALANCE_LED_TYPE_CONTINOUS` |
| 2 | `BALANCE_LED_TYPE_BLINK` |
| 3 | `BALANCE_LED_TYPE_ROTATE` |
| 4 | `BALANCE_LED_TYPE_PULSING` |
| 5 | `BALANCE_LED_TYPE_CHASE` |

## Firmware version

The version string `v<major>.<minor>.<patch>` (firmware/shared/Version.h) travels as one number, the answer of GetFirmwareVersion.
The number is `major * 10000 + minor * 100 + patch`,
so `v4.7.0` is `40700`.

## I2C (mainboard ↔ extension boards)

Every board answers the ping command (254) with its own address.

| Board | Address | Command bytes | Error values |
|---|---|---|---|
| Balance | 0x01 | `HAS_NEW_DATA` 1, `GET_DATA` 2, `SET_LED_TYPE` 3, `GET_DATA_RAW` 11 |  |
| Mixer | 0x02 | `START_MIXING` 1, `GET_IS_MIXING` 2, `GET_SUCCESSFUL` 3 |  |
| Straw | 0x03 | `DISPENSE` 1, `GET_IS_DISPENSING` 2, `GET_SUCCESSFUL` 3 |  |
| Crusher | 0x04 | `START_CRUSHING` 1, `STOP_CRUSHING` 2, `GET_ERROR` 3 | `NO_ERROR` 0, `COVER_OPEN` 1, `TIMEOUT` 2 |
| Sugar | 0x05 | `START_DISPENSING` 1, `STOP_DISPENSING` 2, `GET_ERROR` 3 | `NO_ERROR` 0, `TIMEOUT` 1 |
