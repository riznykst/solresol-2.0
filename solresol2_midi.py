"""Zero-dependency Standard MIDI File v1.0 writer and reader for Solresol 2.0.

The Solresol token objects are duck-typed: only ``note`` and ``beats`` are
required.  A rest is any object with ``is_rest = True`` and a ``beats``
attribute (see ``solresol2_ship.Rest``).

``write_midi`` generates a Format 0 Standard MIDI File with:

* one track;
* 480 ticks per quarter note;
* a tempo meta-event at tick 0;
* note-on / note-off pairs;
* an end-of-track meta-event.

``read_midi`` / ``parse_midi`` are the reverse direction: they read Format 0
and Format 1 files (including running status, multiple tracks, and meta
events) and return absolute-tick note events for the Solresol decoder.

No third-party packages are needed.
"""

from __future__ import annotations

import math
import os
import struct
from dataclasses import dataclass
from typing import Any, Iterable, List, Optional, Tuple

# ---------------------------------------------------------------------------
# MIDI constants
# ---------------------------------------------------------------------------

# Solresol 2.0 alphabet mapped to the C-major scale, octave 4.
NOTE_MIDI = {
    "do": 60,   # C4
    "re": 62,   # D4
    "mi": 64,   # E4
    "fa": 65,   # F4
    "sol": 67,  # G4
    "la": 69,   # A4
    "si": 71,   # B4
}

TICKS_PER_QUARTER = 480
DEFAULT_VELOCITY = 100
DEFAULT_TEMPO_BPM = 120

# Maximum values allowed by the MIDI specification.
MAX_VLQ = 0x0FFFFFFF
MAX_TEMPO_US = 0xFFFFFF

CHORD_MODES = ("none", "fifth", "octave", "triad")
CHORD_OFFSETS = {
    "none": (0,),
    "fifth": (0, 7),
    "octave": (0, 12),
    "triad": (0, 4, 7),
}

__all__ = [
    "NOTE_MIDI",
    "TICKS_PER_QUARTER",
    "DEFAULT_VELOCITY",
    "DEFAULT_TEMPO_BPM",
    "CHORD_MODES",
    "CHORD_OFFSETS",
    "MidiFormatError",
    "MidiNote",
    "MidiFileInfo",
    "parse_midi",
    "read_midi",
    "midi_bytes",
    "write_midi",
    "write_midi_chorded",
    "midi_summary",
]


# ---------------------------------------------------------------------------
# Low-level MIDI helpers
# ---------------------------------------------------------------------------

def _vlq(value: int) -> bytes:
    """Encode a non-negative integer as a MIDI variable-length quantity.

    A delta-time can be at most ``0x0FFFFFFF`` (four 7-bit groups).
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("VLQ value must be an integer")
    if value < 0:
        raise ValueError("VLQ must be non-negative")
    if value > MAX_VLQ:
        raise ValueError(
            f"VLQ {value} exceeds the MIDI maximum of {MAX_VLQ}"
        )

    out = bytearray([value & 0x7F])
    value >>= 7
    while value:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.reverse()
    return bytes(out)


# Alias without the leading underscore, for callers that want the encoder.
vlq = _vlq


def _tempo_us(tempo_bpm: float) -> int:
    """Return microseconds per quarter note, validating the 24-bit field."""
    if isinstance(tempo_bpm, bool) or not isinstance(tempo_bpm, (int, float)):
        raise TypeError("tempo_bpm must be a number")
    if not math.isfinite(float(tempo_bpm)) or tempo_bpm <= 0:
        raise ValueError("tempo_bpm must be a finite positive number")

    us_per_quarter = int(round(60_000_000 / float(tempo_bpm)))
    if not 1 <= us_per_quarter <= MAX_TEMPO_US:
        raise ValueError(
            f"tempo_bpm={tempo_bpm!r} cannot be represented by a MIDI "
            "tempo meta-event (24-bit microseconds per quarter note)"
        )
    return us_per_quarter


def _tempo_event(tempo_bpm: float) -> bytes:
    """Return the Meta Set Tempo event at delta-time 0: ``FF 51 03 tttttt``."""
    us_per_quarter = _tempo_us(tempo_bpm)
    return b"\x00\xff\x51\x03" + us_per_quarter.to_bytes(3, "big")


def _channel_and_velocity(channel: int, velocity: int) -> tuple[int, int]:
    if isinstance(channel, bool) or not isinstance(channel, int):
        raise TypeError("channel must be an integer from 0 to 15")
    if not 0 <= channel <= 15:
        raise ValueError("channel must be an integer from 0 to 15")

    if isinstance(velocity, bool) or not isinstance(velocity, int):
        raise TypeError("velocity must be an integer from 1 to 127")
    if not 1 <= velocity <= 127:
        raise ValueError("velocity must be an integer from 1 to 127")
    return channel, velocity


def _validate_chord_mode(chord_mode: str) -> None:
    if chord_mode not in CHORD_OFFSETS:
        raise ValueError(
            f"Unknown chord_mode {chord_mode!r}; expected one of "
            f"{', '.join(CHORD_MODES)}"
        )


def _is_rest(token: Any) -> bool:
    if bool(getattr(token, "is_rest", False)):
        return True
    note = getattr(token, "note", None)
    return note is None or note == ""


def _midi_note(note: Any) -> int:
    """Map a Solresol note name (or a raw MIDI number) to 0..127."""
    if isinstance(note, str):
        name = note.strip().lower()
        try:
            return NOTE_MIDI[name]
        except KeyError:
            raise ValueError(
                f"Unknown Solresol note {note!r}; expected one of "
                f"{', '.join(NOTE_MIDI)}"
            ) from None

    if isinstance(note, int) and not isinstance(note, bool):
        if 0 <= note <= 127:
            return note

    raise ValueError(
        f"Invalid MIDI note {note!r}; expected a Solresol note name or 0..127"
    )


def _token_ticks(token: Any) -> int:
    """Convert ``token.beats`` into MIDI ticks (4.0 beats = a whole note)."""
    beats = getattr(token, "beats", None)
    if beats is None:
        raise TypeError("A Solresol token must provide a 'beats' attribute")
    if isinstance(beats, bool) or not isinstance(beats, (int, float)):
        raise TypeError("token.beats must be a number")
    if not math.isfinite(float(beats)) or beats < 0:
        raise ValueError("token.beats must be a finite non-negative number")

    ticks = int(round(float(beats) * TICKS_PER_QUARTER))
    return ticks


def _chord_notes(token: Any, chord_mode: str) -> tuple[int, ...]:
    """Return the simultaneous MIDI notes for one token."""
    if _is_rest(token):
        return ()

    base = _midi_note(getattr(token, "note", None))
    notes = tuple(base + offset for offset in CHORD_OFFSETS[chord_mode])
    for note in notes:
        if not 0 <= note <= 127:
            raise ValueError(
                f"Chord {chord_mode!r} takes note {note} outside the MIDI range"
            )
    return notes


# ---------------------------------------------------------------------------
# Event stream / file writer
# ---------------------------------------------------------------------------

def _events_from_tokens(
    tokens: Iterable[Any],
    channel: int = 0,
    velocity: int = DEFAULT_VELOCITY,
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
    chord_mode: str = "none",
) -> bytes:
    """Build the raw ``MTrk`` event stream for a token sequence.

    Rests do not emit events.  Their duration is carried forward as extra
    delta-time before the next note-on (or before the end-of-track event).
    """
    channel, velocity = _channel_and_velocity(channel, velocity)
    _validate_chord_mode(chord_mode)

    events = [_tempo_event(tempo_bpm)]
    pending_ticks = 0

    for token in tokens:
        duration_ticks = _token_ticks(token)
        notes = _chord_notes(token, chord_mode)

        if not notes:
            pending_ticks += duration_ticks
            continue

        # Note-ons: the first carries any accumulated rest, the rest are
        # simultaneous (delta 0), which makes the chord sound together.
        for index, note in enumerate(notes):
            delta = pending_ticks if index == 0 else 0
            events.append(
                _vlq(delta)
                + bytes((0x90 | channel, note, velocity))
            )
        pending_ticks = 0

        # Note-offs: the whole chord ends after the token's duration.
        for index, note in enumerate(notes):
            delta = duration_ticks if index == 0 else 0
            events.append(
                _vlq(delta)
                + bytes((0x80 | channel, note, 0))
            )

    # A trailing rest simply postpones the end-of-track event.
    events.append(_vlq(pending_ticks) + b"\xff\x2f\x00")
    return b"".join(events)


def midi_bytes(
    tokens: Iterable[Any],
    channel: int = 0,
    velocity: int = DEFAULT_VELOCITY,
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
    chord_mode: str = "none",
) -> bytes:
    """Return the Standard MIDI File as bytes instead of writing a file.

    This is the in-memory counterpart of :func:`write_midi`; the web player
    uses it to serve generated MIDI downloads without temporary files.
    """
    track_data = _events_from_tokens(
        tokens,
        channel=channel,
        velocity=velocity,
        tempo_bpm=tempo_bpm,
        chord_mode=chord_mode,
    )

    # MThd header: format=0, ntrks=1, division=480 PPQN.
    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, TICKS_PER_QUARTER)
    return header + b"MTrk" + struct.pack(">I", len(track_data)) + track_data


def write_midi(
    tokens: Iterable[Any],
    path: str,
    channel: int = 0,
    velocity: int = DEFAULT_VELOCITY,
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
    chord_mode: str = "none",
) -> str:
    """Write a Standard MIDI File (format 0, one track) for ``tokens``.

    Parameters
    ----------
    tokens:
        Solresol token sequence.  Rests are supported (see module docstring).
    path:
        Output ``.mid`` path.  Missing parent directories are created.
    channel, velocity, tempo_bpm:
        MIDI channel (0..15), note velocity (1..127), and tempo in BPM.
    chord_mode:
        One of ``"none"``, ``"fifth"``, ``"octave"``, or ``"triad"``.

    Returns
    -------
    str
        The path that was written.
    """
    data = midi_bytes(
        tokens,
        channel=channel,
        velocity=velocity,
        tempo_bpm=tempo_bpm,
        chord_mode=chord_mode,
    )

    target = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(target))
    if parent:
        os.makedirs(parent, exist_ok=True)

    with open(target, "wb") as midi_file:
        midi_file.write(data)

    return target


def write_midi_chorded(
    tokens: Iterable[Any],
    path: str,
    chord_mode: str = "fifth",
    channel: int = 0,
    velocity: int = 90,
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
) -> str:
    """Write a MIDI file with every token expanded into a chord.

    ``chord_mode`` may be ``"none"``, ``"fifth"``, ``"octave"``, or
    ``"triad"``.  The default is a perfect fifth above each note, using
    velocity 90, which is a convenient starting point for an organ-like
    "alien" sound.
    """
    return write_midi(
        tokens,
        path,
        channel=channel,
        velocity=velocity,
        tempo_bpm=tempo_bpm,
        chord_mode=chord_mode,
    )


# ---------------------------------------------------------------------------
# Standard MIDI File reader
# ---------------------------------------------------------------------------

class MidiFormatError(ValueError):
    """Raised when a file is malformed or uses unsupported SMF features."""


@dataclass(frozen=True)
class MidiNote:
    """One note with absolute times in MIDI ticks."""

    track: int
    channel: int
    note: int
    velocity: int
    start_tick: int
    end_tick: int

    @property
    def duration_ticks(self) -> int:
        return self.end_tick - self.start_tick


@dataclass(frozen=True)
class MidiFileInfo:
    """Parsed contents of an SMF, independent of any Solresol semantics."""

    format: int
    track_count: int
    ppqn: int
    end_tick: int
    notes: Tuple[MidiNote, ...]
    tempo_us_per_quarter: Optional[int]

    @property
    def tempo_bpm(self) -> Optional[float]:
        """Tempo of the first Set Tempo event, or ``None`` if none exists."""
        if self.tempo_us_per_quarter is None:
            return None
        return 60_000_000.0 / self.tempo_us_per_quarter


def _read_vlq(data: bytes, index: int) -> Tuple[int, int]:
    """Read a variable-length quantity from ``data`` starting at ``index``."""
    value = 0
    for _ in range(4):
        if index >= len(data):
            raise MidiFormatError("Truncated variable-length quantity")
        byte = data[index]
        index += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, index
    raise MidiFormatError("Variable-length quantity is longer than four bytes")


def _parse_track(
    payload: bytes,
    track_index: int,
    ppqn: int,
) -> Tuple[List[MidiNote], int, Optional[int]]:
    """Parse one ``MTrk`` payload into absolute-tick notes."""
    offset = 0
    tick = 0
    running_status: Optional[int] = None
    active_notes = {}
    notes: List[MidiNote] = []
    end_tick: Optional[int] = None
    track_tempo_us: Optional[int] = None

    while offset < len(payload):
        delta, offset = _read_vlq(payload, offset)
        tick += delta

        if offset >= len(payload):
            raise MidiFormatError(
                f"Track {track_index}: missing event after delta-time"
            )

        first_byte = payload[offset]
        if first_byte < 0x80:
            if running_status is None:
                raise MidiFormatError(
                    f"Track {track_index}: data byte without a status byte"
                )
            status = running_status
        else:
            status = first_byte
            offset += 1
            running_status = status if status < 0xF0 else None

        # --- Meta events -------------------------------------------------
        if status == 0xFF:
            if offset >= len(payload):
                raise MidiFormatError(
                    f"Track {track_index}: truncated meta-event"
                )
            meta_type = payload[offset]
            offset += 1
            meta_length, offset = _read_vlq(payload, offset)
            meta_end = offset + meta_length
            if meta_end > len(payload):
                raise MidiFormatError(
                    f"Track {track_index}: truncated meta-event payload"
                )
            meta_data = payload[offset:meta_end]
            offset = meta_end

            if meta_type == 0x51:
                if meta_length != 3:
                    raise MidiFormatError(
                        f"Track {track_index}: tempo meta-event must be 3 bytes"
                    )
                tempo_us = int.from_bytes(meta_data, "big")
                if tempo_us <= 0:
                    raise MidiFormatError(
                        f"Track {track_index}: tempo must be positive"
                    )
                if track_tempo_us is None:
                    track_tempo_us = tempo_us
            elif meta_type == 0x2F:
                # End of Track.  Anything after it is ignored.
                end_tick = tick
                break
            continue

        # --- System Exclusive events -------------------------------------
        if status in (0xF0, 0xF7):
            sysex_length, offset = _read_vlq(payload, offset)
            offset += sysex_length
            if offset > len(payload):
                raise MidiFormatError(
                    f"Track {track_index}: truncated SysEx event"
                )
            continue

        # Standard MIDI Files only contain F0/F7/FF system events.
        if status >= 0xF0:
            raise MidiFormatError(
                f"Track {track_index}: unsupported system status "
                f"0x{status:02X}"
            )

        # --- MIDI channel events ----------------------------------------
        kind = status & 0xF0
        channel = status & 0x0F
        data_length = 1 if kind in (0xC0, 0xD0) else 2
        data_end = offset + data_length
        if data_end > len(payload):
            raise MidiFormatError(
                f"Track {track_index}: truncated channel event"
            )
        data = payload[offset:data_end]
        offset = data_end
        if any(byte & 0x80 for byte in data):
            raise MidiFormatError(
                f"Track {track_index}: status byte inside channel data"
            )

        if kind == 0x90 and data[1] != 0:
            # Note On (velocity 0 is a Note Off by MIDI convention).
            key = (channel, data[0])
            active_notes.setdefault(key, []).append((tick, data[1]))
        elif kind == 0x80 or (kind == 0x90 and data[1] == 0):
            # Note Off (or Note On with velocity 0).
            key = (channel, data[0])
            starts = active_notes.get(key)
            if not starts:
                raise MidiFormatError(
                    f"Track {track_index}: Note Off without Note On "
                    f"at tick {tick}"
                )
            start_tick, velocity = starts.pop(0)
            if not starts:
                del active_notes[key]
            notes.append(
                MidiNote(
                    track=track_index,
                    channel=channel,
                    note=data[0],
                    velocity=velocity,
                    start_tick=start_tick,
                    end_tick=tick,
                )
            )

        # Other channel messages (program change, controller, pressure,
        # pitch bend) are irrelevant to the Solresol decoder.

    if active_notes:
        raise MidiFormatError(
            f"Track {track_index}: unterminated notes (missing Note Off)"
        )
    if end_tick is None:
        # Be liberal with files that omit End of Track.
        end_tick = tick

    return notes, end_tick, track_tempo_us


def parse_midi(data: bytes) -> MidiFileInfo:
    """Parse Standard MIDI File bytes into a :class:`MidiFileInfo`."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("parse_midi expects bytes")
    data = bytes(data)

    if len(data) < 14:
        raise MidiFormatError("File is too short to be a Standard MIDI File")
    if data[:4] != b"MThd":
        raise MidiFormatError("Missing MThd header")
    header_length = int.from_bytes(data[4:8], "big")
    if header_length < 6:
        raise MidiFormatError("MThd header is shorter than 6 bytes")
    if 8 + header_length > len(data):
        raise MidiFormatError("Truncated MThd header")

    file_format = int.from_bytes(data[8:10], "big")
    track_count = int.from_bytes(data[10:12], "big")
    division = int.from_bytes(data[12:14], "big")

    if file_format not in (0, 1):
        raise MidiFormatError(
            f"Unsupported SMF format {file_format}; only formats 0 and 1 "
            "are supported"
        )
    if track_count < 1:
        raise MidiFormatError("SMF contains no tracks")
    if file_format == 0 and track_count != 1:
        raise MidiFormatError("SMF format 0 must contain exactly one track")
    if division & 0x8000:
        raise MidiFormatError("SMPTE time division is not supported")
    if division == 0:
        raise MidiFormatError("PPQN division must be greater than zero")

    offset = 8 + header_length
    all_notes: List[MidiNote] = []
    track_end_ticks: List[int] = []
    tempo_us_per_quarter: Optional[int] = None

    for track_index in range(track_count):
        if offset + 8 > len(data):
            raise MidiFormatError(
                f"Missing track chunk {track_index + 1} of {track_count}"
            )
        chunk_type = data[offset:offset + 4]
        chunk_length = int.from_bytes(data[offset + 4:offset + 8], "big")
        offset += 8

        if chunk_type != b"MTrk":
            raise MidiFormatError(
                f"Expected MTrk chunk, got {chunk_type!r}"
            )
        if offset + chunk_length > len(data):
            raise MidiFormatError(
                f"Track chunk {track_index + 1} is truncated"
            )

        payload = data[offset:offset + chunk_length]
        offset += chunk_length

        notes, track_end_tick, track_tempo = _parse_track(
            payload,
            track_index,
            division,
        )
        all_notes.extend(notes)
        track_end_ticks.append(track_end_tick)
        if tempo_us_per_quarter is None and track_tempo is not None:
            tempo_us_per_quarter = track_tempo

    end_tick = max(
        track_end_ticks
        + [note.end_tick for note in all_notes]
    )
    all_notes.sort(
        key=lambda note: (
            note.start_tick,
            note.end_tick,
            note.track,
            note.channel,
            note.note,
        )
    )

    return MidiFileInfo(
        format=file_format,
        track_count=track_count,
        ppqn=division,
        end_tick=end_tick,
        notes=tuple(all_notes),
        tempo_us_per_quarter=tempo_us_per_quarter,
    )


def read_midi(path: str) -> MidiFileInfo:
    """Read and parse a Standard MIDI File from ``path``."""
    with open(path, "rb") as midi_file:
        return parse_midi(midi_file.read())


# ---------------------------------------------------------------------------
# Human-readable summary
# ---------------------------------------------------------------------------

def _bpm_label(tempo_bpm: float) -> str:
    if isinstance(tempo_bpm, int):
        return str(tempo_bpm)
    return f"{float(tempo_bpm):g}"


def midi_summary(
    tokens: Iterable[Any],
    tempo_bpm: float = DEFAULT_TEMPO_BPM,
) -> str:
    """Return a human-readable summary of what the MIDI sequence contains."""
    _tempo_us(tempo_bpm)

    total_ticks = 0
    note_count = 0
    pitches = []

    for token in tokens:
        total_ticks += _token_ticks(token)
        if _is_rest(token):
            continue
        note_count += 1
        pitches.append(_midi_note(getattr(token, "note", None)))

    total_seconds = (
        total_ticks / TICKS_PER_QUARTER * (60.0 / float(tempo_bpm))
    )
    if pitches:
        pitch_range = f"{min(pitches)} – {max(pitches)} (MIDI)"
    else:
        pitch_range = "n/a"

    return (
        f"  notes      : {note_count}\n"
        f"  duration   : {total_ticks} ticks "
        f"(≈ {total_seconds:.2f} s @ {_bpm_label(tempo_bpm)} BPM)\n"
        f"  pitch range: {pitch_range}"
    )
