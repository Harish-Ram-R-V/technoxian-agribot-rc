#!/usr/bin/env python3
"""
AgriBot v1.0 — Raspberry Pi 5 Manipulator Controller
Reads FlySky iBUS frames on UART0 (/dev/ttyAMA0) in a dedicated thread and drives
3x Dynamixel XM540-W270-R servos over a persistent U2D2 path at 1 Mbps in
Extended Position Control Mode (Mode 4) with EEPROM/RAM current limits.

NOTE: Placeholder current-limit and profile constants below should be verified
against your tested SD-card values once you have access to the Pi 5.
"""

import json
import os
import signal
import struct
import sys
import threading
import time

import serial
from dynamixel_sdk import COMM_SUCCESS, PacketHandler, PortHandler

# ---------- HARDWARE PATHS & BUS CONFIG ----------
U2D2_PORT = "/dev/serial/by-id/usb-FTDI_USB__-__Serial_Converter_FTA2W8F8-if00-port0"
DXL_BAUDRATE = 1_000_000  # 1 Mbps
PROTOCOL_VERSION = 2.0

IBUS_PORT = "/dev/ttyAMA0"
IBUS_BAUDRATE = 115_200
IBUS_FRAME_LEN = 32
IBUS_HEADER = b"\x20\x40"
IBUS_TIMEOUT_S = 0.25

# ---------- DYNAMIXEL XM540-W270-R CONTROL TABLE (PROTOCOL 2.0) ----------
ADDR_OPERATING_MODE = 11        # 1 byte, EEPROM (4 = Extended Position Control)
ADDR_CURRENT_LIMIT = 38         # 2 bytes, EEPROM (2.69 mA / unit)
ADDR_TORQUE_ENABLE = 64         # 1 byte, RAM
ADDR_GOAL_CURRENT = 102         # 2 bytes, RAM (signed, 2.69 mA / unit)
ADDR_PROFILE_ACCELERATION = 108 # 4 bytes, RAM
ADDR_PROFILE_VELOCITY = 112     # 4 bytes, RAM
ADDR_GOAL_POSITION = 116        # 4 bytes, RAM (signed 32-bit ticks)
ADDR_PRESENT_CURRENT = 126      # 2 bytes, RAM (signed, 2.69 mA / unit)
ADDR_PRESENT_POSITION = 132     # 4 bytes, RAM (signed 32-bit ticks)

OPERATING_MODE_EXT_POS = 4
CURRENT_UNIT_MA = 2.69

# ---------- SERVO TUNING (VERIFY AGAINST YOUR LIVE PI 5 VALUES) ----------
# Current limit values are raw Dynamixel units (1 unit ~= 2.69 mA on XM540-W270-R).
SERVOS = {
    "gripper": {
        "id": 1,
        "rc_index": 3,          # CH4 (0-indexed)
        "current_limit": 400,   # ~1.08 A gentle cap for apple plucking
        "profile_vel": 80,
        "profile_acc": 20,
    },
    "elbow": {
        "id": 2,
        "rc_index": 5,          # CH6 (0-indexed)
        "current_limit": 700,   # ~1.88 A
        "profile_vel": 60,
        "profile_acc": 15,
    },
    "shoulder": {
        "id": 3,
        "rc_index": 4,          # CH5 (0-indexed)
        "current_limit": 1100,  # ~2.96 A for aluminum extrusion link leverage
        "profile_vel": 45,
        "profile_acc": 12,
    },
}

LIMITS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arm_limits.json")
LOOP_PERIOD_S = 0.02        # 50 Hz control loop
LOG_PERIOD_S = 0.50         # Shoulder current + RC telemetry log interval
TICK_DEADBAND = 3           # Suppresses minor stick jitter
DISABLE_TORQUE_ON_EXIT = False  # Keep False so a raised arm does not drop on stop

# ---------- SHARED THREAD STATE ----------
ibus_lock = threading.Lock()
latest_channels = None
last_ibus_time = 0.0
running = True


def to_signed_16(val: int) -> int:
    val &= 0xFFFF
    return val - 0x10000 if val >= 0x8000 else val


def to_signed_32(val: int) -> int:
    val &= 0xFFFFFFFF
    return val - 0x100000000 if val >= 0x80000000 else val


def to_unsigned_32(val: int) -> int:
    return val & 0xFFFFFFFF


def map_rc_to_tick(rc_val: int, min_tick: int, max_tick: int, invert: bool = False) -> int:
    clamped = max(1000, min(2000, rc_val))
    norm = (clamped - 1000) / 1000.0
    if invert:
        norm = 1.0 - norm
    return int(round(min_tick + norm * (max_tick - min_tick)))


def load_limits(path: str) -> dict:
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Missing {path}. Run calibrate_arm.py first to record safe joint limits."
        )
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not data.get("calibrated", False):
        raise RuntimeError(
            "arm_limits.json contains uncalibrated template values ('calibrated': false). "
            "Run calibrate_arm.py before energizing servos."
        )
    return data


def ibus_reader_thread() -> None:
    """Dedicated UART thread reading and checksum-verifying 32-byte FlySky iBUS packets."""
    global latest_channels, last_ibus_time
    buf = bytearray()
    ser = None

    while running:
        try:
            if ser is None or not ser.is_open:
                ser = serial.Serial(IBUS_PORT, IBUS_BAUDRATE, timeout=0.05)
                buf.clear()

            chunk = ser.read(64)
            if chunk:
                buf.extend(chunk)

            while len(buf) >= IBUS_FRAME_LEN:
                idx = buf.find(IBUS_HEADER)
                if idx == -1:
                    if len(buf) > 1:
                        del buf[:-1]
                    break
                if idx > 0:
                    del buf[:idx]
                if len(buf) < IBUS_FRAME_LEN:
                    break

                frame = bytes(buf[:IBUS_FRAME_LEN])
                expected_cs = (0xFFFF - sum(frame[:30])) & 0xFFFF
                actual_cs = struct.unpack("<H", frame[30:32])[0]

                if expected_cs == actual_cs:
                    channels = struct.unpack("<14H", frame[2:30])
                    with ibus_lock:
                        latest_channels = list(channels)
                        last_ibus_time = time.monotonic()
                    del buf[:IBUS_FRAME_LEN]
                else:
                    del buf[:1]
        except serial.SerialException as exc:
            print(f"[iBUS] Serial error on {IBUS_PORT}: {exc}. Retrying...", flush=True)
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
                ser = None
            time.sleep(0.5)

    if ser is not None and ser.is_open:
        ser.close()


def configure_servo(port: PortHandler, pkt: PacketHandler, name: str, cfg: dict) -> int:
    """Checks/writes EEPROM Mode 4 & Current Limit only if changed, sets RAM limits, enables torque."""
    dxl_id = cfg["id"]

    mode, res, err = pkt.read1ByteTxRx(port, dxl_id, ADDR_OPERATING_MODE)
    if res != COMM_SUCCESS:
        raise RuntimeError(f"[{name} ID {dxl_id}] Failed reading Operating Mode: {pkt.getTxRxResult(res)}")

    cur_lim, res, err = pkt.read2ByteTxRx(port, dxl_id, ADDR_CURRENT_LIMIT)
    if res != COMM_SUCCESS:
        raise RuntimeError(f"[{name} ID {dxl_id}] Failed reading Current Limit: {pkt.getTxRxResult(res)}")

    # EEPROM registers require Torque OFF; write only if values differ to preserve EEPROM life
    if mode != OPERATING_MODE_EXT_POS or cur_lim != cfg["current_limit"]:
        pkt.write1ByteTxRx(port, dxl_id, ADDR_TORQUE_ENABLE, 0)
        if mode != OPERATING_MODE_EXT_POS:
            res, err = pkt.write1ByteTxRx(port, dxl_id, ADDR_OPERATING_MODE, OPERATING_MODE_EXT_POS)
            if res != COMM_SUCCESS or err != 0:
                raise RuntimeError(f"[{name} ID {dxl_id}] Failed setting Mode 4.")
        if cur_lim != cfg["current_limit"]:
            res, err = pkt.write2ByteTxRx(port, dxl_id, ADDR_CURRENT_LIMIT, cfg["current_limit"])
            if res != COMM_SUCCESS or err != 0:
                raise RuntimeError(f"[{name} ID {dxl_id}] Failed setting EEPROM Current Limit.")

    # RAM limits & smooth motion profiles
    pkt.write2ByteTxRx(port, dxl_id, ADDR_GOAL_CURRENT, cfg["current_limit"])
    pkt.write4ByteTxRx(port, dxl_id, ADDR_PROFILE_ACCELERATION, cfg["profile_acc"])
    pkt.write4ByteTxRx(port, dxl_id, ADDR_PROFILE_VELOCITY, cfg["profile_vel"])

    # Sync Goal Position to current physical position before enabling torque to prevent startup jerk
    raw_pos, res, err = pkt.read4ByteTxRx(port, dxl_id, ADDR_PRESENT_POSITION)
    if res != COMM_SUCCESS:
        raise RuntimeError(f"[{name} ID {dxl_id}] Failed reading Present Position.")
    start_pos = to_signed_32(raw_pos)

    pkt.write4ByteTxRx(port, dxl_id, ADDR_GOAL_POSITION, to_unsigned_32(start_pos))
    pkt.write1ByteTxRx(port, dxl_id, ADDR_TORQUE_ENABLE, 1)
    print(
        f"[DXL] {name.capitalize()} (ID {dxl_id}) ready | Mode=4 | "
        f"CurrentLimit={cfg['current_limit']} (~{cfg['current_limit'] * CURRENT_UNIT_MA:.0f} mA) | "
        f"StartTick={start_pos}",
        flush=True,
    )
    return start_pos


def handle_exit(signum, frame) -> None:
    global running
    running = False


def main() -> None:
    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    limits = load_limits(LIMITS_FILE)

    port = PortHandler(U2D2_PORT)
    pkt = PacketHandler(PROTOCOL_VERSION)

    while running:
        if port.openPort() and port.setBaudRate(DXL_BAUDRATE):
            break
        print(f"[DXL] Waiting for U2D2 at {U2D2_PORT}...", flush=True)
        time.sleep(1.0)

    if not running:
        return

    last_sent = {}
    for name, cfg in SERVOS.items():
        last_sent[name] = configure_servo(port, pkt, name, cfg)

    reader = threading.Thread(target=ibus_reader_thread, daemon=True)
    reader.start()
    print("[AgriBot] Pi 5 manipulator controller active.", flush=True)

    last_log = 0.0
    try:
        while running:
            loop_start = time.monotonic()

            with ibus_lock:
                channels = list(latest_channels) if latest_channels is not None else None
                pkt_age = loop_start - last_ibus_time

            targets = {}
            if channels is not None and pkt_age <= IBUS_TIMEOUT_S:
                for name, cfg in SERVOS.items():
                    rc_val = channels[cfg["rc_index"]]
                    if 900 <= rc_val <= 2100:
                        lim = limits[name]
                        target = map_rc_to_tick(
                            rc_val,
                            lim["min_tick"],
                            lim["max_tick"],
                            lim.get("invert", False),
                        )
                        targets[name] = target
                        if abs(target - last_sent[name]) >= TICK_DEADBAND:
                            pkt.write4ByteTxRx(
                                port,
                                cfg["id"],
                                ADDR_GOAL_POSITION,
                                to_unsigned_32(target),
                            )
                            last_sent[name] = target

            if loop_start - last_log >= LOG_PERIOD_S:
                last_log = loop_start
                raw_cur, res, _ = pkt.read2ByteTxRx(
                    port, SERVOS["shoulder"]["id"], ADDR_PRESENT_CURRENT
                )
                shoulder_ma = to_signed_16(raw_cur) * CURRENT_UNIT_MA if res == COMM_SUCCESS else float("nan")
                rc_state = "OK" if (channels is not None and pkt_age <= IBUS_TIMEOUT_S) else "WAIT/FAILSAFE"
                print(
                    f"[Status] RC={rc_state} | Targets={targets or last_sent} | "
                    f"Shoulder={shoulder_ma:.0f} mA",
                    flush=True,
                )

            elapsed = time.monotonic() - loop_start
            if elapsed < LOOP_PERIOD_S:
                time.sleep(LOOP_PERIOD_S - elapsed)
    finally:
        if DISABLE_TORQUE_ON_EXIT:
            for cfg in SERVOS.values():
                pkt.write1ByteTxRx(port, cfg["id"], ADDR_TORQUE_ENABLE, 0)
        port.closePort()
        print("[AgriBot] Manipulator controller stopped cleanly.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[FATAL] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)