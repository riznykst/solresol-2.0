# Solresol 2.0 — Ship Interface + MIDI

[![tests](https://github.com/riznykst/solresol-2.0/actions/workflows/tests.yml/badge.svg)](https://github.com/riznykst/solresol-2.0/actions/workflows/tests.yml)

**▶ Live demo: https://solresol-2-0.onrender.com**

*Note: the free Render instance may take 30–60 seconds to wake up.*

> *What if a starship listened not to code, but to melody?*

**Solresol 2.0** is a zero-dependency prototype of a musical ship-command
interface, inspired by two very different sources: **[Solresol](https://en.wikipedia.org/wiki/Solresol)**,
the musical language created by Jean-François Sudre in the 19th century, and
the analog, ominous science-fiction atmosphere of Ridley Scott's
*[Alien](<https://en.wikipedia.org/wiki/Alien_(film)>)* (1979).

The film left the ship's interface half-imagined: glowing keys, cold machinery,
a low hum in the dark. This project is a small, playable guess — what if the
controls were a melody? A command is not typed here; it is played. Seven notes
and five durations give **35 symbols**, and symbols can be chained into
sequences of any length. The sequence becomes real MIDI, can be read back from
MIDI, printed as taps and ASCII notation, or performed in the browser through
Web Audio. The stack is deliberately small; the ritual is the point.

The 35-symbol lexicon in this repository is a purpose-built prototype
vocabulary inspired by Solresol, not a reconstruction of the historical
language. This is an unofficial, educational prototype — not a real spacecraft
control system, and not affiliated with the creators of *Alien*.

## Quick start

Python 3.8+ (tested on 3.10; CI also runs on 3.12). No third-party libraries.

```bash
git clone https://github.com/riznykst/solresol-2.0.git
cd solresol-2.0

# The complete launch demo as one MIDI file
python solresol2_ship.py demo-midi
# -> solresol_ship_demo.mid

# Any phrase from the command lexicon
python solresol2_ship.py midi "launch engines"
# -> launch_engines.mid

# Custom output path
python solresol2_ship.py midi "shields all full" shields.mid

# Reverse direction: .mid -> list of ship commands
python solresol2_ship.py decode-midi solresol_ship_demo.mid

# Browser player: then open http://127.0.0.1:8000/
python web_player.py
```

The original interface also supports taps, ASCII staves, and simulated ship
replies:

```bash
python solresol2_ship.py demo
python solresol2_ship.py encode "launch engines"
python solresol2_ship.py decode "do= re="
```

## Web player

![Solresol 2.0 web player](web-player-preview.png)

```bash
python web_player.py
# open http://127.0.0.1:8000/
```

The server is built on Python's standard library (`http.server`); static assets
live in `web/`. By default it listens only on `127.0.0.1`. Another port can be
selected with `python web_player.py --port 8001`.

What the browser player offers:

- **35 note buttons** (7 notes × 5 durations): a click appends a symbol to the
  sequence and previews it immediately;
- a **Web Audio synthesizer** with no external audio files: triangle wave,
  sine overtones, and a soft ADSR envelope;
- transport (**Start** / **Stop**), active-symbol highlighting, and progress;
- tempo 20–400 BPM and chord modes `none` / `fifth` / `octave` / `triad`;
- rests, used as command separators;
- **Demo** and **Clear** controls;
- exporting the current sequence to `.mid` using the same writer as the CLI;
- loading a `.mid` by drag-and-drop or file dialog: the server decodes it back
  into tokens, rests, chord mode, and a list of ship commands, and the page
  displays those commands in the "Commands from file" panel;
- a localized interface in **English (default), Russian, German, and Japanese**.
  The language picker is in the header; the choice is saved in the browser. The
  35 command words in the lexicon stay English because they are part of the
  language itself.

A demo sequence is already loaded when the page opens. Browsers require a user
gesture before Web Audio can start, so the first click also initializes sound.

Web player API:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | check that the server is alive |
| `GET` | `/api/metadata` | lexicon, durations, chords, and demo data |
| `POST` | `/api/decode-midi` | raw SMF bytes → tokens and commands |
| `POST` | `/api/export-midi` | JSON sequence → finished `.mid` |

## Deploy on Render (free plan)

The project is ready to deploy to [Render](https://render.com) as a regular
Python web service — no Docker, no secrets.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/riznykst/solresol-2.0)

1. Sign in to Render with GitHub.
2. Click the button above (or choose New → Blueprint) and select the
   `riznykst/solresol-2.0` repository.
3. Render reads `render.yaml` and proposes a service named
   `solresol-ship-console`. Click **Apply**.

`render.yaml` already configures:

- `runtime: python`, `plan: free`, region `frankfurt`;
- start command: `python web_player.py`;
- health check: `/api/health`;
- `autoDeployTrigger: commit` — every push to `main` redeploys the service
  automatically.

`web_player.py` reads the `PORT` environment variable (Render sets it
automatically) and listens on `0.0.0.0` when it is present. Locally, without
`PORT`, it stays on `127.0.0.1:8000`. The workflow in
`.github/workflows/tests.yml` runs 44 tests on Python 3.10 and 3.12 and checks
browser JavaScript syntax and translation-catalogue completeness with Node.js
on every push and pull request.

Free-tier caveat: Render free web services spin down after 15 minutes without
inbound traffic, so the first request after a pause can take 30–60 seconds. An
always-on service requires a paid instance. If free access is the priority,
Render remains the simplest fit for this project: native Python and automatic
deployment from GitHub. Hugging Face Spaces or Vercel Hobby would require a
separate Docker build or moving the API into serverless functions.

Render documentation: [Blueprint spec](https://render.com/docs/blueprint-spec),
[Deploy to Render button](https://render.com/docs/deploy-to-render),
[free instance spin-down](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts).

## What the prototype can do

| Command | Purpose |
|---|---|
| `encode "<phrase>"` | English command → notes + taps + ASCII staff + checksum |
| `decode "<notes>"` | `do= re=` → English meanings |
| `tap "<phrase>"` | taps only |
| `staff "<phrase>"` | ASCII musical notation |
| `demo` | full simulated ship run with replies |
| `midi "<phrase>" [out.mid]` | write a `.mid` file and print a summary |
| `demo-midi [out.mid]` | write the demo sequence as one `.mid` |
| `decode-midi "<file.mid>"` | read a `.mid` and print the ship commands |

## 35 symbols

### Durations

| Marker | Duration | Beats | MIDI ticks |
|---|---|---:|---:|
| `=` | whole | 4.0 | 1920 |
| `-` | half | 2.0 | 960 |
| `.` | quarter | 1.0 | 480 |
| `,` | eighth | 0.5 | 240 |
| `'` | sixteenth | 0.25 | 120 |

### Lexicon

| Note | `=` | `-` | `.` | `,` | `'` |
|---|---|---|---|---|---|
| **do** | LAUNCH | STOP | RUN | CHECK | PING |
| **re** | ENGINES | SHIELDS | NAVIGATION | COMMS | SENSORS |
| **mi** | ALL | FRONT | REAR | LEFT | RIGHT |
| **fa** | FULL | HALF | LOW | IDLE | EMERGENCY |
| **sol** | STATUS | REPORT | CONFIRM | DENY | ACK |
| **la** | WARP | ORBIT | DOCK | SCAN | ALERT |
| **si** | LOCKDOWN | UNLOCK | AUTH | KEY | PASSWORD |

Demo phrases:

| Phrase | Solresol 2.0 |
|---|---|
| launch engines | `do= re=` |
| engines full | `re= fa=` |
| shields all full | `re- mi= fa=` |
| navigation warp | `re. la=` |
| status report | `sol= sol-` |
| lockdown all | `si= mi=` |

The notes are mapped to C major, octave 4: `do=60, re=62, mi=64, fa=65,
sol=67, la=69, si=71` (MIDI note numbers).

## MIDI export

`solresol2_midi.py` writes a **Standard MIDI File v1.0**, format 0, one track,
480 ticks per quarter note. Each file contains:

- an `MThd` header (format=0, ntrks=1, division=480);
- a tempo meta-event `FF 51 03 tttttt` at tick 0;
- Note On / Note Off pairs for every symbol;
- `FF 2F 00` (End of Track);
- silences between demo phrases, with no fake notes;
- optional chords: `none`, `fifth`, `octave`, `triad`.

Public functions:

```python
from solresol2_midi import (
    parse_midi, read_midi,
    write_midi, write_midi_chorded, midi_summary,
)
from solresol2_ship import (
    encode, decode_midi_file, decode_midi_info,
)
```

### Chords

```python
from solresol2_midi import write_midi_chorded
from solresol2_ship import encode

tokens = encode("shields all full")
write_midi_chorded(tokens, "alien_organ.mid", chord_mode="triad")
```

Available modes:

| `chord_mode` | Added intervals |
|---|---|
| `"none"` | one note |
| `"fifth"` | perfect fifth, +7 semitones |
| `"octave"` | octave, +12 semitones |
| `"triad"` | major triad, +4 and +7 semitones |

### Inside `launch_engines.mid`

The phrase `launch engines` is `do= re=`: two whole notes. If you open the
file in a hex editor, the event stream looks like this:

| Bytes | Meaning |
|---|---|
| `00 FF 51 03 07 A1 20` | Tempo = 500,000 µs per quarter (120 BPM) |
| `00 90 3C 64` | Note On: C4 (`do`), velocity 100 |
| `8F 00 80 3C 00` | Note Off after 1920 ticks (whole note) |
| `00 90 3E 64` | Note On: D4 (`re`), velocity 100 |
| `8F 00 80 3E 00` | Note Off after 1920 ticks |
| `00 FF 2F 00` | End of Track |

Total: 3840 ticks, about 4.00 seconds at 120 BPM.

### Demo file

`solresol_ship_demo.mid` contains six phrases, in order:

1. launch engines (`do= re=`);
2. engines full (`re= fa=`);
3. shields all full (`re- mi= fa=`);
4. navigation warp (`re. la=`);
5. status report (`sol= sol-`);
6. lockdown all (`si= mi=`).

Between phrases there is a quarter-note rest (480 ticks). Total: **13 notes,
5 rests, 24,000 ticks, ≈ 25.00 seconds at 120 BPM**.

### How to play

| Tool | Action |
|---|---|
| VLC / Windows Media Player | open the `.mid` file |
| MuseScore | File → Open |
| timidity (Linux/macOS) | `timidity solresol_ship_demo.mid` |
| FluidSynth | `fluidsynth -a alsa soundfont.sf2 solresol_ship_demo.mid` |
| Browser | drag the file onto https://onlinesequencer.net/ |
| Any DAW | import the MIDI file |

## Reverse MIDI decoder

The prototype is bidirectional: `.mid` files can be written and parsed back
into commands.

```bash
python solresol2_ship.py decode-midi solresol_ship_demo.mid
```

```text
MIDI     : C:\...\Solresol-2.0\solresol_ship_demo.mid
FORMAT   : 0 | TRACKS: 1 | PPQN: 480
TEMPO    : 120 BPM
NOTES    : 13
RESTS    : 5
SOLRESOL : do= re= · re= fa= · re- mi= fa= · re. la= · sol= sol- · si= mi=

COMMANDS : 6
  1. do= re=      LAUNCH ENGINES
  2. re= fa=      ENGINES FULL
  3. re- mi= fa=  SHIELDS ALL FULL
  4. re. la=      NAVIGATION WARP
  5. sol= sol-    STATUS REPORT
  6. si= mi=      LOCKDOWN ALL
```

What the reader in `solresol2_midi.py` supports:

- SMF formats 0 and 1; tracks are merged onto a single timeline;
- running status; SysEx and meta-events are skipped as needed (tempo
  `FF 51` is read);
- Note On with velocity 0 is treated as Note Off;
- rests are reconstructed as `Rest` tokens from gaps between notes;
- chords are recognized by the same three shapes (`fifth`, `octave`, `triad`)
  and converted back into their base note;
- durations are quantized to the five Solresol 2.0 durations with a 0.02-beat
  tolerance (configurable via `decode_midi_file(...,
  duration_tolerance_beats=...)`).

The decoder treats rests as phrase separators, so `COMMANDS` shows commands
separated by silence. This is the same convention used by the demo.

```python
from solresol2_ship import decode_midi_file

decoded = decode_midi_file("solresol_ship_demo.mid")
print(decoded.chord_mode)                  # none
print(decoded.token_string)                # do= re= · ...
print(len(decoded.tokens))                 # 13 notes + 5 rests
for phrase in decoded.phrases:
    print(" ".join(token.meaning for token in phrase))
```

For a file written with the default settings (tempo 120, velocity 100,
channel 0), the `decode -> write_midi` round-trip reproduces the same `.mid`
byte for byte; the tests verify this. Chorded files also recover their
`chord_mode`. Channel, velocity, and tempo remain available in
`decoded.info.notes` / `decoded.info.tempo_bpm`, but are not part of the
tokens themselves.

## Tests

```bash
python -m unittest discover -s tests -v
```

The suite covers the lexicon, encoding/decoding, exact MIDI bytes, VLQ
encoding, rests, triads, summaries, the demo sequence, the `midi` and
`decode-midi` CLI paths, SMF reading, running status, format 1, demo
round-tripping, chord detection, decoder errors, and the web player's HTTP
API. There are 44 Python tests in total. Frontend and translation checks need
Node.js:

```bash
node --check web/app.js
node --check web/i18n.js
node tests/test_i18n.js
```

The last command verifies that all four locale packs contain the same keys and
placeholders and that every key referenced by the HTML and browser code exists.

## Project structure

```text
solresol-2.0/
├── solresol2_ship.py        # language, ship interface, CLI, MIDI -> tokens
├── solresol2_midi.py        # zero-dependency Standard MIDI File writer + reader
├── web_player.py            # local HTTP server and web player API
├── web/
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── i18n.js              # en / ru / de / ja interface strings
│   └── favicon.svg
├── solresol_ship_demo.mid   # ready-made demo (6 phrases)
├── launch_engines.mid       # single-phrase export example
├── web-player-preview.png   # web player screenshot
├── render.yaml              # Render Blueprint: free web service
├── requirements.txt         # no third-party dependencies
├── .github/workflows/
│   └── tests.yml            # CI: Python 3.10/3.12 + JS/i18n checks
├── tests/
│   ├── test_solresol2.py
│   ├── test_web_player.py
│   └── test_i18n.js         # locale/key parity validation
└── README.md
```

## Prototype limitations

- The lexicon contains exactly 35 one-symbol commands; a phrase is a sequence
  of words from that table. An arbitrary English vocabulary would require
  expanding the lexicon and probably moving to multi-symbol words.
- Export targets a single melodic line or one chord mode, plus one instrument
  (no Program Change is emitted).
- The decoder expects notes C4–B4 (MIDI 60–71) and the five Solresol
  durations; arbitrary MIDI with other pitches or durations is rejected.
- SMF formats 0 and 1 with PPQN are supported; SMPTE time division and format
  2 are not. Format 1 merges all tracks onto one timeline.
- Only the chord shapes `fifth` / `octave` / `triad` produced by this prototype
  are recognized; arbitrary chords are rejected. The first tempo meta-event is
  used.
- The web player accepts SMF files up to 5 MB and a tempo range of 20–400 BPM;
  RIFF/RMID wrappers and old browsers without Web Audio are not supported. The
  server listens only on localhost by default.
- The 35 lexicon command words (`LAUNCH`, `SHIELDS`, ...) stay English in every
  interface language; only the interface text is localized.
- This is an educational prototype, not a system for controlling real
  hardware.
