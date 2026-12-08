# Scrolling LED clock on the Arduino UNO Q

The time scrolls across the built-in 8x13 LED matrix, right to left, over and over, in UK time (it handles GMT/BST by itself).

## The big idea: two brains, one Bridge

The UNO Q has **two computers on one board**:

| Part | Runs | Good at | In this app it... |
|---|---|---|---|
| Linux side (MPU) | `python/main.py` | Internet, clock, files, big programs | knows the real time |
| Microcontroller side (MCU) | `sketch/sketch.ino` | Driving pins and LEDs fast | drives the LED matrix |

The microcontroller has **no idea what time it is**. When it powers up, it only knows "milliseconds since I woke up". Linux, on the other hand, keeps proper time from the internet. So:

1. The sketch asks over the **Bridge**: "get_time, please".
2. Python answers with text like `"14:05"`.
3. The sketch scrolls that text across the matrix.
4. Repeat forever.

The Bridge is just a way for one side to **call a function that lives on the other side, by name**. Python puts `get_time` on the Bridge with `Bridge.provide(...)`; the sketch calls it with `Bridge.call("get_time")`.

## The files

```
Scrolling Clock/
├── app.yaml               name, icon and description of the app
├── python/
│   ├── main.py            the Python side
│   └── requirements.txt   extra Python package (tzdata: UK time-zone rules)
└── sketch/
    ├── sketch.ino         the microcontroller side
    └── sketch.yaml        which Arduino libraries the sketch uses
```

App Lab makes this folder for you. You only paste into `main.py` and `sketch.ino`, add one library, and add `requirements.txt`.

---

## Part 1: The Python side, line by line

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from arduino.app_utils import *
```
`import` means "borrow tools someone else wrote". `datetime` reads the clock. `ZoneInfo` knows time-zone rules, including when the UK clocks change. `arduino.app_utils` gives us `Bridge` and `App`.

```python
UK = ZoneInfo("Europe/London")
```
A **variable**: a name pointing at a value. Now `UK` means "the London time zone". Writing it in capitals is a Python habit for "this never changes".

```python
def get_time() -> str:
    now = datetime.now(UK)
    text = now.strftime("%H:%M")
    print(f"Sketch asked for the time, sent {text}")
    return text
```
`def` makes a **function**: a named recipe you can run later. `-> str` is a note saying "this gives back text".
- `datetime.now(UK)` gets the time right now, in UK time.
- `strftime("%H:%M")` turns it into text. `%H` is the 24-hour hour, `%M` the minutes. Want seconds? Use `"%H:%M:%S"`. Want 12-hour? Use `"%I:%M %p"`.
- `print(...)` writes a line in the App Lab console, so you can see it working.
- `return text` hands the answer back to whoever called the function (the sketch).

Indentation (the 4 spaces) is how Python knows which lines belong inside the function. Get it wrong and Python complains.

```python
Bridge.provide("get_time", get_time)
App.run()
```
The first line puts our function on the Bridge under the name `"get_time"`. The second starts the app and keeps it alive until you press Stop. Without `App.run()` the script would finish instantly and the sketch would have nobody to ask.

## Part 2: The sketch side, line by line

Arduino sketches are written in C++. Every sketch has two special functions: `setup()` runs **once** at the start, `loop()` runs **again and again forever**.

```cpp
#include <ArduinoGraphics.h>
#include <Arduino_LED_Matrix.h>
#include <Arduino_RouterBridge.h>
```
`#include` is C++'s version of `import`. **Order matters here**: ArduinoGraphics must come first, because the matrix library checks whether it's there and only then switches on its text powers.

```cpp
Arduino_LED_Matrix matrix;
```
Makes an **object** called `matrix` that stands for the physical LEDs. From now on you talk to the LEDs through `matrix.something()`.

```cpp
void setup() {
  matrix.begin();
  matrix.clear();
  matrix.textFont(Font_5x7);
  matrix.textScrollSpeed(80);
  Bridge.begin();
  Monitor.begin(115200);
}
```
- `begin()` switches the matrix on; `clear()` turns every LED off.
- `Font_5x7`: each letter is 5 pixels wide and 7 tall. The matrix is 8 tall, so it fits with a pixel to spare. (`Font_4x6` is the smaller option.)
- `textScrollSpeed(80)`: 80 milliseconds between each one-pixel step. Smaller number = faster scroll.
- `Bridge.begin()` opens the line to Python.
- `Monitor` is how the sketch prints to the App Lab console. (On the UNO Q, `Serial.print` does **not** show up there; use `Monitor.println`.)

Notice every line ends with `;` and blocks are wrapped in `{ }`. C++ cares about those where Python cares about indentation.

```cpp
void loop() {
  String timeText;
  bool ok = Bridge.call("get_time").result(timeText);
```
- `String timeText;` makes an empty text variable. C++ wants you to say the **type** (`String`, `bool`, `int`) when you make a variable; Python works it out for you.
- `Bridge.call("get_time")` runs the Python function. `.result(timeText)` waits for the answer and puts it into `timeText`.
- `ok` is a `bool` (true/false): true if the call worked.

```cpp
  if (!ok) {
    timeText = "??:??";
    Monitor.println("Could not get the time from Python");
  }
```
`!` means "not". So: if it did **not** work, show `??:??` instead of crashing, and log why. If you see `??:??` scrolling, the Python side isn't running.

```cpp
  matrix.beginText(13, 1, 0xFFFFFF);
  matrix.print(timeText);
  matrix.endText(SCROLL_LEFT);
  delay(500);
}
```
- `beginText(13, 1, ...)` starts the text at column 13 (just off the right edge, since columns go 0 to 12) and row 1 (one pixel down, to centre 7-tall letters in 8 rows). `0xFFFFFF` is "white"; this matrix only has on/off, so any non-zero colour means on.
- `print(...)` loads the text.
- `endText(SCROLL_LEFT)` does the animation: slide left one pixel, wait 80 ms, repeat, until the text has gone off the left side. The sketch **waits here** until the scroll is done (about 3 seconds for `14:05`).
- `delay(500)` pauses half a second with the matrix blank, then `loop()` starts again and asks for a fresh time.

---

## Part 3: Make it run in Arduino App Lab

**Before you start:** your UNO Q should already be set up in App Lab (connected to Wi-Fi, password set). If not, open App Lab, plug the board in with USB-C, and follow the first-time setup it shows you. Running the built-in **Blink** example once is a good check that everything works.

1. **Open App Lab** and select your UNO Q.
2. Click **My Apps**, then **Create new app** (top-right).
3. Name it `Scrolling Clock`, pick an icon if you like, and click **Create new**. App Lab makes the folder with `main.py`, `sketch.ino` and `app.yaml` for you.
4. **Python side:** open `python/main.py`, delete what's there, paste in the contents of [`python/main.py`](python/main.py).
5. **Sketch side:** open `sketch/sketch.ino`, delete what's there, paste in [`sketch/sketch.ino`](sketch/sketch.ino).
6. **Add the ArduinoGraphics library:** in the sketch editor, click the **book icon** on the right (the library manager), search `ArduinoGraphics`, click **Install**. This adds it to `sketch.yaml`. (You don't need to add `Arduino_LED_Matrix` or `Arduino_RouterBridge`; they come with the board.)
7. **Add the time-zone helper:** in the `python` folder, create a file called `requirements.txt` containing one word: `tzdata`. This is a safety net in case the app's Linux box is missing time-zone data. If App Lab won't let you make the file, skip this and only come back if you get a `ZoneInfoNotFoundError`.
8. Click **Run** (top-right). The first run is slow (a minute or two) because it compiles the sketch, uploads it, and builds the Python side.
9. Watch the matrix. Within a few seconds the time should start scrolling. Open the **console** at the bottom to see lines like `Sketch asked for the time, sent 14:05` every few seconds.
10. Click **Stop** when you're done. If you want it to start by itself when the board powers on, use the app's **Run at startup** option.

## If it doesn't work

| What you see | Likely cause | Fix |
|---|---|---|
| Compile error mentioning `beginText`, `textFont` or `Font_5x7` | ArduinoGraphics not added, or included after the matrix library | Step 6, and check the `#include` order |
| `??:??` scrolling | Python side crashed or isn't running | Read the console for a red Python error |
| `ZoneInfoNotFoundError` | No time-zone data in the app's Linux | Do step 7 |
| Wrong time by an hour | Your board's clock isn't synced yet, or zone typo | Check Wi-Fi; check `"Europe/London"` spelling |
| Nothing at all on the matrix | App still building | Wait for the console to say it's running |

## Things to try next (one at a time)

1. Make it faster or slower: change `80` in `textScrollSpeed`.
2. Show seconds: change `"%H:%M"` to `"%H:%M:%S"` in Python.
3. Add the date: `"%a %d %b %H:%M"` gives `Tue 08 Dec 14:05`.
4. Only Python changes for 2 and 3. Ask yourself why. (Answer: the sketch just scrolls whatever text it's given.)
5. Harder: make the sketch call a second Python function, `get_greeting`, that returns "Morning", "Afternoon" or "Evening", and scroll that before the time.
