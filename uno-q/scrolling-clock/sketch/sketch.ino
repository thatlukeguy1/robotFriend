// Scrolling LED clock - the sketch (microcontroller) side.
// Its job: ask Python for the time, then scroll it across the 8x13 matrix.

#include <ArduinoGraphics.h>       // text and fonts. MUST come before the matrix library
#include <Arduino_LED_Matrix.h>    // the built-in 8x13 LED matrix
#include <Arduino_RouterBridge.h>  // the Bridge to the Python side

Arduino_LED_Matrix matrix;         // one object that stands for the matrix

void setup() {
  matrix.begin();                  // switch the matrix on
  matrix.clear();                  // start with every LED off
  matrix.textFont(Font_5x7);       // letters 5 pixels wide, 7 tall (the matrix is 8 tall)
  matrix.textScrollSpeed(80);      // wait 80 ms between each 1-pixel step

  Bridge.begin();                  // open the Bridge to Python
  Monitor.begin(115200);           // lets us print to the App Lab console
}

void loop() {
  String timeText;                 // an empty box to put the answer in

  // Call the Python function "get_time" and put its answer in timeText.
  // ok is true if it worked, false if something went wrong.
  bool ok = Bridge.call("get_time").result(timeText);

  if (!ok) {
    timeText = "??:??";            // show this if Python didn't answer
    Monitor.println("Could not get the time from Python");
  }

  // Draw the text, starting just off the right edge (x = 13) and 1 pixel down,
  // then slide it left until it has gone off the left edge.
  matrix.beginText(13, 1, 0xFFFFFF);  // any colour that isn't 0 means "LED on"
  matrix.print(timeText);
  matrix.endText(SCROLL_LEFT);     // this line waits until the scroll is finished

  delay(500);                      // short pause with the matrix blank, then repeat
}
