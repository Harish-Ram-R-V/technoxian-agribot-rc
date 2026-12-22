#include <IBusBM.h>
#include <Servo.h>

// ---------- ELECTROCRAZE 20D-BD V2 SIGNAL PINS ----------
const byte LEFT_ESC_PIN  = 2;  // 20D Left White Signal Wire
const byte RIGHT_ESC_PIN = 3;  // 20D Right Middle White Signal Wire (SIG)

// FlySky iBUS on Arduino Mega Serial1 (Pin 19 = RX1)
IBusBM ibus;
Servo leftEsc;
Servo rightEsc;

// ---------- STRICT < 5A POWER-BUDGET LIMITS (FOR 2x 12V OG555 50RPM) ----------
// ElectroCraze 20D-BD v2 deadband is 40 us around 1460-1540 us
const int DRIVE_DEADZONE         = 40;
const int MAX_SINGLE_MOTOR_US    = 260;  // Caps any single wheel at 52% duty (~1.76A full-load bat draw)
const int MAX_COMBINED_MOTORS_US = 450;  // Caps Left + Right duty sum at 90% (~3.04A combined full-load)
const int US_ACCEL_PER_CYCLE     = 5;    // Smooth ~225 ms ramp-up eliminates inrush spikes (5 ms loop)
const int US_DECEL_PER_CYCLE     = 18;   // Crisp braking when stick returns to center

// Flip either to true if that wheel spins backward when pushing CH2 forward
const bool INVERT_LEFT_MOTOR  = false;
const bool INVERT_RIGHT_MOTOR = false;

const int CH_MIN    = 900;
const int CH_MAX    = 2100;
const int CH_CENTER = 1500;

const unsigned long CONTROL_PERIOD_US = 5000; // 5 ms loop

// ---------- RC & TELEMETRY STATE ----------
int ch1Value = CH_CENTER;
int ch2Value = CH_CENTER;
int leftOffsetUs  = 0;
int rightOffsetUs = 0;

unsigned long lastControlUs    = 0;
uint8_t lastIbusCount          = 0;
unsigned long lastIbusPacketMs = 0;
bool hasReceivedPacket         = false;
unsigned long lastPrintMs      = 0;

void updateUnder5ABase(int ch1, int ch2, bool rcConnected) {
  int targetLeftUs  = 0;
  int targetRightUs = 0;

  if (rcConnected && ch1 >= CH_MIN && ch1 <= CH_MAX && ch2 >= CH_MIN && ch2 <= CH_MAX) {
    int steer    = constrain(ch1, 1000, 2000) - CH_CENTER;
    int throttle = constrain(ch2, 1000, 2000) - CH_CENTER;

    if (abs(steer) <= DRIVE_DEADZONE)    steer = 0;
    if (abs(throttle) <= DRIVE_DEADZONE) throttle = 0;

    // Half of combined budget (225 us = 45% duty per wheel) when driving straight
    const int halfBudget = MAX_COMBINED_MOTORS_US / 2;

    int throttleUs = 0;
    if (throttle > 0) {
      throttleUs = map(throttle, DRIVE_DEADZONE, 500, 0, halfBudget);
    } else if (throttle < 0) {
      throttleUs = map(throttle, -500, -DRIVE_DEADZONE, -halfBudget, 0);
    }

    int steerUs = 0;
    if (steer > 0) {
      steerUs = map(steer, DRIVE_DEADZONE, 500, 0, halfBudget);
    } else if (steer < 0) {
      steerUs = map(steer, -500, -DRIVE_DEADZONE, -halfBudget, 0);
    }

    targetLeftUs  = constrain(throttleUs + steerUs, -MAX_SINGLE_MOTOR_US, MAX_SINGLE_MOTOR_US);
    targetRightUs = constrain(throttleUs - steerUs, -MAX_SINGLE_MOTOR_US, MAX_SINGLE_MOTOR_US);

    // Enforce strict total battery power budget across both wheels combined
    long totalRequested = (long)abs(targetLeftUs) + (long)abs(targetRightUs);
    if (totalRequested > MAX_COMBINED_MOTORS_US) {
      targetLeftUs  = (int)((long)targetLeftUs * MAX_COMBINED_MOTORS_US / totalRequested);
      targetRightUs = (int)((long)targetRightUs * MAX_COMBINED_MOTORS_US / totalRequested);
    }
  }

  // Smoothly ramp Left ESC pulse offset
  int stepL = (abs(targetLeftUs) > abs(leftOffsetUs)) ? US_ACCEL_PER_CYCLE : US_DECEL_PER_CYCLE;
  if (leftOffsetUs < targetLeftUs) {
    leftOffsetUs = min(leftOffsetUs + stepL, targetLeftUs);
  } else if (leftOffsetUs > targetLeftUs) {
    leftOffsetUs = max(leftOffsetUs - stepL, targetLeftUs);
  }

  // Smoothly ramp Right ESC pulse offset
  int stepR = (abs(targetRightUs) > abs(rightOffsetUs)) ? US_ACCEL_PER_CYCLE : US_DECEL_PER_CYCLE;
  if (rightOffsetUs < targetRightUs) {
    rightOffsetUs = min(rightOffsetUs + stepR, targetRightUs);
  } else if (rightOffsetUs > targetRightUs) {
    rightOffsetUs = max(rightOffsetUs - stepR, targetRightUs);
  }

  int outL = CH_CENTER + (INVERT_LEFT_MOTOR ? -leftOffsetUs : leftOffsetUs);
  int outR = CH_CENTER + (INVERT_RIGHT_MOTOR ? -rightOffsetUs : rightOffsetUs);

  leftEsc.writeMicroseconds(constrain(outL, 1000, 2000));
  rightEsc.writeMicroseconds(constrain(outR, 1000, 2000));
}

void setup() {
  leftEsc.attach(LEFT_ESC_PIN, 1000, 2000);
  rightEsc.attach(RIGHT_ESC_PIN, 1000, 2000);

  // Hold neutral 1500 us so ElectroCraze 20D arms cleanly on boot
  leftEsc.writeMicroseconds(CH_CENTER);
  rightEsc.writeMicroseconds(CH_CENTER);

  Serial.begin(115200);
  Serial1.begin(115200);
  ibus.begin(Serial1);

  delay(1500);
  lastControlUs = micros();
  Serial.println("AgriBot Mega Ready: <5A Dual-Motor Power Cap Active (Max Sum = 450 us).");
}

void loop() {
  ibus.loop();

  if (ibus.cnt_rec != lastIbusCount) {
    lastIbusCount = ibus.cnt_rec;
    lastIbusPacketMs = millis();
    hasReceivedPacket = true;
  }

  unsigned long nowUs = micros();
  if ((unsigned long)(nowUs - lastControlUs) >= CONTROL_PERIOD_US) {
    lastControlUs = nowUs;

    ch1Value = ibus.readChannel(0);
    ch2Value = ibus.readChannel(1);

    bool rcConnected = hasReceivedPacket && ((millis() - lastIbusPacketMs) <= 150);
    updateUnder5ABase(ch1Value, ch2Value, rcConnected);
  }

  if (millis() - lastPrintMs >= 300) {
    lastPrintMs = millis();
    int totalDutyPct = ((abs(leftOffsetUs) + abs(rightOffsetUs)) * 100) / 500;
    Serial.print("CH1/CH2: ");
    Serial.print(ch1Value);
    Serial.print("/");
    Serial.print(ch2Value);
    Serial.print(" | Pulse L/R: ");
    Serial.print(CH_CENTER + (INVERT_LEFT_MOTOR ? -leftOffsetUs : leftOffsetUs));
    Serial.print("/");
    Serial.print(CH_CENTER + (INVERT_RIGHT_MOTOR ? -rightOffsetUs : rightOffsetUs));
    Serial.print(" | Combined Duty: ");
    Serial.print(totalDutyPct);
    Serial.println("%");
  }
}