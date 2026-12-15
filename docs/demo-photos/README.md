# Demo photos

Stand-in pictures for the live demo (PRD section 7). **These are drawings, not photographs.**
Real photos of the real objects are better; use these as a backup (they are also in the
emulator gallery under Pictures).

| File | Scenario | Expected result |
| :-- | :-- | :-- |
| `breaker-on.jpg` | Breaker, Alex, 150 pts | accepted |
| `cable-plugged.jpg` | Cable, Elena, 100 pts | accepted |
| `signature-signed.jpg` | Signature, Marcus, 75 pts | accepted |
| `blank-note-REJECTED.jpg` | Signature, Marcus | rejected (shows the retry flow) |

The check is done by a small local AI model and can be wrong. In a test run the four pictures
gave the expected result (the blank note was approved once in the first run and rejected in
all four later runs).

## Taking real photos

- **Breaker:** the panel with the switches in the ON position, label readable ("Panel C").
- **Cable:** the cable plugged into the switch port, port number and the lit LED visible.
- **Signature:** a document with a hand-written signature in ink and a date; fill the frame.
- **Rejected example:** a blank sticky note or a dark, blurry picture.

Keep the subject large and in focus, with enough light. The app shrinks photos to 1024 px.
On the emulator set the back camera to `VirtualScene` or `Webcam0` in the AVD settings.
