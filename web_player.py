#!/usr/bin/env python3
"""Solresol 2.0 browser player.

A zero-dependency local web server for the Solresol 2.0 prototype:

* serves the static web player from ``web/``;
* exposes the lexicon and demo sequence as JSON;
* decodes uploaded Standard MIDI Files;
* renders the current browser sequence back into a downloadable ``.mid``.

Run with::

    python web_player.py

and open http://127.0.0.1:8000/ .  The server binds to localhost by default.
"""

from __future__ import annotations

import argparse
import functools
import json
import math
import os
import sys
import traceback
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import solresol2_ship as ship
from solresol2_midi import (
    CHORD_MODES,
    CHORD_OFFSETS,
    DEFAULT_TEMPO_BPM,
    NOTE_MIDI,
    TICKS_PER_QUARTER,
    midi_bytes,
    parse_midi,
)

APP_NAME = "Solresol 2.0"
APP_VERSION = "web-1.0"
WEB_DIR = Path(__file__).resolve().parent / "web"

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_JSON_BYTES = 256 * 1024
MAX_SEQUENCE_TOKENS = 5000
TEMPO_RANGE = (20, 400)


class ApiError(Exception):
    """An expected API-level failure with an HTTP status code."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------------------
# JSON payload builders
# ---------------------------------------------------------------------------

def _token_payload(token: Any) -> Dict[str, Any]:
    """Serialize one Solresol Token or Rest for the browser."""
    if getattr(token, "is_rest", False):
        return {
            "isRest": True,
            "raw": "·",
            "meaning": "PAUSE",
            "durName": "rest",
            "beats": float(token.beats),
        }

    return {
        "isRest": False,
        "raw": token.raw,
        "note": token.note,
        "dur": token.dur,
        "durName": token.dur_name,
        "meaning": token.meaning,
        "beats": float(token.beats),
        "midi": NOTE_MIDI[token.note],
    }


def _command_payload(phrase: List[ship.Token]) -> Dict[str, Any]:
    return {
        "tokens": [_token_payload(token) for token in phrase],
        "tokenString": ship.format_token_string(phrase),
        "words": [token.meaning for token in phrase],
        "english": " ".join(token.meaning for token in phrase),
    }


def metadata_payload() -> Dict[str, Any]:
    """Everything the browser needs to paint the UI without hard-coding it."""
    durations = [
        {
            "marker": marker,
            "name": name,
            "beats": beats,
            "ticks": int(round(beats * TICKS_PER_QUARTER)),
        }
        for marker, (name, beats, _tap, _ascii_note) in ship.DURATIONS.items()
    ]

    notes = [
        {"name": name, "midi": NOTE_MIDI[name]}
        for name in ship.NOTES
    ]

    lexicon = []
    for note in ship.NOTES:
        for marker in ship.DURATIONS:
            meaning = ship.LEXICON[(note, marker)]
            token = ship.Token(note, marker, meaning, f"{note}{marker}")
            lexicon.append(_token_payload(token))

    demo_commands = [
        _command_payload(ship.encode(phrase))
        for phrase in ship.DEMO_PHRASES
    ]

    return {
        "ok": True,
        "app": {"name": APP_NAME, "version": APP_VERSION},
        "notes": notes,
        "durations": durations,
        "lexicon": lexicon,
        "chordModes": list(CHORD_MODES),
        "chordOffsets": {
            mode: list(offsets)
            for mode, offsets in CHORD_OFFSETS.items()
        },
        "defaultTempoBpm": DEFAULT_TEMPO_BPM,
        "tempoRange": list(TEMPO_RANGE),
        "maxUploadBytes": MAX_UPLOAD_BYTES,
        "restBeats": ship.DEMO_REST_BEATS,
        "demo": {
            "phrases": list(ship.DEMO_PHRASES),
            "tokens": [_token_payload(token) for token in ship.demo_tokens()],
            "commands": demo_commands,
        },
    }


def decode_upload_payload(data: bytes) -> Dict[str, Any]:
    """Decode raw Standard MIDI File bytes into browser-friendly JSON."""
    if not data:
        raise ApiError("The uploaded MIDI file is empty", 400)

    info = parse_midi(data)
    decoded = ship.decode_midi_info(info)

    rest_count = sum(
        1 for token in decoded.tokens
        if getattr(token, "is_rest", False)
    )
    tempo_bpm = info.tempo_bpm
    effective_tempo = tempo_bpm if tempo_bpm is not None else DEFAULT_TEMPO_BPM
    duration_seconds = (
        (info.end_tick / info.ppqn) * (60.0 / effective_tempo)
        if info.ppqn
        else 0.0
    )

    return {
        "ok": True,
        "tokens": [_token_payload(token) for token in decoded.tokens],
        "commands": [
            _command_payload(phrase)
            for phrase in decoded.phrases
        ],
        "tokenString": decoded.token_string,
        "chordMode": decoded.chord_mode,
        "info": {
            "format": info.format,
            "trackCount": info.track_count,
            "ppqn": info.ppqn,
            "tempoBpm": tempo_bpm,
            "endTick": info.end_tick,
            "noteCount": len(info.notes),
            "restCount": rest_count,
            "durationSeconds": duration_seconds,
        },
    }


def export_payload(payload: Dict[str, Any]) -> bytes:
    """Validate a browser sequence and render it back to MIDI bytes."""
    raw_tokens = payload.get("tokens")
    if not isinstance(raw_tokens, list) or not raw_tokens:
        raise ApiError("The sequence is empty", 400)
    if len(raw_tokens) > MAX_SEQUENCE_TOKENS:
        raise ApiError(
            f"The sequence may contain at most {MAX_SEQUENCE_TOKENS} tokens",
            400,
        )

    tokens = []
    for index, entry in enumerate(raw_tokens, start=1):
        if not isinstance(entry, dict):
            raise ApiError(f"Token #{index} must be an object", 400)

        if entry.get("isRest"):
            beats = entry.get("beats", 1.0)
            if (
                isinstance(beats, bool)
                or not isinstance(beats, (int, float))
                or not math.isfinite(float(beats))
                or float(beats) <= 0
            ):
                raise ApiError(
                    f"Rest #{index} has an invalid beat duration",
                    400,
                )
            tokens.append(ship.Rest(beats=float(beats)))
            continue

        note = entry.get("note")
        dur = entry.get("dur")
        if not isinstance(note, str) or not isinstance(dur, str):
            raise ApiError(
                f"Token #{index} must contain note and dur",
                400,
            )
        if (note, dur) not in ship.LEXICON:
            raise ApiError(
                f"Token #{index} ({note!r}, {dur!r}) is not a Solresol symbol",
                400,
            )
        tokens.append(
            ship.Token(
                note,
                dur,
                ship.LEXICON[(note, dur)],
                f"{note}{dur}",
            )
        )

    chord_mode = payload.get("chordMode", "none")
    if chord_mode not in CHORD_MODES:
        raise ApiError(
            f"Unknown chord mode {chord_mode!r}; expected one of "
            f"{', '.join(CHORD_MODES)}",
            400,
        )

    tempo_bpm = payload.get("tempoBpm", DEFAULT_TEMPO_BPM)
    if (
        isinstance(tempo_bpm, bool)
        or not isinstance(tempo_bpm, (int, float))
        or not math.isfinite(float(tempo_bpm))
    ):
        raise ApiError("tempoBpm must be a number", 400)
    if not TEMPO_RANGE[0] <= float(tempo_bpm) <= TEMPO_RANGE[1]:
        raise ApiError(
            f"tempoBpm must be between {TEMPO_RANGE[0]} and {TEMPO_RANGE[1]}",
            400,
        )

    return midi_bytes(
        tokens,
        tempo_bpm=float(tempo_bpm),
        chord_mode=chord_mode,
    )


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class PlayerHandler(SimpleHTTPRequestHandler):
    """Static web server plus the small JSON/MIDI API."""

    server_version = "SolresolPlayer/" + APP_VERSION

    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml",
        ".mid": "audio/midi",
        ".midi": "audio/midi",
    }

    def end_headers(self) -> None:
        # The player is local and files change during development.
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, fmt: str, *args: Any) -> None:
        if getattr(self.server, "quiet", False):
            return
        super().log_message(fmt, *args)

    # -- response helpers -------------------------------------------------

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        filename: Optional[str] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if filename:
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{filename}"',
            )
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"ok": False, "error": message})

    def _read_body(self, limit: int) -> bytes:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ApiError("Missing Content-Length header", 411)
        try:
            length = int(raw_length)
        except ValueError:
            raise ApiError("Invalid Content-Length header", 400) from None
        if length < 0:
            raise ApiError("Invalid Content-Length header", 400)
        if length > limit:
            raise ApiError(
                f"Request body is too large (limit {limit} bytes)",
                413,
            )
        body = self.rfile.read(length)
        if len(body) != length:
            raise ApiError("Incomplete request body", 400)
        return body

    def _read_json(self) -> Dict[str, Any]:
        body = self._read_body(MAX_JSON_BYTES)
        if not body:
            raise ApiError("Request body is empty", 400)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError("Request body is not valid JSON", 400) from None
        if not isinstance(payload, dict):
            raise ApiError("Request JSON must be an object", 400)
        return payload

    # -- routes -----------------------------------------------------------

    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path == "/api/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "name": APP_NAME,
                    "version": APP_VERSION,
                },
            )
            return

        if path == "/api/metadata":
            self._send_json(200, metadata_payload())
            return

        if path.startswith("/api/"):
            self._send_error_json(404, "Unknown API endpoint")
            return

        super().do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path

        try:
            if path == "/api/decode-midi":
                body = self._read_body(MAX_UPLOAD_BYTES)
                self._send_json(200, decode_upload_payload(body))
                return

            if path == "/api/export-midi":
                payload = self._read_json()
                midi = export_payload(payload)
                self._send_bytes(
                    200,
                    midi,
                    "audio/midi",
                    "solresol_sequence.mid",
                )
                return

            if path.startswith("/api/"):
                self._send_error_json(404, "Unknown API endpoint")
                return

            self._send_error_json(404, "Not found")
        except ApiError as exc:
            self._send_error_json(exc.status, str(exc))
        except (TypeError, ValueError) as exc:
            self._send_error_json(400, str(exc))
        except Exception:
            traceback.print_exc()
            self._send_error_json(500, "Internal server error")


# ---------------------------------------------------------------------------
# Server entry point
# ---------------------------------------------------------------------------

def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    quiet: bool = False,
) -> ThreadingHTTPServer:
    """Create a threaded server suitable for running or testing."""
    handler = functools.partial(PlayerHandler, directory=str(WEB_DIR))
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    server.quiet = quiet
    return server


def serve(host: str, port: int, open_browser: bool = False) -> int:
    try:
        server = create_server(host, port)
    except OSError as exc:
        print(
            f"Could not start the server on {host}:{port}: {exc}",
            file=sys.stderr,
        )
        print("Try another port, for example: python web_player.py --port 8001",
              file=sys.stderr)
        return 1

    actual_port = server.server_address[1]
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{display_host}:{actual_port}/"

    print()
    print("  Solresol 2.0 - browser player")
    print(f"  URL: {url}")
    print("  Press Ctrl+C to stop the server.")
    print()

    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-dependency Solresol 2.0 browser player",
    )

    # PaaS providers (Render, Railway, etc.) inject PORT and expect a
    # process that binds every interface.  Locally, stay on localhost.
    port_text = os.environ.get("PORT")
    environment_port = None
    if port_text:
        try:
            environment_port = int(port_text)
        except ValueError:
            parser.error("PORT environment variable must be an integer")

    default_port = environment_port if environment_port is not None else 8000
    default_host = os.environ.get("HOST") or (
        "0.0.0.0" if environment_port is not None else "127.0.0.1"
    )

    parser.add_argument(
        "--host",
        default=default_host,
        help=(
            "interface to bind (default: 127.0.0.1 locally, or 0.0.0.0 "
            "when the PORT environment variable is set)"
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=default_port,
        help="port to listen on (default: 8000, or PORT from the environment)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="open the player in the default browser",
    )
    args = parser.parse_args(argv)
    return serve(args.host, args.port, open_browser=args.open)


if __name__ == "__main__":
    raise SystemExit(main())
