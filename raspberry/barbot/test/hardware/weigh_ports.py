"""Read the balance at every pump position, to find a position where the weight jumps.

A Draft ends with DONE as soon as the balance shows the target weight, so a port
where something presses on the glass or the platform (an outlet hanging too low,
a cable) is done without pumping. This moves the platform to each port in turn,
with the glass on it, and prints what the balance shows there against the front.

Stop the BarBot app first (the board takes one Bluetooth connection), then:

    python -m barbot.test.hardware.weigh_ports COM4               # PC, board paired over Bluetooth
    python -m barbot.test.hardware.weigh_ports 30:AE:A4:9C:9E:7A  # Pi, native RFCOMM
"""
import sys
import time

from barbot.logic.config.barbot_config import BarBotConfig
from .board_link import open_board_link
from .test_transcripts_on_hardware import Board

PORT_COUNT = 12
# firmware/mainboard/include/Configuration.h: FIRST_PUMP_POSITION = 165 - HOME_DISTANCE, PUMP_DISTANCE
FIRST_PUMP_POSITION_MM = 165 - 97
PUMP_DISTANCE_MM = 50
FRONT_POSITION_MM = 0
SETTLE_SEC = 1.0
SAMPLES = 8
SAMPLE_INTERVAL_SEC = 0.25
# a Draft of 20 g is done without pumping once the weight rises this much
JUMP_WARNING_G = 10


def weigh(board: Board) -> list:
    """Several readings of the balance, a little apart"""
    weights = []
    for _ in range(SAMPLES):
        answer = board.command("GetWeight")
        if answer and answer.startswith("ACK GetWeight "):
            weights.append(int(answer.split()[2]))
        time.sleep(SAMPLE_INTERVAL_SEC)
    return weights


def weigh_at(board: Board, position_mm: int) -> list:
    """Move to a position, let the platform settle and weigh"""
    board.run_to_end(f"Move {position_mm}")
    time.sleep(SETTLE_SEC)
    return weigh(board)


def main(identifier: str):
    link = open_board_link(identifier)
    board = Board(link)
    try:
        board.wait_until_started()
        # the user's calibration, so the numbers are grams
        config = BarBotConfig()
        for line in (f"SetSpeed {config.max_speed}", f"SetAccel {config.max_accel}",
                     f"SetBalanceCalibration {int(config.balance_calibration)}",
                     f"SetBalanceOffset {int(config.balance_offset)}"):
            board.command(line)
        if not board.has_glass():
            print("Kein Glas erkannt: bitte ein leeres Glas auf die Plattform stellen.")
            return 1
        reference = weigh_at(board, FRONT_POSITION_MM)
        base = sum(reference) / len(reference)
        print(f"vorne    {base:7.1f} g  (min {min(reference)}, max {max(reference)})")
        for port in range(PORT_COUNT):
            weights = weigh_at(board, FIRST_PUMP_POSITION_MM + PUMP_DISTANCE_MM * port)
            mean = sum(weights) / len(weights)
            note = "  <-- springt" if max(weights) - base > JUMP_WARNING_G else ""
            print(f"Pumpe {port + 1:2d} {mean - base:+7.1f} g  (min {min(weights) - base:+.0f}, "
                  f"max {max(weights) - base:+.0f}){note}")
        board.run_to_end(f"Move {FRONT_POSITION_MM}")
        return 0
    finally:
        link.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
