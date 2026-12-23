# Clock • Timer • Stopwatch

A small Windows desktop app in a single Python file: an analog clock,
multiple independent timers, and a stopwatch — all in one dark,
Telegram-style window. Standard library only (`tkinter` + `winsound`),
no dependencies to install.

## Features

- **Analog clock** with smooth-moving hour, minute and second hands.
- **Multiple timers** in the same window — each timer card has its own:
  - temporary **name** (kept in memory only, never written to disk),
  - H/M/S time entry and a live countdown display,
  - its own **alarm sound** (4 built-in melodies: Alarm, Melody, Chimes, Calm),
  - its own **volume** (0–100%, applied live),
  - Start / Pause / Reset / Stop sound buttons and an ✕ delete button.
- **Layered alarm mix** — when several timers ring at once, their melodies
  are mixed into a single looping WAV, so all ring simultaneously; stopping
  one timer only silences its own part.
- **Alarm auto-stop** — a ringing timer stops its sound automatically
  after 30 seconds (the display keeps flashing so you can see it expired).
- **Pause also stops the sound** — pausing a ringing timer silences it;
  resuming makes it ring again.
- **Stopwatch** with Start / Pause / Lap / Reset and a lap list.
- **Settings persistence** — each timer's sound, volume and time are saved
  to `timer_settings.json` next to the script (first save happens on the
  first settings change). The old single-timer settings format is migrated
  automatically.

## Screenshots

| Clock | Timers | Stopwatch |
|:---:|:---:|:---:|
| ![Clock tab](docs/clock.png) | ![Timer tab](docs/timers.png) | ![Stopwatch tab](docs/stopwatch.png) |

## Requirements

- Windows (the alarm sound uses `winsound`; the app itself runs anywhere
  Python + Tk run, but on other platforms the alarm will be silent).
- Python 3.8+ with tkinter (bundled with the standard Windows installer).

## Run

```bat
pythonw clock_timer_stopwatch.py
```

or double-click `TIMER.bat` (looks for `pythonw`, falls back to `python`).

## Notes

- The timer **name is only kept while the app runs** — it is not saved to
  the settings file, by design.
- Alarm sounds are generated procedurally (mono 16-bit WAV at 22050 Hz)
  with a soft fade-in/out to avoid clicks; volume scales the amplitude.

## License

MIT
