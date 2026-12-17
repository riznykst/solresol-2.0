"""Regression tests for the Solresol 2.0 prototype and its MIDI export."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import solresol2_ship as ship  # noqa: E402
from solresol2_midi import (  # noqa: E402
    MidiFormatError,
    NOTE_MIDI,
    midi_bytes,
    midi_summary,
    parse_midi,
    read_midi,
    vlq,
    write_midi,
    write_midi_chorded,
)

# Readable MIDI fixtures: 14-byte MThd + 8-byte MTrk header follow.
HEADER = bytes.fromhex(
    "4d546864"            # MThd
    "00000006"            # header length
    "0000"                # format 0
    "0001"                # one track
    "01e0"                # 480 ticks per quarter note
)


def make_track(data: bytes) -> bytes:
    return b"MTrk" + len(data).to_bytes(4, "big") + data


def make_smf(tracks, file_format: int = 0, ppqn: int = 480) -> bytes:
    header = (
        b"MThd\x00\x00\x00\x06"
        + file_format.to_bytes(2, "big")
        + len(tracks).to_bytes(2, "big")
        + ppqn.to_bytes(2, "big")
    )
    return header + b"".join(make_track(track) for track in tracks)


class TestSolresolCore(unittest.TestCase):
    def test_lexicon_has_35_symbols(self):
        self.assertEqual(len(ship.LEXICON), 35)
        self.assertEqual(
            len(set(ship.LEXICON.keys())),
            35,
        )

    def test_original_command_vocabulary(self):
        expected = {
            ("do", "="): "LAUNCH",
            ("do", "-"): "STOP",
            ("re", "="): "ENGINES",
            ("re", "-"): "SHIELDS",
            ("re", "."): "NAVIGATION",
            ("mi", "="): "ALL",
            ("fa", "="): "FULL",
            ("sol", "="): "STATUS",
            ("sol", "-"): "REPORT",
            ("la", "="): "WARP",
            ("si", "="): "LOCKDOWN",
        }
        for key, meaning in expected.items():
            self.assertEqual(ship.LEXICON[key], meaning)

    def test_encode_all_demo_phrases(self):
        expected = {
            "launch engines": "do= re=",
            "engines full": "re= fa=",
            "shields all full": "re- mi= fa=",
            "navigation warp": "re. la=",
            "status report": "sol= sol-",
            "lockdown all": "si= mi=",
        }
        for phrase, token_string in expected.items():
            with self.subTest(phrase=phrase):
                tokens = ship.encode(phrase)
                self.assertEqual(ship.format_token_string(tokens), token_string)

    def test_decode_round_trip(self):
        tokens = ship.encode("shields all full")
        decoded = ship.decode("re- mi= fa=")
        self.assertEqual(
            [(t.note, t.dur, t.meaning) for t in decoded],
            [(t.note, t.dur, t.meaning) for t in tokens],
        )

    def test_tap_and_checksum(self):
        tokens = ship.encode("launch engines")
        self.assertEqual(ship.format_tap(tokens), "---- || ----")
        self.assertEqual(ship.checksum(tokens), "re=")
        self.assertFalse(ship.verify_checksum(tokens))

    def test_unknown_word_raises(self):
        with self.assertRaises(KeyError):
            ship.encode("launch moon")


class TestMidiWriter(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_vlq_encoding(self):
        cases = {
            0: b"\x00",
            1: b"\x01",
            127: b"\x7f",
            128: b"\x81\x00",
            480: b"\x83\x60",
            1920: b"\x8f\x00",
            0x0FFFFFFF: b"\xff\xff\xff\x7f",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(vlq(value), expected)

        with self.assertRaises(ValueError):
            vlq(-1)
        with self.assertRaises(ValueError):
            vlq(0x10000000)

    def test_midi_bytes_matches_written_file(self):
        tokens = ship.encode("launch engines")
        data = midi_bytes(tokens)
        out = self.tmp / "in_memory.mid"
        write_midi(tokens, out)

        self.assertEqual(data, out.read_bytes())

    def test_exact_smf_bytes_for_launch_engines(self):
        out = self.tmp / "launch_engines.mid"
        returned = write_midi(ship.encode("launch engines"), out)

        self.assertEqual(returned, str(out))
        data = out.read_bytes()

        # MThd, format 0, 1 track, 480 PPQN; MTrk length 29 bytes.
        self.assertEqual(
            data.hex(),
            "4d546864000000060000000101e0"
            "4d54726b0000001d"
            "00ff510307a120"      # tempo 500000 us = 120 BPM
            "00903c64"            # C4 on
            "8f00803c00"          # C4 off after 1920 ticks (whole note)
            "00903e64"            # D4 on
            "8f00803e00"          # D4 off after 1920 ticks
            "00ff2f00",           # end of track
        )

    def test_rest_delays_the_next_note_without_sounding(self):
        tokens = [
            ship.encode("launch")[0],
            ship.Rest(1.0),
            ship.encode("engines")[0],
        ]
        out = self.tmp / "rest.mid"
        write_midi(tokens, out)
        data = out.read_bytes()

        self.assertEqual(
            data.hex(),
            "4d546864000000060000000101e0"
            "4d54726b0000001e"
            "00ff510307a120"
            "00903c64"            # C4 on at tick 0
            "8f00803c00"          # C4 off at tick 1920
            "8360"                # one quarter of silence (480 ticks)
            "903e64"              # D4 on at tick 2400
            "8f00803e00"          # D4 off at tick 4320
            "00ff2f00",
        )

        # There are two real notes; the rest did not become a note on/off pair.
        self.assertEqual(data.count(b"\x90"), 2)
        self.assertEqual(data.count(b"\x80"), 2)

    def test_trailing_rest_extends_end_of_track(self):
        out = self.tmp / "trailing_rest.mid"
        write_midi([ship.encode("launch")[0], ship.Rest(2.0)], out)
        data = out.read_bytes()

        # 2 beats * 480 = 960 ticks = VLQ 87 40, carried by the EOT event.
        self.assertTrue(data.endswith(bytes.fromhex("8740ff2f00")))

    def test_chorded_triad_writes_simultaneous_notes(self):
        out = self.tmp / "organ_triad.mid"
        write_midi_chorded(
            [ship.encode("launch")[0]],
            out,
            chord_mode="triad",
        )
        data = out.read_bytes()

        self.assertEqual(
            data.hex(),
            "4d546864000000060000000101e0"
            "4d54726b00000024"
            "00ff510307a120"
            "00903c5a"            # C4 on (velocity 90)
            "0090405a"            # E4 on, same tick
            "0090435a"            # G4 on, same tick
            "8f00803c00"          # C4 off after 1920 ticks
            "00804000"            # E4 off, same tick
            "00804300"            # G4 off, same tick
            "00ff2f00",
        )

    def test_velocity_channel_and_chord_validation(self):
        tokens = ship.encode("launch")
        out = self.tmp / "invalid.mid"

        with self.assertRaises(ValueError):
            write_midi(tokens, out, channel=16)
        with self.assertRaises(ValueError):
            write_midi(tokens, out, velocity=128)
        with self.assertRaises(ValueError):
            write_midi(tokens, out, chord_mode="quartal")
        with self.assertRaises(ValueError):
            write_midi(tokens, out, tempo_bpm=0)

    def test_tempo_changes_duration_summary(self):
        tokens = ship.encode("launch engines")
        self.assertIn(
            "3840 ticks (≈ 8.00 s @ 60 BPM)",
            midi_summary(tokens, tempo_bpm=60),
        )

    def test_summary_for_launch_engines(self):
        summary = midi_summary(ship.encode("launch engines"), 120)
        self.assertEqual(
            summary.splitlines(),
            [
                "  notes      : 2",
                "  duration   : 3840 ticks (≈ 4.00 s @ 120 BPM)",
                "  pitch range: 60 – 62 (MIDI)",
            ],
        )

    def test_demo_sequence_has_13_notes_and_5_rests(self):
        tokens = ship.demo_tokens()
        self.assertEqual(len(tokens), 18)
        self.assertEqual(
            sum(1 for token in tokens if getattr(token, "is_rest", False)),
            5,
        )
        self.assertEqual(
            sum(1 for token in tokens if not getattr(token, "is_rest", False)),
            13,
        )
        summary = midi_summary(tokens, 120)
        self.assertEqual(
            summary.splitlines(),
            [
                "  notes      : 13",
                "  duration   : 24000 ticks (≈ 25.00 s @ 120 BPM)",
                "  pitch range: 60 – 71 (MIDI)",
            ],
        )

    def test_midi_command_helper_writes_file_and_prints_summary(self):
        out = self.tmp / "shields.mid"
        buffer = io.StringIO()

        with redirect_stdout(buffer):
            result = ship._cmd_midi("shields all full", str(out))

        self.assertEqual(result, str(out))
        self.assertTrue(out.exists())
        output = buffer.getvalue()
        self.assertIn("SOLRESOL : re- mi= fa=", output)
        self.assertIn("notes      : 3", output)
        self.assertIn("duration   : 4800 ticks (≈ 5.00 s @ 120 BPM)", output)

    def test_demo_midi_helper_writes_file_and_reports_counts(self):
        out = self.tmp / "demo.mid"
        buffer = io.StringIO()

        with redirect_stdout(buffer):
            result = ship._cmd_demo_midi(str(out))

        self.assertEqual(result, str(out))
        self.assertTrue(out.exists())
        self.assertTrue(out.read_bytes().startswith(HEADER))
        output = buffer.getvalue()
        self.assertIn("phrases  : 6", output)
        self.assertIn("notes    : 13", output)
        self.assertIn("rests    : 5", output)
        self.assertIn("duration   : 24000 ticks", output)

    def test_cli_midi_branch_accepts_output_path(self):
        out = self.tmp / "cli.mid"
        buffer = io.StringIO()
        original_argv = sys.argv

        try:
            sys.argv = [
                "solresol2_ship.py",
                "midi",
                "launch engines",
                str(out),
            ]
            with redirect_stdout(buffer):
                ship.main()
        finally:
            sys.argv = original_argv

        self.assertTrue(out.exists())
        self.assertIn("MIDI     :", buffer.getvalue())
        self.assertIn("notes      : 2", buffer.getvalue())

    def test_default_filename(self):
        self.assertEqual(
            ship._default_midi_path("launch engines"),
            "launch_engines.mid",
        )

    def test_note_table(self):
        self.assertEqual(NOTE_MIDI["do"], 60)
        self.assertEqual(NOTE_MIDI["si"], 71)
        self.assertEqual(len(NOTE_MIDI), 7)


class TestMidiReaderAndDecoder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_read_midi_reports_demo_structure(self):
        path = self.tmp / "demo.mid"
        write_midi(ship.demo_tokens(), path)

        info = read_midi(path)

        self.assertEqual(info.format, 0)
        self.assertEqual(info.track_count, 1)
        self.assertEqual(info.ppqn, 480)
        self.assertEqual(info.end_tick, 24000)
        self.assertEqual(len(info.notes), 13)
        self.assertEqual(info.tempo_us_per_quarter, 500000)
        self.assertAlmostEqual(info.tempo_bpm, 120.0)
        self.assertTrue(all(note.channel == 0 for note in info.notes))
        self.assertTrue(all(note.velocity == 100 for note in info.notes))
        self.assertEqual(
            [(note.start_tick, note.end_tick) for note in info.notes[:2]],
            [(0, 1920), (1920, 3840)],
        )

    def test_decode_demo_roundtrip(self):
        path = self.tmp / "demo.mid"
        write_midi(ship.demo_tokens(), path)

        decoded = ship.decode_midi_file(path)

        self.assertEqual(decoded.chord_mode, "none")
        self.assertEqual(
            decoded.token_string,
            "do= re= · re= fa= · re- mi= fa= · re. la= · "
            "sol= sol- · si= mi=",
        )
        self.assertEqual(len(decoded.phrases), 6)
        self.assertEqual(
            [
                " ".join(token.meaning for token in phrase)
                for phrase in decoded.phrases
            ],
            [
                "LAUNCH ENGINES",
                "ENGINES FULL",
                "SHIELDS ALL FULL",
                "NAVIGATION WARP",
                "STATUS REPORT",
                "LOCKDOWN ALL",
            ],
        )

        roundtrip = self.tmp / "roundtrip.mid"
        write_midi(decoded.tokens, roundtrip, tempo_bpm=120)
        self.assertEqual(path.read_bytes(), roundtrip.read_bytes())

    def test_decode_without_rests(self):
        path = self.tmp / "demo.mid"
        write_midi(ship.demo_tokens(), path)

        decoded = ship.decode_midi_file(path, include_rests=False)

        self.assertEqual(len(decoded.tokens), 13)
        self.assertFalse(
            any(getattr(token, "is_rest", False) for token in decoded.tokens)
        )

    def test_decode_leading_and_trailing_rests(self):
        path = self.tmp / "rests.mid"
        tokens = [
            ship.Rest(0.5),
            ship.encode("launch")[0],
            ship.Rest(1.0),
            ship.encode("engines")[0],
            ship.Rest(0.25),
        ]
        write_midi(tokens, path)

        decoded = ship.decode_midi_file(path)
        summary = [
            (
                bool(getattr(token, "is_rest", False)),
                getattr(token, "beats", None),
                getattr(token, "note", None),
                getattr(token, "dur", None),
            )
            for token in decoded.tokens
        ]

        self.assertEqual(
            summary,
            [
                (True, 0.5, None, None),
                (False, 4.0, "do", "="),
                (True, 1.0, None, None),
                (False, 4.0, "re", "="),
                (True, 0.25, None, None),
            ],
        )

    def test_decode_chorded_files(self):
        for mode in ("fifth", "octave", "triad"):
            with self.subTest(mode=mode):
                path = self.tmp / f"chord_{mode}.mid"
                tokens = ship.encode("launch shields")
                write_midi_chorded(tokens, path, chord_mode=mode)

                decoded = ship.decode_midi_file(path)

                self.assertEqual(decoded.chord_mode, mode)
                self.assertEqual(decoded.token_string, "do= re-")

                roundtrip = self.tmp / f"chord_{mode}_roundtrip.mid"
                write_midi(
                    decoded.tokens,
                    roundtrip,
                    velocity=90,
                    chord_mode=mode,
                    tempo_bpm=120,
                )
                self.assertEqual(path.read_bytes(), roundtrip.read_bytes())

    def test_decode_format_1_multitrack(self):
        tempo = b"\x00\xff\x51\x03\x07\xa1\x20"
        note_do = b"\x00\x90\x3c\x64" + b"\x8f\x00\x80\x3c\x00"
        track_0 = tempo + note_do + b"\x00\xff\x2f\x00"

        note_re = (
            vlq(2400)
            + b"\x90\x3e\x64"
            + b"\x8f\x00\x80\x3e\x00"
            + b"\x00\xff\x2f\x00"
        )
        data = make_smf([track_0, note_re], file_format=1)

        info = parse_midi(data)
        decoded = ship.decode_midi_info(info)

        self.assertEqual(info.format, 1)
        self.assertEqual(info.track_count, 2)
        self.assertEqual(info.end_tick, 4320)
        self.assertEqual(len(info.notes), 2)
        self.assertAlmostEqual(info.tempo_bpm, 120.0)
        self.assertEqual(decoded.token_string, "do= · re=")

    def test_decode_running_status(self):
        track = (
            b"\x00\x90\x3c\x40"      # Note On C4, velocity 64
            b"\x8f\x00\x3c\x00"      # running status: C4 velocity 0
            b"\x00\x3e\x40"          # running status: D4 note on
            b"\x8f\x00\x3e\x00"      # running status: D4 note off
            b"\x00\xff\x2f\x00"
        )
        info = parse_midi(make_smf([track]))

        self.assertIsNone(info.tempo_bpm)
        decoded = ship.decode_midi_info(info)

        self.assertEqual(decoded.token_string, "do= re=")

    def test_decoder_rejects_invalid_duration(self):
        class BadDuration:
            note = "do"
            beats = 3.0

        path = self.tmp / "bad_duration.mid"
        write_midi([BadDuration()], path)

        with self.assertRaisesRegex(ValueError, "Unsupported note duration"):
            ship.decode_midi_file(path)

    def test_decoder_rejects_out_of_range_note(self):
        class BadPitch:
            note = 61
            beats = 4.0

        path = self.tmp / "bad_pitch.mid"
        write_midi([BadPitch()], path)

        with self.assertRaisesRegex(ValueError, "outside the Solresol 2.0 range"):
            ship.decode_midi_file(path)

    def test_parser_rejects_non_smf(self):
        with self.assertRaises(MidiFormatError):
            parse_midi(b"not a midi")

    def test_cli_decode_midi_branch(self):
        path = self.tmp / "launch.mid"
        write_midi(ship.encode("launch engines"), path)
        buffer = io.StringIO()
        original_argv = sys.argv

        try:
            sys.argv = ["solresol2_ship.py", "decode-midi", str(path)]
            with redirect_stdout(buffer):
                ship.main()
        finally:
            sys.argv = original_argv

        output = buffer.getvalue()
        self.assertIn("FORMAT   : 0 | TRACKS: 1 | PPQN: 480", output)
        self.assertIn("COMMANDS : 1", output)
        self.assertIn("1. do= re=", output)
        self.assertIn("LAUNCH ENGINES", output)


if __name__ == "__main__":
    unittest.main()
