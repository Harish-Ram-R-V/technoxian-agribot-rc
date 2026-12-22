# Boot & Safety Checklist

## Power-Off Checks (Before Every Round)
1. Confirm **3S LiPo** and **USB-C powerbank** are disconnected.
2. Multimeter continuity check across `PDB-XT60` `+` and `-` — no continuous short beep.
3. Continuity check between motor leads and aluminum chassis — no ground fault.
4. Confirm ElectroCraze 20D **red 6 V BEC wire** and **outer `REV IN` white wire** are disconnected and taped.
5. Confirm ElectroCraze 20D 3-way slide switch is in the **center (`Normal Mode`)** position.
6. Verify arm folds cleanly inside `450 × 450 × 450 mm` with cable slack for full extension.

## Strict Power-On Sequence
1. **Lift wheels off ground** (for bench checks).
2. **Turn ON FlySky FS-i6 transmitter first** (all sticks centered).
3. **Plug in USB-C powerbank** to boot Raspberry Pi 5 and Arduino Mega (`5V` rail). Wait ~25 seconds for `agribot-arm.service` and confirm Mega holds neutral `1500 µs`.
4. **Release Red E-Stop** to energize `12 V` bus and flip U2D2 Power Hub switch ON.
5. Sweep `CH1`/`CH2` (wheels), `CH4` (gripper), `CH5` (shoulder), and `CH6` (elbow) gently before setting down on the arena floor.