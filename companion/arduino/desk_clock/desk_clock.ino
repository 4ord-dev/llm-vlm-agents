/*
  desk_clock.ino: настільний годинник на Arduino Uno, яким керує Agentic
  через companion (USB-серіал, 115200 бод, текстовий протокол по рядках).

  Залізо (піни НЕ змінено відносно попереднього скетча):
    - 4-розрядний 7-сегментний індикатор з мультиплексуванням.
      Сегменти A..G + DP на D2..D9 (біт 0..7 шрифту), HIGH = сегмент світиться.
      Розряди на D10..D13, активний рівень LOW (LOW = розряд увімкнено).
      D13 це розряд, тому вбудований світлодіод не використовуємо.
    - DS1302 RTC: ThreeWire wire(A1, A0, A2) = (DAT, CLK, RST), бібліотека
      "Rtc by Makuna" (дає ThreeWire.h і RtcDS1302.h).
    - D0/D1 зайняті USB-серіалом, A3..A5 вільні.

  Протокол: один рядок = одна команда, закінчується \n. Аргументи через пробіл.
    ?                          опис пристрою одним JSON-рядком
    get_time                   {"ok":true,"time":"2026-12-12T18:30:05","valid":true}
    set_time YYYY-MM-DDTHH:MM:SS
    show <текст до 4 символів> [секунди]   цифри, '-', '_' = порожнє місце
    countdown <хвилини 1..99>
    brightness <1..8>
    mode clock
  Відповіді: {"ok":true,...} або {"ok":false,"error":"..."}.

  Головне правило: loop() ніколи не блокується (без delay, readString, довгих
  print), тому індикатор не мерехтить. Довгу відповідь на "?" віддаємо по
  шматочках, скільки влізе у буфер передачі.

  DP (крапка/двокрапка) на 2-му розряді мигає щоразу на секунду в режимі годинника.
  Це необов'язково: якщо на модулі нема крапок, вимкніть USE_DP.
*/

#include <ThreeWire.h>
#include <RtcDS1302.h>

#define USE_DP 1  // 1 = миготіти крапкою (біт 7) на 2-му розряді, 0 = ні

ThreeWire wire(A1, A0, A2);  // DAT, CLK, RST
RtcDS1302<ThreeWire> rtc(wire);

const byte segPins[8] = {2, 3, 4, 5, 6, 7, 8, 9};
const byte digPins[4] = {10, 11, 12, 13};
const byte font[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};
const byte SEG_DASH = 0x40;   // тільки сегмент G
const byte SEG_BLANK = 0x00;  // порожньо
const byte SEG_DP = 0x80;     // біт 7

const unsigned long SCAN_US = 2000UL;  // 2 мс на розряд
const unsigned long ON_STEP_US = 250UL;  // яскравість 1..8 = 250..2000 мкс світіння

// ---------- стан індикатора ----------
byte pattern[4] = {SEG_BLANK, SEG_BLANK, SEG_BLANK, SEG_BLANK};
bool dpOn = false;
byte brightness = 8;
byte scanIdx = 0;
bool slotLit = false;
unsigned long slotStart = 0;

// ---------- режими ----------
enum Mode : byte { MODE_CLOCK, MODE_SHOW, MODE_COUNT, MODE_DONE };
Mode mode = MODE_CLOCK;
unsigned long modeStart = 0;   // millis початку режиму
unsigned long modeLength = 0;  // тривалість show / done у мс
unsigned long countEnd = 0;    // millis кінця зворотного відліку
unsigned long lastUpdate = 0;
unsigned long lastRtc = 0;
bool clockDirty = true;        // треба одразу перечитати RTC

// ---------- серіал ----------
const byte LINE_MAX = 40;
char lineBuf[LINE_MAX];
byte lineLen = 0;
bool lineOverflow = false;
const char* outPtr = nullptr;  // PROGMEM-відповідь, яку віддаємо частинами

// Опис пристрою (англійською: це читає модель). Рядок закінчується \n.
const char DESCRIBE[] PROGMEM =
  "{\"name\":\"desk-clock\",\"protocol\":2,\"baud\":115200,\"commands\":["
  "{\"name\":\"get_time\",\"doc\":\"read the clock chip, ISO local time\",\"args\":[],\"description\":\"Read the clock chip. Returns ISO local date-time.\"},"
  "{\"name\":\"set_time\",\"doc\":\"set the clock chip\",\"args\":[{\"name\":\"datetime\",\"type\":\"string\",\"pattern\":\"^20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$\",\"required\":true,\"doc\":\"local time YYYY-MM-DDTHH:MM:SS, e.g. 2026-12-12T18:30:05\"}],"
  "\"description\":\"Set the clock chip. Format YYYY-MM-DDTHH:MM:SS, years 2000-2099.\"},"
  "{\"name\":\"show\",\"doc\":\"show up to 4 characters\",\"args\":[{\"name\":\"text\",\"type\":\"string\",\"pattern\":\"^[0-9_-]{1,4}$\",\"required\":true,\"doc\":\"up to 4 chars 0-9 - _, _ = blank, e.g. 12_5\"},"
  "{\"name\":\"seconds\",\"type\":\"int\",\"min\":1,\"max\":3600,\"default\":5,\"doc\":\"how long to hold the text, seconds, e.g. 5\"}],"
  "\"description\":\"Show up to 4 characters (digits, '-', '_' for a blank) for some seconds, then return to the clock. Shorter text is right-aligned.\"},"
  "{\"name\":\"countdown\",\"doc\":\"count down, then blink 0000\",\"args\":[{\"name\":\"minutes\",\"type\":\"int\",\"min\":1,\"max\":99,\"required\":true,\"doc\":\"timer length in minutes, 1-99, e.g. 25\"}],"
  "\"description\":\"Count down from MM00 as MMSS, then blink 0000 for 5 seconds and return to the clock.\"},"
  "{\"name\":\"brightness\",\"doc\":\"set display brightness\",\"args\":[{\"name\":\"level\",\"type\":\"int\",\"min\":1,\"max\":8,\"required\":true,\"doc\":\"brightness 1 dim to 8 full, e.g. 4\"}],"
  "\"description\":\"Display brightness, 1 dim to 8 full.\"},"
  "{\"name\":\"mode\",\"doc\":\"return to the clock\",\"args\":[{\"name\":\"mode\",\"type\":\"enum\",\"values\":[\"clock\"],\"required\":true,\"doc\":\"clock returns to the time display\"}],"
  "\"description\":\"Return to the normal clock and cancel show or countdown.\"}"
  "]}\n";

const char MAN_GET_TIME[] PROGMEM =
  "{\"name\":\"get_time\",\"man\":\"Reads the RTC. No arguments. Returns ISO local date-time and valid. Does not change the display.\"}\n";
const char MAN_SET_TIME[] PROGMEM =
  "{\"name\":\"set_time\",\"man\":\"Sets the RTC. datetime: local time YYYY-MM-DDTHH:MM:SS, years 2000-2099, e.g. 2026-12-12T18:30:05. Error if the format is wrong.\"}\n";
const char MAN_SHOW[] PROGMEM =
  "{\"name\":\"show\",\"man\":\"Shows up to 4 characters, then returns to the clock. text: up to 4 chars 0-9 - _, _ = blank, e.g. 12_5. seconds: how long to hold the text, 1-3600, default 5.\"}\n";
const char MAN_COUNTDOWN[] PROGMEM =
  "{\"name\":\"countdown\",\"man\":\"Counts down MMSS, then blinks 0000 for 5 seconds. minutes: timer length in minutes, 1-99, e.g. 25. Error minutes 1-99.\"}\n";
const char MAN_BRIGHTNESS[] PROGMEM =
  "{\"name\":\"brightness\",\"man\":\"Sets how long each digit stays lit. level: brightness 1 dim to 8 full, e.g. 4. Error level 1-8.\"}\n";
const char MAN_MODE[] PROGMEM =
  "{\"name\":\"mode\",\"man\":\"Returns to the clock and cancels show or countdown. mode: clock. Error mode clock.\"}\n";

// ====================== індикатор ======================

void allDigitsOff() {
  for (byte i = 0; i < 4; i++) digitalWrite(digPins[i], HIGH);
}

void writeSegments(byte bits) {
  for (byte s = 0; s < 8; s++) digitalWrite(segPins[s], (bits >> s) & 1 ? HIGH : LOW);
}

// Один крок мультиплексу. Викликається з loop() якомога частіше.
void scanStep() {
  unsigned long now = micros();
  unsigned long elapsed = now - slotStart;
  if (elapsed >= SCAN_US) {
    slotStart = now;
    allDigitsOff();  // спершу гасимо, потім міняємо сегменти (без "привидів")
    scanIdx = (scanIdx + 1) & 3;
    byte bits = pattern[scanIdx];
#if USE_DP
    if (scanIdx == 1 && dpOn) bits |= SEG_DP;
#endif
    writeSegments(bits);
    digitalWrite(digPins[scanIdx], LOW);
    slotLit = true;
  } else if (slotLit && brightness < 8 && elapsed >= (unsigned long)brightness * ON_STEP_US) {
    allDigitsOff();  // яскравість: гасимо раніше в межах тих самих 2 мс
    slotLit = false;
  }
}

void setPatternBlank() {
  for (byte i = 0; i < 4; i++) pattern[i] = SEG_BLANK;
}

void setDigits(byte a, byte b, byte c, byte d) {
  pattern[0] = font[a % 10];
  pattern[1] = font[b % 10];
  pattern[2] = font[c % 10];
  pattern[3] = font[d % 10];
}

void setTwoPairs(byte left, byte right) {
  setDigits(left / 10, left % 10, right / 10, right % 10);
}

// Текст до 4 символів вирівнюється вправо. false, якщо є недозволений символ.
bool setText(const char* text) {
  byte n = strlen(text);
  if (n == 0 || n > 4) return false;
  byte tmp[4] = {SEG_BLANK, SEG_BLANK, SEG_BLANK, SEG_BLANK};
  for (byte i = 0; i < n; i++) {
    char c = text[i];
    byte seg;
    if (c >= '0' && c <= '9') seg = font[c - '0'];
    else if (c == '-') seg = SEG_DASH;
    else if (c == '_' || c == ' ') seg = SEG_BLANK;
    else return false;
    tmp[4 - n + i] = seg;
  }
  for (byte i = 0; i < 4; i++) pattern[i] = tmp[i];
  return true;
}

// ====================== режими ======================

void enterClock() {
  mode = MODE_CLOCK;
  clockDirty = true;
}

void updateClock(unsigned long now) {
  if (clockDirty || now - lastRtc >= 1000UL) {
    lastRtc = now;
    clockDirty = false;
    RtcDateTime t = rtc.GetDateTime();  // читаємо RTC раз на секунду
    setTwoPairs(t.Hour(), t.Minute());
  }
  dpOn = (now % 1000UL) < 500UL;
}

void updateCountdown(unsigned long now) {
  long left = (long)(countEnd - now);
  if (left <= 0) {
    mode = MODE_DONE;
    modeStart = now;
    modeLength = 5000UL;
    return;
  }
  unsigned long secs = ((unsigned long)left + 999UL) / 1000UL;
  setTwoPairs(secs / 60, secs % 60);
  dpOn = true;  // двокрапка світиться постійно
}

void updateDone(unsigned long now) {
  if (now - modeStart >= modeLength) {
    enterClock();
    return;
  }
  bool on = ((now - modeStart) / 500UL) % 2 == 0;
  if (on) setDigits(0, 0, 0, 0);
  else setPatternBlank();
  dpOn = on;
}

void updateMode() {
  unsigned long now = millis();
  if (mode == MODE_CLOCK) {
    updateClock(now);
  } else if (mode == MODE_SHOW) {
    dpOn = false;
    if (now - modeStart >= modeLength) enterClock();
  } else if (mode == MODE_COUNT) {
    updateCountdown(now);
  } else {
    updateDone(now);
  }
}

// ====================== відповіді ======================

void replyOk() {
  Serial.println(F("{\"ok\":true}"));
}

void replyError(const __FlashStringHelper* message) {
  Serial.print(F("{\"ok\":false,\"error\":\""));
  Serial.print(message);
  Serial.println(F("\"}"));
}

// Віддає опис порціями, скільки влізає у буфер передачі (без блокування).
void pumpOutput() {
  while (outPtr != nullptr && Serial.availableForWrite() > 0) {
    char c = (char)pgm_read_byte(outPtr++);
    if (c == '\0') {
      outPtr = nullptr;
      break;
    }
    Serial.write(c);
  }
}

// ====================== команди ======================

bool parseUInt(const char* s, long maxValue, long& out) {
  if (s == nullptr || *s == '\0') return false;
  long v = 0;
  byte digits = 0;
  while (*s) {
    if (*s < '0' || *s > '9' || ++digits > 6) return false;
    v = v * 10 + (*s - '0');
    s++;
  }
  if (v > maxValue) return false;
  out = v;
  return true;
}

bool twoDigits(const char* s, byte& out) {
  if (s[0] < '0' || s[0] > '9' || s[1] < '0' || s[1] > '9') return false;
  out = (s[0] - '0') * 10 + (s[1] - '0');
  return true;
}

void cmdGetTime() {
  RtcDateTime t = rtc.GetDateTime();
  char buf[24];
  snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u", t.Year(), t.Month(), t.Day(),
           t.Hour(), t.Minute(), t.Second());
  Serial.print(F("{\"ok\":true,\"time\":\""));
  Serial.print(buf);
  Serial.print(F("\",\"valid\":"));
  Serial.print(rtc.IsDateTimeValid() ? F("true") : F("false"));
  Serial.println(F("}"));
}

void cmdSetTime(const char* arg) {
  // YYYY-MM-DDTHH:MM:SS
  if (arg == nullptr || strlen(arg) != 19 || arg[4] != '-' || arg[7] != '-' ||
      arg[10] != 'T' || arg[13] != ':' || arg[16] != ':') {
    replyError(F("format YYYY-MM-DDTHH:MM:SS"));
    return;
  }
  byte y1, y2, mo, d, h, mi, s;
  if (!twoDigits(arg, y1) || !twoDigits(arg + 2, y2) || !twoDigits(arg + 5, mo) ||
      !twoDigits(arg + 8, d) || !twoDigits(arg + 11, h) || !twoDigits(arg + 14, mi) ||
      !twoDigits(arg + 17, s)) {
    replyError(F("digits expected"));
    return;
  }
  unsigned int year = y1 * 100u + y2;
  if (year < 2000 || year > 2099 || mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 ||
      mi > 59 || s > 59) {
    replyError(F("out of range"));
    return;
  }
  rtc.SetIsWriteProtected(false);
  rtc.SetDateTime(RtcDateTime(year, mo, d, h, mi, s));
  clockDirty = true;
  replyOk();
}

void cmdShow(const char* text, const char* seconds) {
  long secs = 5;
  if (text == nullptr) {
    replyError(F("text expected"));
    return;
  }
  if (seconds != nullptr && !parseUInt(seconds, 3600, secs)) {
    replyError(F("seconds 1-3600"));
    return;
  }
  if (secs < 1) {
    replyError(F("seconds 1-3600"));
    return;
  }
  if (!setText(text)) {
    replyError(F("text: up to 4 of 0-9 - _"));
    return;
  }
  mode = MODE_SHOW;
  modeStart = millis();
  modeLength = (unsigned long)secs * 1000UL;
  dpOn = false;
  replyOk();
}

void cmdCountdown(const char* arg) {
  long minutes;
  if (!parseUInt(arg, 99, minutes) || minutes < 1) {
    replyError(F("minutes 1-99"));
    return;
  }
  mode = MODE_COUNT;
  countEnd = millis() + (unsigned long)minutes * 60000UL;
  updateCountdown(millis());
  replyOk();
}

void cmdBrightness(const char* arg) {
  long level;
  if (!parseUInt(arg, 8, level) || level < 1) {
    replyError(F("level 1-8"));
    return;
  }
  brightness = (byte)level;
  replyOk();
}

void handleLine(char* line) {
  while (*line == ' ') line++;
  if (line[0] == '?') {
    if (line[1] == '\0') {
      outPtr = DESCRIBE;
      return;
    }
    if (line[1] == ' ') {
      const char* name = line + 2;
      if (!strcmp(name, "get_time")) outPtr = MAN_GET_TIME;
      else if (!strcmp(name, "set_time")) outPtr = MAN_SET_TIME;
      else if (!strcmp(name, "show")) outPtr = MAN_SHOW;
      else if (!strcmp(name, "countdown")) outPtr = MAN_COUNTDOWN;
      else if (!strcmp(name, "brightness")) outPtr = MAN_BRIGHTNESS;
      else if (!strcmp(name, "mode")) outPtr = MAN_MODE;
      else replyError(F("no manual"));
      return;
    }
  }
  char* cmd = strtok(line, " ");
  char* a1 = strtok(nullptr, " ");
  char* a2 = strtok(nullptr, " ");
  if (cmd == nullptr) return;  // порожній рядок мовчки ігноруємо
  if (!strcmp(cmd, "get_time")) cmdGetTime();
  else if (!strcmp(cmd, "set_time")) cmdSetTime(a1);
  else if (!strcmp(cmd, "show")) cmdShow(a1, a2);
  else if (!strcmp(cmd, "countdown")) cmdCountdown(a1);
  else if (!strcmp(cmd, "brightness")) cmdBrightness(a1);
  else if (!strcmp(cmd, "mode")) {
    if (a1 != nullptr && !strcmp(a1, "clock")) {
      enterClock();
      replyOk();
    } else {
      replyError(F("mode clock"));
    }
  } else replyError(F("unknown command"));
}

// Читає серіал без блокування: складає рядок по байтах, обробляє на \n.
void readSerial() {
  byte budget = 16;  // не більше 16 байтів за прохід, щоб не затримувати скан
  while (budget-- && outPtr == nullptr && Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (lineOverflow) {
        replyError(F("line too long"));
      } else if (lineLen > 0) {
        lineBuf[lineLen] = '\0';
        handleLine(lineBuf);
      }
      lineLen = 0;
      lineOverflow = false;
      return;  // один рядок за прохід
    }
    if (lineLen < LINE_MAX - 1) lineBuf[lineLen++] = c;
    else lineOverflow = true;
  }
}

// ====================== setup / loop ======================

void setup() {
  for (byte i = 0; i < 8; i++) pinMode(segPins[i], OUTPUT);
  for (byte i = 0; i < 4; i++) {
    pinMode(digPins[i], OUTPUT);
    digitalWrite(digPins[i], HIGH);  // HIGH = вимкнено
  }
  Serial.begin(115200);

  rtc.Begin();
  if (rtc.GetIsWriteProtected()) rtc.SetIsWriteProtected(false);
  if (!rtc.GetIsRunning()) rtc.SetIsRunning(true);
  // Один раз можна задати час із компіляції; потім знову закоментуйте:
  // rtc.SetDateTime(RtcDateTime(__DATE__, __TIME__));
  slotStart = micros();
}

void loop() {
  scanStep();  // найпріоритетніше: мультиплекс кожні 2 мс
  unsigned long now = millis();
  if (now - lastUpdate >= 50UL) {
    lastUpdate = now;
    updateMode();
  }
  pumpOutput();
  readSerial();
}
