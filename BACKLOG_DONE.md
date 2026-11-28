# Backlog (closed)

Archive of finished items, moved here from `BACKLOG.md`. You don't need to read
this file when working on open items. Newest first.

## B-000: Mainboard firmware doesn't build with current PlatformIO
**Area:** firmware · **Closed:** 2026-11-28 in PR #7

Without a version pin, PlatformIO resolved `espressif32` 8.x (Arduino-ESP32
core 3.x), which removed `ledcSetup`/`ledcAttachPin` used in
`firmware/mainboard/src/StateMachine.cpp`. Fixed by pinning
`platform = espressif32@^6.12.0` in `firmware/mainboard/platformio.ini`.
