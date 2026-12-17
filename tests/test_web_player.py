"""HTTP API tests for the Solresol 2.0 browser player."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import web_player  # noqa: E402


class TestWebPlayerApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = web_player.create_server(
            "127.0.0.1",
            0,
            quiet=True,
        )
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(
            target=cls.server.serve_forever,
            daemon=True,
        )
        cls.thread.start()
        cls.demo_bytes = (ROOT / "solresol_ship_demo.mid").read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, method, path, data=None, headers=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers=headers or {},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def post_json(self, path, payload):
        return self.request(
            "POST",
            path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

    # -- static / metadata ------------------------------------------------

    def test_index_html_is_served(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn(b"Solresol", body)

    def test_health_endpoint(self):
        status, _headers, body = self.request("GET", "/api/health")
        payload = json.loads(body)

        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["name"], "Solresol 2.0")

    def test_metadata_has_all_symbols_and_demo(self):
        status, _headers, body = self.request("GET", "/api/metadata")
        payload = json.loads(body)

        self.assertEqual(status, 200)
        self.assertEqual(len(payload["lexicon"]), 35)
        self.assertEqual(len(payload["durations"]), 5)
        self.assertEqual(len(payload["notes"]), 7)
        self.assertEqual(payload["chordModes"], ["none", "fifth", "octave", "triad"])
        self.assertEqual(len(payload["demo"]["tokens"]), 18)
        self.assertEqual(len(payload["demo"]["commands"]), 6)
        self.assertIn("chordOffsets", payload)
        self.assertEqual(payload["chordOffsets"]["triad"], [0, 4, 7])

    # -- MIDI import ------------------------------------------------------

    def test_decode_demo_midi(self):
        status, _headers, body = self.request(
            "POST",
            "/api/decode-midi",
            data=self.demo_bytes,
            headers={"Content-Type": "application/octet-stream"},
        )
        payload = json.loads(body)

        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["info"]["noteCount"], 13)
        self.assertEqual(payload["info"]["restCount"], 5)
        self.assertEqual(payload["info"]["ppqn"], 480)
        self.assertEqual(payload["info"]["trackCount"], 1)
        self.assertEqual(payload["info"]["durationSeconds"], 25.0)
        self.assertEqual(len(payload["tokens"]), 18)
        self.assertEqual(len(payload["commands"]), 6)
        self.assertEqual(payload["commands"][0]["english"], "LAUNCH ENGINES")
        self.assertEqual(payload["commands"][2]["tokenString"], "re- mi= fa=")
        self.assertEqual(payload["chordMode"], "none")

    def test_decode_rejects_broken_midi(self):
        status, _headers, body = self.request(
            "POST",
            "/api/decode-midi",
            data=b"not a midi file",
            headers={"Content-Type": "application/octet-stream"},
        )
        payload = json.loads(body)

        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])
        self.assertIn("error", payload)

    # -- MIDI export ------------------------------------------------------

    def test_export_roundtrip_matches_demo_bytes(self):
        decode_status, _headers, decoded_body = self.request(
            "POST",
            "/api/decode-midi",
            data=self.demo_bytes,
            headers={"Content-Type": "application/octet-stream"},
        )
        self.assertEqual(decode_status, 200)
        decoded = json.loads(decoded_body)

        status, headers, body = self.post_json(
            "/api/export-midi",
            {
                "tokens": decoded["tokens"],
                "tempoBpm": 120,
                "chordMode": "none",
            },
        )

        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "audio/midi")
        self.assertEqual(body, self.demo_bytes)

    def test_export_chorded_sequence(self):
        status, _headers, body = self.post_json(
            "/api/export-midi",
            {
                "tokens": [
                    {"note": "do", "dur": "="},
                    {"note": "re", "dur": "-"},
                ],
                "tempoBpm": 100,
                "chordMode": "triad",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"MThd"))
        self.assertEqual(int.from_bytes(body[12:14], "big"), 480)

    def test_export_rejects_unknown_chord_mode(self):
        status, _headers, body = self.post_json(
            "/api/export-midi",
            {
                "tokens": [{"note": "do", "dur": "="}],
                "tempoBpm": 120,
                "chordMode": "mixed",
            },
        )
        payload = json.loads(body)

        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])
        self.assertIn("chord mode", payload["error"])

    def test_export_rejects_empty_sequence(self):
        status, _headers, body = self.post_json(
            "/api/export-midi",
            {"tokens": [], "tempoBpm": 120, "chordMode": "none"},
        )
        payload = json.loads(body)

        self.assertEqual(status, 400)
        self.assertIn("empty", payload["error"].lower())

    def test_export_rejects_unknown_symbol(self):
        status, _headers, body = self.post_json(
            "/api/export-midi",
            {
                "tokens": [{"note": "do", "dur": "?"}],
                "tempoBpm": 120,
                "chordMode": "none",
            },
        )
        payload = json.loads(body)

        self.assertEqual(status, 400)
        self.assertIn("not a Solresol symbol", payload["error"])

    def test_unknown_api_route_returns_json_404(self):
        status, headers, body = self.request("GET", "/api/nope")
        self.assertEqual(status, 404)
        self.assertIn("application/json", headers["Content-Type"])
        self.assertFalse(json.loads(body)["ok"])


class TestWebPlayerCli(unittest.TestCase):
    def test_local_and_paas_host_port_defaults(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(web_player, "serve", return_value=0) as serve:
                self.assertEqual(web_player.main([]), 0)
                serve.assert_called_once_with(
                    "127.0.0.1",
                    8000,
                    open_browser=False,
                )

        with mock.patch.dict(os.environ, {"PORT": "10000"}, clear=True):
            with mock.patch.object(web_player, "serve", return_value=0) as serve:
                self.assertEqual(web_player.main([]), 0)
                serve.assert_called_once_with(
                    "0.0.0.0",
                    10000,
                    open_browser=False,
                )


if __name__ == "__main__":
    unittest.main()
