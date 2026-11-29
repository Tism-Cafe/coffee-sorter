// Coffee Sorter — Serial Control Firmware (PlatformIO / Arduino Nano)
//
// Hardware wiring:
//   - Pin D2 -> resistor -> LED (e.g., Thumbs Up / Good)
//   - Pin D3 -> resistor -> LED (e.g., Middle Finger / Defect)
//   - LED_BUILTIN (D13) -> onboard status LED
//
// USB Serial protocol (115200 baud, newline-terminated ASCII):
//   PING            -> responds "PONG"
//   D2:1 / D2:0     -> turns D2 LED on / off
//   D3:1 / D3:0     -> turns D3 LED on / off
//   LEDS:<d2>,<d3>  -> sets both LEDs at once (e.g. LEDS:1,0 or LEDS:0,1 or LEDS:0,0)
//   LED:1 / LED:0   -> turns onboard LED_BUILTIN on / off
//   PULSE:<ms>      -> pulses LED_BUILTIN on for <ms> milliseconds (10..2000)
//   SORT:GOOD       -> turns D2 on, D3 off
//   SORT:DEFECT     -> turns D2 off, D3 on
//   OFF_ALL         -> turns D2, D3, and LED_BUILTIN off

#include <Arduino.h>

namespace {

constexpr unsigned long kBaudRate = 115200;
constexpr uint8_t kLedD2Pin = 2;
constexpr uint8_t kLedD3Pin = 3;
constexpr uint8_t kBuiltinLedPin = LED_BUILTIN;

String inputBuffer;
bool pulseActive = false;
unsigned long pulseEndMs = 0;

void startPulse(unsigned long durationMs) {
  if (durationMs < 10) {
    durationMs = 10;
  }
  if (durationMs > 2000) {
    durationMs = 2000;
  }
  digitalWrite(kBuiltinLedPin, HIGH);
  pulseActive = true;
  pulseEndMs = millis() + durationMs;
}

void setBuiltinLed(bool on) {
  pulseActive = false;
  digitalWrite(kBuiltinLedPin, on ? HIGH : LOW);
}

void setDualLeds(bool d2On, bool d3On) {
  digitalWrite(kLedD2Pin, d2On ? HIGH : LOW);
  digitalWrite(kLedD3Pin, d3On ? HIGH : LOW);
}

void handleCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) {
    return;
  }

  cmd.toUpperCase();

  if (cmd == "PING") {
    Serial.println("PONG");
  } else if (cmd == "D2:1") {
    digitalWrite(kLedD2Pin, HIGH);
    Serial.println("OK:D2:1");
  } else if (cmd == "D2:0") {
    digitalWrite(kLedD2Pin, LOW);
    Serial.println("OK:D2:0");
  } else if (cmd == "D3:1") {
    digitalWrite(kLedD3Pin, HIGH);
    Serial.println("OK:D3:1");
  } else if (cmd == "D3:0") {
    digitalWrite(kLedD3Pin, LOW);
    Serial.println("OK:D3:0");
  } else if (cmd.startsWith("LEDS:") && cmd.length() == 8 && cmd.charAt(6) == ',') {
    char d2Char = cmd.charAt(5);
    char d3Char = cmd.charAt(7);
    if ((d2Char == '0' || d2Char == '1') && (d3Char == '0' || d3Char == '1')) {
      setDualLeds(d2Char == '1', d3Char == '1');
      Serial.print("OK:LEDS:");
      Serial.print(d2Char);
      Serial.print(',');
      Serial.println(d3Char);
    } else {
      Serial.println("ERR:INVALID_LEDS");
    }
  } else if (cmd == "LED:1" || cmd == "ON") {
    setBuiltinLed(true);
    Serial.println("OK:LED:1");
  } else if (cmd == "LED:0" || cmd == "OFF") {
    setBuiltinLed(false);
    Serial.println("OK:LED:0");
  } else if (cmd == "OFF_ALL") {
    setDualLeds(false, false);
    setBuiltinLed(false);
    Serial.println("OK:OFF_ALL");
  } else if (cmd.startsWith("PULSE:")) {
    long duration = cmd.substring(6).toInt();
    if (duration <= 0) {
      Serial.println("ERR:INVALID_PULSE");
      return;
    }
    startPulse(static_cast<unsigned long>(duration));
    Serial.print("OK:PULSE:");
    Serial.println(duration);
  } else if (cmd == "SORT:GOOD") {
    setDualLeds(true, false);
    Serial.println("OK:SORT:GOOD");
  } else if (cmd == "SORT:DEFECT") {
    setDualLeds(false, true);
    Serial.println("OK:SORT:DEFECT");
  } else {
    Serial.print("ERR:UNKNOWN:");
    Serial.println(cmd);
  }
}

}  // namespace

void setup() {
  pinMode(kLedD2Pin, OUTPUT);
  pinMode(kLedD3Pin, OUTPUT);
  pinMode(kBuiltinLedPin, OUTPUT);

  setDualLeds(false, false);
  setBuiltinLed(false);

  inputBuffer.reserve(64);
  Serial.begin(kBaudRate);
  Serial.println("READY");
}

void loop() {
  // End non-blocking pulse when timer expires
  if (pulseActive && static_cast<long>(millis() - pulseEndMs) >= 0) {
    pulseActive = false;
    digitalWrite(kBuiltinLedPin, LOW);
  }

  // Read incoming serial commands line by line
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\n') {
      handleCommand(inputBuffer);
      inputBuffer = "";
    } else if (c != '\r') {
      if (inputBuffer.length() < 64) {
        inputBuffer += c;
      }
    }
  }
}
