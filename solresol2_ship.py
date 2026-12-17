#!/usr/bin/env python3
"""
Solresol 2.0 — Ship Interface Prototype
========================================
A rhythmic musical language based on 7 notes x 5 durations = 35 symbols.
Demo: activate a fictional spacecraft using note sequences.

Usage:
    python solresol2_ship.py encode "launch engines"
    python solresol2_ship.py decode "do- re. mi="
    python solresol2_ship.py tap "launch engines"
    python solresol2_ship.py staff "launch engines"
    python solresol2_ship.py demo
    python solresol2_ship.py midi "launch engines"
    python solresol2_ship.py midi "shields all full" shields.mid
    python solresol2_ship.py demo-midi
    python solresol2_ship.py decode-midi solresol_ship_demo.mid
"""

import math
import os
import re
import sys
from dataclasses import dataclass
from typing import Dict, List, Tuple

from solresol2_midi import (
    CHORD_MODES,
    CHORD_OFFSETS,
    DEFAULT_TEMPO_BPM,
    MidiFileInfo,
    NOTE_MIDI,
    midi_summary,
    read_midi,
    write_midi,
)

# ---------------------------------------------------------------------------
# 1. CORE MODEL
# ---------------------------------------------------------------------------

NOTES = ["do", "re", "mi", "fa", "sol", "la", "si"]

# Duration symbol -> (name, beats, tap_pattern, ascii_note)
DURATIONS = {
    "=": ("whole",     4.0, "----",  "O"),
    "-": ("half",      2.0, "---",   "o"),
    ".": ("quarter",   1.0, "--",    "q"),
    ",": ("eighth",    0.5, "-",     "e"),
    "'": ("sixteenth", 0.25, ".",    "s"),
}

# Reverse lookup: duration name -> symbol
DUR_SYM = {v[0]: k for k, v in DURATIONS.items()}

# ---------------------------------------------------------------------------
# 2. THE 35-SYMBOL LEXICON  (7 notes x 5 durations)
# ---------------------------------------------------------------------------
# Each entry: (note, duration_symbol) -> meaning
# In a real Solresol 2.0, this table would be 1000+ entries.
# For the prototype we define a focused "ship command" subset.

LEXICON: Dict[Tuple[str, str], str] = {}


def _add(note, dur, meaning):
    LEXICON[(note, dur)] = meaning


# --- ship-relevant verbs ---
_add("do", "=", "LAUNCH")      # whole do  = launch (big, important)
_add("do", "-", "STOP")        # half do   = stop
_add("do", ".", "RUN")         # quarter   = run
_add("do", ",", "CHECK")       # eighth    = check
_add("do", "'", "PING")        # sixteenth = quick ping

_add("re", "=", "ENGINES")
_add("re", "-", "SHIELDS")
_add("re", ".", "NAVIGATION")
_add("re", ",", "COMMS")
_add("re", "'", "SENSORS")

_add("mi", "=", "ALL")
_add("mi", "-", "FRONT")
_add("mi", ".", "REAR")
_add("mi", ",", "LEFT")
_add("mi", "'", "RIGHT")

_add("fa", "=", "FULL")
_add("fa", "-", "HALF")
_add("fa", ".", "LOW")
_add("fa", ",", "IDLE")
_add("fa", "'", "EMERGENCY")

_add("sol", "=", "STATUS")
_add("sol", "-", "REPORT")
_add("sol", ".", "CONFIRM")
_add("sol", ",", "DENY")
_add("sol", "'", "ACK")

_add("la", "=", "WARP")
_add("la", "-", "ORBIT")
_add("la", ".", "DOCK")
_add("la", ",", "SCAN")
_add("la", "'", "ALERT")

_add("si", "=", "LOCKDOWN")
_add("si", "-", "UNLOCK")
_add("si", ".", "AUTH")
_add("si", ",", "KEY")
_add("si", "'", "PASSWORD")

# ---------------------------------------------------------------------------
# 3. CODE / DECODE
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(r"(do|re|mi|fa|sol|la|si)([=\-.,'])")


@dataclass
class Token:
    note: str
    dur: str
    meaning: str
    raw: str

    @property
    def beats(self) -> float:
        return DURATIONS[self.dur][1]

    @property
    def tap(self) -> str:
        return DURATIONS[self.dur][2]

    @property
    def dur_name(self) -> str:
        return DURATIONS[self.dur][0]


@dataclass(frozen=True)
class Rest:
    """A silent gap between tokens (used between the demo's commands)."""

    beats: float = 1.0
    is_rest: bool = True


def word_to_token(word: str) -> Token:
    """Map an English command word to a note+duration token."""
    word_u = word.upper()
    for (note, dur), meaning in LEXICON.items():
        if meaning == word_u:
            raw = f"{note}{dur}"
            return Token(note, dur, meaning, raw)
    raise KeyError(f"'{word}' not in Solresol 2.0 lexicon")


def encode(phrase: str) -> List[Token]:
    """Encode an English phrase into Solresol 2.0 tokens."""
    words = phrase.strip().split()
    return [word_to_token(w) for w in words]


def decode(tokens_str: str) -> List[Token]:
    """Decode a Solresol 2.0 string like 'do- re. mi=' back to tokens."""
    tokens = []
    for m in TOKEN_RE.finditer(tokens_str):
        note, dur = m.group(1), m.group(2)
        key = (note, dur)
        if key not in LEXICON:
            raise ValueError(f"Unknown token: {note}{dur}")
        tokens.append(Token(note, dur, LEXICON[key], m.group(0)))
    return tokens


# ---------------------------------------------------------------------------
# 4. CHECKSUM  (error-detection, Morse-inspired)
# ---------------------------------------------------------------------------

def checksum(tokens: List[Token]) -> str:
    """
    Simple checksum: append the note of the LAST token repeated with
    the SAME duration. Receiver verifies last two tokens match.
    This mimics how Morse operators verify call signs.
    """
    if not tokens:
        return ""
    last = tokens[-1]
    return f"{last.note}{last.dur}"


def verify_checksum(tokens: List[Token]) -> bool:
    if len(tokens) < 2:
        return False
    a, b = tokens[-2], tokens[-1]
    return (a.note, a.dur) == (b.note, b.dur)


# ---------------------------------------------------------------------------
# 5. OUTPUT FORMATTERS
# ---------------------------------------------------------------------------

def format_tap(tokens: List[Token]) -> str:
    """
    Return a Morse-like tapping pattern.
    '.' = 1 short tap, '-' = 1 long tap (3x), spaces separate notes,
    '||' separates words (pause).
    """
    return " || ".join(t.tap for t in tokens)


def format_staff(tokens: List[Token]) -> str:
    """
    ASCII 'staff' — shows each token's note, duration, and visual length.
    """
    lines = []
    lines.append("  SOLRESOL 2.0 — MUSICAL NOTATION (ASCII)")
    lines.append("  " + "─" * 60)
    for t in tokens:
        bar = "█" * max(1, int(t.beats * 2))
        lines.append(
            f"  {t.note:>3} {t.dur}  [{t.dur_name:<9}]  "
            f"{t.beats:>4.2f} beat(s)  │{bar:<8}│  → {t.meaning}"
        )
    lines.append("  " + "─" * 60)
    return "\n".join(lines)


def format_token_string(tokens: List[Token]) -> str:
    return " ".join(
        "·" if getattr(t, "is_rest", False) else t.raw
        for t in tokens
    )


# ---------------------------------------------------------------------------
# 6. SHIP COMMAND INTERFACE (the "Alien" demo)
# ---------------------------------------------------------------------------

@dataclass
class ShipState:
    engines: str = "OFF"
    shields: str = "OFF"
    navigation: str = "STANDBY"
    warp: str = "OFF"
    lockdown: bool = False
    log: List[str] = None

    def __post_init__(self):
        if self.log is None:
            self.log = []


def execute_sequence(tokens: List[Token], state: ShipState) -> List[str]:
    """
    Interpret a Solresol 2.0 token sequence as ship commands.
    Very small state machine — just for demonstration.
    """
    replies = []
    words = [t.meaning for t in tokens]

    # LAUNCH ENGINES
    if words == ["LAUNCH", "ENGINES"]:
        state.engines = "RUNNING"
        replies.append("🚀 ENGINES: RUNNING — liftoff sequence initiated")
    elif words == ["STOP", "ENGINES"]:
        state.engines = "OFF"
        replies.append("🛑 ENGINES: OFF")
    elif words == ["ENGINES", "FULL"]:
        state.engines = "FULL THRUST"
        replies.append("🔥 ENGINES: FULL THRUST")
    elif words == ["ENGINES", "LOW"]:
        state.engines = "IDLE"
        replies.append("💤 ENGINES: IDLE")
    elif words == ["SHIELDS", "ALL", "FULL"]:
        state.shields = "MAX"
        replies.append("🛡  SHIELDS: MAXIMUM")
    elif words == ["NAVIGATION", "WARP"]:
        state.warp = "ENGAGED"
        replies.append("🌌 WARP: ENGAGED")
    elif words == ["LOCKDOWN", "ALL"]:
        state.lockdown = True
        replies.append("🔒 LOCKDOWN: ACTIVE — all doors sealed")
    elif words == ["STATUS", "REPORT"]:
        replies.append(
            f"📊 STATUS: engines={state.engines}, shields={state.shields}, "
            f"nav={state.navigation}, warp={state.warp}, "
            f"lockdown={'YES' if state.lockdown else 'NO'}"
        )
    elif words == ["AUTH", "KEY"]:
        replies.append("🔑 AUTH: ACCEPTED")
    elif words == ["ALERT", "EMERGENCY"]:
        replies.append("⚠️  EMERGENCY ALERT — all stations red")
    else:
        replies.append(
            "❓ UNRECOGNIZED COMMAND — ship stays in current state. "
            f"(received: {' '.join(words)})"
        )

    state.log.extend(replies)
    return replies


# ---------------------------------------------------------------------------
# 7. MIDI EXPORT HOOKS
# ---------------------------------------------------------------------------

DEMO_PHRASES = [
    "launch engines",     # do= re=
    "engines full",       # re= fa=
    "shields all full",   # re- mi= fa=
    "navigation warp",    # re. la=
    "status report",      # sol= sol-
    "lockdown all",       # si= mi=
]

DEMO_REST_BEATS = 1.0


def demo_tokens() -> list:
    """Return the full demo token sequence, with rests between phrases."""
    all_tokens = []
    for index, phrase in enumerate(DEMO_PHRASES):
        all_tokens.extend(encode(phrase))
        if index < len(DEMO_PHRASES) - 1:
            all_tokens.append(Rest(beats=DEMO_REST_BEATS))
    return all_tokens


def _default_midi_path(phrase: str) -> str:
    """Build ``launch_engines.mid``-style filenames from an English phrase."""
    safe = "_".join(phrase.lower().split())
    safe = re.sub(r"[^a-z0-9._-]+", "_", safe).strip("._")
    return (safe or "solresol") + ".mid"


def _cmd_midi(
    phrase: str,
    out_path: str = None,
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
    chord_mode: str = "none",
) -> str:
    """Encode phrase -> write .mid -> print summary."""
    tokens = encode(phrase)
    if not tokens:
        raise ValueError("Phrase is empty")

    if out_path is None:
        out_path = _default_midi_path(phrase)

    write_midi(tokens, out_path, tempo_bpm=tempo_bpm, chord_mode=chord_mode)

    print(f"EN       : {phrase}")
    print(f"SOLRESOL : {format_token_string(tokens)}")
    print(f"MIDI     : {os.path.abspath(out_path)}")
    if chord_mode != "none":
        print(f"CHORDS   : {chord_mode}")
    print(midi_summary(tokens, tempo_bpm))
    print()
    print(f"▶ Play with:  timidity {out_path}")
    print("▶ Or drop the file on https://onlinesequencer.net/")
    print("▶ Or open in MuseScore / any DAW.")
    return out_path


def _cmd_demo_midi(
    out_path: str = "solresol_ship_demo.mid",
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
    chord_mode: str = "none",
) -> str:
    """
    Generate a single MIDI file of the full 'Alien-style' ship-activation
    sequence from the demo.
    """
    all_tokens = demo_tokens()
    write_midi(
        all_tokens,
        out_path,
        tempo_bpm=tempo_bpm,
        chord_mode=chord_mode,
    )

    note_count = sum(
        1 for token in all_tokens
        if not getattr(token, "is_rest", False)
    )
    rest_count = sum(
        1 for token in all_tokens
        if getattr(token, "is_rest", False)
    )

    print("🎹 DEMO MIDI WRITTEN")
    print(f"   file     : {os.path.abspath(out_path)}")
    print(f"   phrases  : {len(DEMO_PHRASES)}")
    print(f"   notes    : {note_count}")
    print(f"   rests    : {rest_count}")
    if chord_mode != "none":
        print(f"   chords   : {chord_mode}")
    print(midi_summary(all_tokens, tempo_bpm))
    print()
    print("   This is the 'Alien ship launch' riff — play it and imagine")
    print("   an engineer breathing into a flute while the ship wakes up. 🚀")
    return out_path


# ---------------------------------------------------------------------------
# 8. MIDI IMPORT / REVERSE DECODER
# ---------------------------------------------------------------------------

DEFAULT_DURATION_TOLERANCE_BEATS = 0.02
MIDI_NOTE_TO_NAME = {number: name for name, number in NOTE_MIDI.items()}


def _split_phrases(tokens) -> List[List[Token]]:
    """Split a token stream into phrases at every rest token."""
    phrases: List[List[Token]] = []
    current: List[Token] = []

    for token in tokens:
        if getattr(token, "is_rest", False):
            if current:
                phrases.append(current)
                current = []
        else:
            current.append(token)

    if current:
        phrases.append(current)
    return phrases


@dataclass
class DecodedMidi:
    """Result of reading a `.mid` back into Solresol 2.0 tokens."""

    info: MidiFileInfo
    tokens: list
    chord_mode: str

    @property
    def token_string(self) -> str:
        return format_token_string(self.tokens)

    @property
    def phrases(self) -> List[List[Token]]:
        return _split_phrases(self.tokens)


def _identify_group(group) -> Tuple[str, str]:
    """Return ``(chord_mode, base_note_name)`` for notes sharing an onset."""
    pitches = [note.note for note in group]
    tick = group[0].start_tick

    if len(set(pitches)) != len(pitches):
        raise ValueError(
            f"Duplicate MIDI pitches at tick {tick}: {sorted(pitches)}"
        )

    if len(group) == 1:
        note_name = MIDI_NOTE_TO_NAME.get(pitches[0])
        if note_name is None:
            raise ValueError(
                f"MIDI note {pitches[0]} at tick {tick} is outside the "
                "Solresol 2.0 range (C4–B4, MIDI 60–71)"
            )
        return "none", note_name

    sorted_pitches = sorted(pitches)
    for mode in CHORD_MODES:
        if mode == "none":
            continue
        offsets = CHORD_OFFSETS[mode]
        for note_name, base in NOTE_MIDI.items():
            expected = sorted(base + offset for offset in offsets)
            if expected == sorted_pitches:
                return mode, note_name

    raise ValueError(
        f"Unsupported chord at tick {tick}: MIDI notes {sorted_pitches}"
    )


def _nearest_duration_symbol(
    beats: float,
    tolerance_beats: float,
    tick: int,
) -> str:
    """Map a measured duration to one of the five Solresol durations."""
    best_symbol = None
    best_difference = None

    for symbol, (_, duration_beats, _, _) in DURATIONS.items():
        difference = abs(duration_beats - beats)
        if best_difference is None or difference < best_difference:
            best_symbol = symbol
            best_difference = difference

    if best_difference is None or best_difference > tolerance_beats + 1e-9:
        allowed = ", ".join(
            f"{value[1]:g}" for value in DURATIONS.values()
        )
        raise ValueError(
            f"Unsupported note duration {beats:.3f} beats at tick {tick}; "
            f"expected one of: {allowed}"
        )

    return best_symbol


def decode_midi_info(
    info: MidiFileInfo,
    duration_tolerance_beats: float = DEFAULT_DURATION_TOLERANCE_BEATS,
    include_rests: bool = True,
) -> DecodedMidi:
    """Convert parsed MIDI notes back into Solresol tokens and rests.

    Notes are expected to be monophonic, or simultaneous groups matching
    one of the export chord modes (fifth, octave, triad).  Durations must
    match one of the five Solresol durations within
    ``duration_tolerance_beats`` (default 0.02 beats).
    """
    if not isinstance(info, MidiFileInfo):
        raise TypeError("info must be a MidiFileInfo")

    if (
        isinstance(duration_tolerance_beats, bool)
        or not isinstance(duration_tolerance_beats, (int, float))
    ):
        raise TypeError("duration_tolerance_beats must be a number")
    if (
        not math.isfinite(float(duration_tolerance_beats))
        or duration_tolerance_beats < 0
    ):
        raise ValueError(
            "duration_tolerance_beats must be a finite non-negative number"
        )

    if not info.notes:
        return DecodedMidi(info=info, tokens=[], chord_mode="none")

    ppqn = info.ppqn
    tolerance_ticks = float(duration_tolerance_beats) * ppqn

    ordered_notes = sorted(
        info.notes,
        key=lambda note: (
            note.start_tick,
            note.note,
            note.channel,
            note.track,
        ),
    )

    groups = []
    for note in ordered_notes:
        if groups and groups[-1][0].start_tick == note.start_tick:
            groups[-1].append(note)
        else:
            groups.append([note])

    tokens = []
    group_modes = []
    cursor = 0

    for group in groups:
        start_tick = group[0].start_tick
        end_ticks = {note.end_tick for note in group}
        if len(end_ticks) != 1:
            raise ValueError(
                f"Chord notes at tick {start_tick} have different durations"
            )
        end_tick = group[0].end_tick

        gap_ticks = start_tick - cursor
        if gap_ticks > tolerance_ticks:
            if include_rests:
                tokens.append(Rest(beats=gap_ticks / ppqn))
        elif gap_ticks < -tolerance_ticks:
            raise ValueError(
                f"Overlapping notes near tick {start_tick}; the decoder "
                "expects one note/chord at a time"
            )

        chord_mode, note_name = _identify_group(group)
        duration_beats = (end_tick - start_tick) / ppqn
        duration_symbol = _nearest_duration_symbol(
            duration_beats,
            duration_tolerance_beats,
            start_tick,
        )
        tokens.append(
            Token(
                note_name,
                duration_symbol,
                LEXICON[(note_name, duration_symbol)],
                f"{note_name}{duration_symbol}",
            )
        )
        group_modes.append(chord_mode)
        cursor = end_tick

    trailing_ticks = info.end_tick - cursor
    if trailing_ticks > tolerance_ticks and include_rests:
        tokens.append(Rest(beats=trailing_ticks / ppqn))

    if all(mode == group_modes[0] for mode in group_modes):
        detected_mode = group_modes[0]
    else:
        detected_mode = "mixed"

    return DecodedMidi(
        info=info,
        tokens=tokens,
        chord_mode=detected_mode,
    )


def decode_midi_file(
    path: str,
    duration_tolerance_beats: float = DEFAULT_DURATION_TOLERANCE_BEATS,
    include_rests: bool = True,
) -> DecodedMidi:
    """Read ``path`` and convert its MIDI notes back to Solresol 2.0."""
    return decode_midi_info(
        read_midi(path),
        duration_tolerance_beats=duration_tolerance_beats,
        include_rests=include_rests,
    )


def _cmd_decode_midi(path: str) -> DecodedMidi:
    """Read a .mid file, print its metadata and decoded ship commands."""
    decoded = decode_midi_file(path)
    info = decoded.info

    print(f"MIDI     : {os.path.abspath(path)}")
    print(
        f"FORMAT   : {info.format} | TRACKS: {info.track_count} | "
        f"PPQN: {info.ppqn}"
    )
    if info.tempo_bpm is None:
        print(f"TEMPO    : {DEFAULT_TEMPO_BPM} BPM (default)")
    else:
        print(f"TEMPO    : {info.tempo_bpm:g} BPM")
    print(f"NOTES    : {len(info.notes)}")

    rest_count = sum(
        1 for token in decoded.tokens
        if getattr(token, "is_rest", False)
    )
    if rest_count:
        print(f"RESTS    : {rest_count}")
    if decoded.chord_mode != "none":
        print(f"CHORDS   : {decoded.chord_mode}")

    print(f"SOLRESOL : {decoded.token_string}")

    phrases = decoded.phrases
    print()
    print(f"COMMANDS : {len(phrases)}")
    if phrases:
        rendered = []
        for phrase in phrases:
            token_text = format_token_string(phrase)
            words = " ".join(token.meaning for token in phrase)
            rendered.append((token_text, words))

        width = max(len(token_text) for token_text, _ in rendered)
        for index, (token_text, words) in enumerate(rendered, start=1):
            print(f"  {index}. {token_text:<{width}}  {words}")

    return decoded


# ---------------------------------------------------------------------------
# 9. CLI
# ---------------------------------------------------------------------------

def _configure_stdio() -> None:
    """Make Unicode output deterministic on every platform.

    Interactive Windows terminals already use Unicode, but redirected
    output normally inherits the legacy code page.  A UTF-8 text layer
    keeps emoji, the ≈ sign, and the MIDI tables intact; ``errors=replace``
    is only a last-resort safety net.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main():
    _configure_stdio()

    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1].lower()

    if cmd == "encode":
        phrase = " ".join(sys.argv[2:])
        tokens = encode(phrase)
        print(f"EN   : {phrase}")
        print(f"S2.0 : {format_token_string(tokens)}")
        print(f"TAP  : {format_tap(tokens)}")
        print()
        print(format_staff(tokens))
        print(f"CHECKSUM: {checksum(tokens)}")

    elif cmd == "decode":
        s = " ".join(sys.argv[2:])
        tokens = decode(s)
        phrase = " ".join(t.meaning for t in tokens)
        print(f"S2.0 : {s}")
        print(f"EN   : {phrase}")
        print(f"TAP  : {format_tap(tokens)}")
        print(f"VALID CHECKSUM: {verify_checksum(tokens)}")

    elif cmd == "tap":
        phrase = " ".join(sys.argv[2:])
        tokens = encode(phrase)
        print(format_tap(tokens))

    elif cmd == "staff":
        phrase = " ".join(sys.argv[2:])
        tokens = encode(phrase)
        print(format_staff(tokens))

    elif cmd == "demo":
        print("=" * 64)
        print("  SOLRESOL 2.0 — ALIEN-STYLE SHIP INTERFACE DEMO")
        print("=" * 64)
        state = ShipState()
        commands = [
            ("engineer taps: LAUNCH ENGINES",   "launch engines"),
            ("engineer plays: ENGINES FULL",    "engines full"),
            ("engineer taps: SHIELDS ALL FULL", "shields all full"),
            ("engineer plays: NAVIGATION WARP", "navigation warp"),
            ("engineer asks: STATUS REPORT",    "status report"),
            ("engineer locks: LOCKDOWN ALL",    "lockdown all"),
            ("engineer asks: STATUS REPORT",    "status report"),
        ]
        for label, phrase in commands:
            print()
            print(f"▶ {label}")
            tokens = encode(phrase)
            print(f"   notes : {format_token_string(tokens)}")
            print(f"   taps  : {format_tap(tokens)}")
            for reply in execute_sequence(tokens, state):
                print(f"   ship  : {reply}")
        print()
        print("=" * 64)
        print("  LOG:")
        for entry in state.log:
            print(f"   • {entry}")
        print("=" * 64)

    elif cmd == "midi":
        args = sys.argv[2:]
        if not args:
            print('Usage: python solresol2_ship.py midi "<phrase>" [out.mid]')
            return

        # Optional output path: `midi "shields all full" shields.mid`
        out_path = None
        if len(args) > 1 and args[-1].lower().endswith(".mid"):
            out_path = args[-1]
            args = args[:-1]

        phrase = " ".join(args)
        if not phrase:
            print('Usage: python solresol2_ship.py midi "<phrase>" [out.mid]')
            return

        try:
            _cmd_midi(phrase, out_path)
        except KeyError as exc:
            print(f"Unknown word: {exc.args[0]}")
        except (TypeError, ValueError) as exc:
            print(f"Error: {exc}")

    elif cmd == "demo-midi":
        out_path = (
            sys.argv[2]
            if len(sys.argv) > 2
            else "solresol_ship_demo.mid"
        )
        try:
            _cmd_demo_midi(out_path)
        except (TypeError, ValueError) as exc:
            print(f"Error: {exc}")

    elif cmd == "decode-midi":
        args = sys.argv[2:]
        if not args:
            print("Usage: python solresol2_ship.py decode-midi <file.mid>")
            return
        in_path = " ".join(args)
        try:
            _cmd_decode_midi(in_path)
        except (OSError, TypeError, ValueError) as exc:
            print(f"Error: {exc}")

    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)


if __name__ == "__main__":
    main()
