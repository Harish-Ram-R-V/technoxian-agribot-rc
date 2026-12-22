#!/usr/bin/env python3
"""
One-time interactive calibration tool for AgriBot's 3x Dynamixel XM540-W270-R servos.
Disables torque so you can position each joint by hand, records signed 32-bit ticks
(Mode 4 Extended Position Control), and writes arm_limits.json.
"""

import json
import os
import sys

from dynamixel_sdk import COMM_SUCCESS, PacketHandler, PortHandler

U2D2_PORT = "/dev/serial/by-id/usb-FTDI_USB__-__Serial_Converter_FTA2W8F8-if00-port0"
DXL_BAUDRATE = 1_000_000
PROTOCOL_VERSION = 2.0

ADDR_TORQUE_ENABLE = 64
ADDR_PRESENT_POSITION = 132

JOINTS = [
    ("gripper", 1, "fully CLOSED", "fully OPEN"),
    ("elbow", 2, "safe MIN angle (folded)", "safe MAX angle (extended)"),
    ("shoulder", 3, "safe MIN angle (lowered)", "safe MAX angle (raised)"),
]

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arm_limits.json")


def to_signed_32(val: int) -> int:
    val &= 0xFFFFFFFF
    return val - 0x100000000 if val >= 0x80000000 else val


def read_tick(port: PortHandler, pkt: PacketHandler, dxl_id: int) -> int:
    raw, res, _ = pkt.read4ByteTxRx(port, dxl_id, ADDR_PRESENT_POSITION)
    if res != COMM_SUCCESS:
        raise RuntimeError(f"Failed reading position for ID {dxl_id}: {pkt.getTxRxResult(res)}")
    return to_signed_32(raw)


def main() -> None:
    port = PortHandler(U2D2_PORT)
    pkt = PacketHandler(PROTOCOL_VERSION)

    if not port.openPort() or not port.setBaudRate(DXL_BAUDRATE):
        print(f"ERROR: Could not open {U2D2_PORT} at {DXL_BAUDRATE} baud.", file=sys.stderr)
        sys.exit(1)

    print("WARNING: Physically support the aluminum arm before disabling torque!")
    input("Press Enter to disable torque on ID 1, ID 2, and ID 3... ")

    for _, dxl_id, _, _ in JOINTS:
        pkt.write1ByteTxRx(port, dxl_id, ADDR_TORQUE_ENABLE, 0)

    limits = {"calibrated": True}
    try:
        for name, dxl_id, min_desc, max_desc in JOINTS:
            print(f"\n--- Calibrating {name.upper()} (ID {dxl_id}) ---")
            input(f"Move {name} to {min_desc} and press Enter: ")
            min_tick = read_tick(port, pkt, dxl_id)

            input(f"Move {name} to {max_desc} and press Enter: ")
            max_tick = read_tick(port, pkt, dxl_id)

            invert_raw = input("Invert RC direction? (y/N): ").strip().lower()
            limits[name] = {
                "id": dxl_id,
                "min_tick": min_tick,
                "max_tick": max_tick,
                "invert": invert_raw == "y",
            }
            print(f"Recorded {name}: min={min_tick}, max={max_tick}, invert={limits[name]['invert']}")

        with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
            json.dump(limits, f, indent=2)
        print(f"\nSaved calibrated limits to {OUTPUT_PATH}")
    finally:
        port.closePort()


if __name__ == "__main__":
    main()