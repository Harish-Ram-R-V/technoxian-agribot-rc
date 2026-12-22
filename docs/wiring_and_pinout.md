# Wiring & Pinout Reference (`v1.0-nationals`)

## 1. High-Current 12 V Power Bus
| From | To | Notes |
| :--- | :--- | :--- |
| 3S LiPo `+` (11.1–12.6 V) | Red E-Stop → 6 A Blade Fuse → `PDB-XT60` `+` | Keep E-Stop pressed IN during wiring |
| 3S LiPo `-` | `PDB-XT60` `-` (GND) | Main battery ground |
| `PDB-XT60` `+` / `-` | ElectroCraze 20D center power terminals (`+` / `-`) | 16–18 AWG wire |
| `PDB-XT60` `+` / `-` | U2D2 Power Hub `12V` input (`+` / `-`) | Slide switch OFF until arm test |
| `PDB-XT60` `5V` BEC | **Disconnected & taped** | Never tie into Pi 5 or Mega `5V` |

## 2. Mobile Base Drive (`ElectroCraze 20D-BD v2`)
- **3-Way Hardware Slide Switch:** Center position (**Normal Mode**); power-cycle 12 V after changing.
- **Outer Screw Terminals:** Left & Right 12 V OG555 50 RPM motors.

| 20D Bottom Wire | Connect To | Notes |
| :--- | :--- | :--- |
| Left 3-pin — `White` (Signal 1) | Arduino Mega `Pin 2` | Left wheel RC PWM |
| Left 3-pin — `Black` (GND) | Arduino Mega `GND` | Signal ground |
| Left 3-pin — `Red` (+6 V BEC) | **Disconnected & taped** | Prevents 6 V back-feed into 5 V rail |
| Right 3-pin — Middle `White` (`SIG`) | Arduino Mega `Pin 3` | Right wheel RC PWM |
| Right 3-pin — `Black` (GND) | Arduino Mega `GND` | Signal ground |
| Right 3-pin — Outer `White` (`REV IN`) | **Disconnected & taped** | Auxiliary input, unused |

## 3. Manipulator Arm (`Dynamixel`)
- **Pi 5 USB-A** → **U2D2** → 3-pin TTL port on **U2D2 Power Hub**.
- **Daisy chain:** Power Hub → `ID 3` (Shoulder) → `ID 2` (Elbow) → `ID 1` (Gripper).

## 4. Isolated 5 V Logic & FlySky `iBUS` Y-Split
| From | To | Notes |
| :--- | :--- | :--- |
| USB-C Powerbank | Raspberry Pi 5 `USB-C` | Dedicated 5 V supply |
| Pi 5 `USB-A` | Arduino Mega `USB-B` | Leave Mega `VIN` & DC barrel jack empty |
| FS-iA10B `SERVO` port `+` | Pi 5 `Pin 2` (`5V`) | Receiver power |
| FS-iA10B `SERVO` port `-` | Pi 5 `Pin 6` (`GND`) | Receiver ground |
| FS-iA10B `SERVO` port `S` (`iBUS`) | **Y-Split → Pi 5 `Pin 10` (`GPIO 15` / `RX`) AND Mega `Pin 19` (`RX1`)** | Enable `UART0` (`/dev/ttyAMA0`) on Pi 5; leave `Pin 8` empty |
| Pi 5 `Pin 14` (`GND`) | Arduino Mega `GND` | Mandatory shared ground reference |