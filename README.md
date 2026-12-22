# AgriBot — TechnoXian 10.0 Themed Bot Challenge (National 2nd Prize)

Custom-built mobile manipulator developed by **Robotics Club, IIITDM Kancheepuram** for the **TechnoXian 10.0 Themed Bot Challenge (AgriBot)** organized by the World Robotics Sports Organization (WORSO).

> **Result:** 2nd Prize — Nationals (November 2026) | Qualified for Internationals (Malaysia)  
> **Release Tag:** `v1.0-nationals` (Proven manual competition baseline)

![AgriBot Extended](media/hero_extended.jpg)

## Competition Overview
The AgriBot challenge simulates smart orchard harvesting under strict hardware rules ([official rulebook page](https://www.technoxian.com/themed-bot-challenge)):
- **Starting Footprint:** ≤ 45 × 45 × 45 cm
- **Maximum Weight:** ≤ 20 kg
- **Power Limit:** Battery-powered only, ≤ 15 V and ≤ 5 A
- **Arena Task:** Cross uneven terrain, reach hanging artificial apples (trees up to ~140 cm tall), pluck red and green apples non-destructively, and sort them into color-matched containers within a 3-minute round.
- **Custom Design Rule:** Commercial robot kits are prohibited.

## System Architecture
The robot uses a **dual-controller architecture** with isolated `12 V` actuation power and `5 V` logic power:

```text
FlySky FS-i6 (TX) ──wireless──► FS-iA10B (RX) [SERVO port / iBUS]
                                       │
                        ┌──────────────┴──────────────┐
                        ▼                             ▼
             Arduino Mega 2560                 Raspberry Pi 5
         (Serial1 RX1 / Pin 19)         (UART0 RX / Pin 10, /dev/ttyAMA0)
                        │                             │
              Pins 2 & 3 (RC PWM)              USB → U2D2 + Power Hub
                        ▼                             ▼
            ElectroCraze 20D-BD v2      Dynamixel XM540-W270-R Daisy Chain
                        │               (ID 3 Shoulder → ID 2 Elbow → ID 1 Gripper)
             ┌──────────┴──────────┐
             ▼                     ▼
      Left OG555 Motor     Right OG555 Motor
```

| Subsystem | Hardware | Role |
| :--- | :--- | :--- |
| **Compute (Arm)** | Raspberry Pi 5 + `agribot-arm.service` | Reads iBUS `CH4–CH6` and drives manipulator joints |
| **Compute (Base)** | Arduino Mega 2560 | Reads iBUS `CH1–CH2`, enforces `< 5 A` power budget and soft ramping |
| **RC Link** | FlySky FS-i6 + FS-iA10B (`iBUS`) | Single-wire digital control Y-split to both controllers |
| **Manipulator** | 3× Dynamixel XM540-W270-R + U2D2 Power Hub | Aluminum extrusion foldable arm reaching ~120 cm |
| **Drivetrain** | 2× 12 V OG555 50 RPM geared DC + ElectroCraze 20D-BD v2 | Skid-steer mobile base |
| **Power Isolation** | 3S LiPo + E-Stop + 6 A blade fuse + PDB-XT60 / separate USB-C powerbank | Separates motor surges from Pi 5 & Mega logic |

## RC Channel Mapping (Mode 2)
- **CH1 (Right Stick L/R):** Base steering
- **CH2 (Right Stick U/D):** Base throttle (forward / reverse)
- **CH3 (Left Stick U/D):** Unused
- **CH4:** Manipulator gripper (`ID 1`)
- **CH5:** Manipulator shoulder (`ID 3`)
- **CH6:** Manipulator elbow (`ID 2`)

## Repository Structure
```text
technoxian-agribot/
├── firmware/mega_base_drive/     # Arduino Mega <5A ramped ElectroCraze 20D sketch
├── raspberry_pi/
│   ├── src/
│   │   ├── agribot_3dxl_rc.py    # Main Mode 4 controller (1 Mbps, iBUS UART thread)
│   │   ├── calibrate_arm.py      # Interactive one-time joint limit calibration
│   │   └── arm_limits.json       # Safe tick limits template (run calibrate_arm.py first)
│   ├── systemd/
│   │   └── agribot-arm.service   # Boot-time systemd unit
│   └── requirements.txt          # Python packages (dynamixel-sdk, pyserial)
├── docs/                         # Wiring table, BOM, safety checklist, Science Expo PDF
├── cad/renders/                  # Mechanical render images (source CAD kept private)
└── media/                        # Photos & compressed demo GIF
```

## Quick Setup

### 1. Arduino Mega 2560 (Base Drive)
1. Install the **`IBusBM`** library in the Arduino IDE Library Manager alongside the built-in **`Servo`** library.
2. Open `firmware/mega_base_drive/mega_base_drive.ino`, select **Arduino Mega or Mega 2560**, and upload.
3. Open **Serial Monitor at `115200` baud** to confirm `CH1/CH2` values update cleanly while `Pulse L/R` holds `1500/1500` at neutral.

### 2. Raspberry Pi 5 (Manipulator Arm)
1. Enable UART0 on GPIO 14/15 (`Pin 8`/`Pin 10`) using `sudo raspi-config` → **Interface Options** → **Serial Port** → Login shell: **No**, Hardware: **Yes**, then reboot (`/dev/ttyAMA0`).
2. Install Python dependencies:
   ```bash
   pip install -r raspberry_pi/requirements.txt
   ```
3. Run `python3 raspberry_pi/src/calibrate_arm.py` once to record safe tick ranges into `arm_limits.json` (`"calibrated": false` in the template prevents uncalibrated startup movement).
4. Verify your U2D2 `by-id` serial path, current limits, and profile values, then enable `raspberry_pi/systemd/agribot-arm.service` under `/etc/systemd/system/`.

### 3. Critical Wiring & Safety Notes
- See [`docs/wiring_and_pinout.md`](docs/wiring_and_pinout.md) and [`docs/boot_and_safety_checklist.md`](docs/boot_and_safety_checklist.md) before applying 12 V power.
- Always follow the arming order: **Transmitter ON → 5 V logic ON (wait 2 s at neutral `1500 µs`) → 12 V E-Stop release**.

## Media & Demo
- **Highlight Video:** `[Add YouTube or LinkedIn video link here]`
- **Science Expo Deck:** [`docs/agribot_science_expo.pdf`](docs/agribot_science_expo.pdf)

| Folded Inside 450 mm Cube | Electronics Layout |
| :---: | :---: |
| ![Folded Bot](media/folded_450mm.jpg) | ![Electronics](media/electronics_layout.jpg) |

## Next Milestone: Autonomous Upgrade (`autonomous-malaysia` branch)
Active development for the international round in Malaysia (autonomous vision/LiDAR perception, apple color classification, and path planning) lives on the `autonomous-malaysia` branch so `v1.0-nationals` remains untouched.

## Team & Mentorship
- **Faculty Mentor / PIC:** `[Mentor Name]`

Later, When You Have Your Pi 5 Back
Switch to main (git checkout main), overwrite raspberry_pi/src/arm_limits.json, verify current_limit / profile_vel / profile_acc in agribot_3dxl_rc.py, update raspberry_pi/requirements.txt with exact pip freeze versions, then run:

PowerShell
git add raspberry_pi/
git commit -m "Sync verified Pi 5 calibration limits and package versions"
git push origin main
- **Team Members:** `[Name 1 (@github)]`, `[Name 2 (@github)]`, `[Name 3 (@github)]`, `[Name 4 (@github)]`
- **Institution:** Robotics Club, IIITDM Kancheepuram

## License
Released under the [MIT License](LICENSE).
