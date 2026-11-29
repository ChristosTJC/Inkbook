import base64
import io
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from browser_bridge import exchange
from inkbook import viewer
from inkbook.store import Vault


class ViewerVersionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.v = Vault(directory.name, 8765)

    def test_probe_requires_matching_vault_and_api(self):
        server = SimpleNamespace(v=self.v, server_port=self.v.port)
        response = exchange(server, {"method": "GET", "path": "/api/status", "headers": {}})
        self.assertEqual(response["status"], 200)
        status = json.loads(base64.b64decode(response["body"]))
        self.assertEqual(status["api_version"], viewer.VIEWER_API_VERSION)
        legacy = {k: v for k, v in status.items() if k != "api_version"}
        for info, expected in [(status, "ready"), (legacy, "outdated"), ({**status, "vault": "other"}, "occupied")]:
            reply = io.BytesIO(json.dumps(info).encode())
            with self.subTest(expected=expected), patch.object(viewer.local_http, "open", return_value=reply):
                self.assertEqual(viewer._viewer_state(self.v, 8765), expected)
        with patch.object(viewer.local_http, "open", side_effect=URLError(ConnectionRefusedError())):
            self.assertEqual(viewer._viewer_state(self.v, 8765), "free")

    def test_unresponsive_port_is_only_available_if_it_can_be_bound(self):
        with patch.object(viewer.local_http, "open", side_effect=TimeoutError()), \
                patch.object(viewer.socket, "socket") as socket:
            probe = socket.return_value.__enter__.return_value
            self.assertEqual(viewer._viewer_state(self.v, 8765), "free")
            probe.bind.assert_called_once_with(("127.0.0.1", 8765))
            probe.bind.side_effect = OSError("already in use")
            self.assertEqual(viewer._viewer_state(self.v, 8765), "occupied")

    def test_stale_viewer_uses_one_compatible_port_and_preserves_links(self):
        states = {8765: "outdated", 8766: "occupied"}

        def start(vault, port):
            self.assertEqual(vault.root, self.v.root)
            states[port] = "ready"
            return "ready"

        note = self.v.create("模拟电路", "滤波器", "低通", [{"text": "为什么高频会衰减？"}])
        results = self.v.search("高频")
        with patch.dict(os.environ, {"INKBOOK_PREVIEW": "auto"}), \
                patch.object(viewer, "_viewer_state", side_effect=lambda v, port: states.get(port, "free")), \
                patch.object(viewer, "_start_viewer", side_effect=start) as launch:
            result = viewer.with_viewer(self.v, results)[0]
            self.assertEqual(viewer.ensure_viewer(Vault(self.v.root, 8765)), "http://127.0.0.1:8767")
            launch.assert_called_once_with(self.v, 8767)
        self.assertEqual(self.v.port, 8767)
        expected = f"http://127.0.0.1:8767/?note={note['note_id']}#{note['added'][0]}"
        self.assertEqual(result["url"], expected)
        self.assertEqual(result["matches"][0]["url"], expected)

    def test_explicit_port_serving_another_vault_reports_conflict(self):
        with patch.object(viewer, "_viewer_state", return_value="occupied"), \
                patch.object(viewer, "_start_viewer") as launch:
            with self.assertRaisesRegex(RuntimeError, "8765"):
                viewer.ensure_viewer(self.v)
            launch.assert_not_called()
