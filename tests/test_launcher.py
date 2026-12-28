import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class DesktopLauncher(unittest.TestCase):
    def test_open_uses_the_assigned_port(self):
        entry = Path(__file__).resolve().parents[1] / "run.py"
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "db.sqlite"
            with (patch.object(sys, "argv", [str(entry), "--open", "--db", str(db), "--port", "0"]),
                  patch("http.server.ThreadingHTTPServer.serve_forever"),
                  patch("threading.Timer") as timer, patch("webbrowser.open") as browser):
                runpy.run_path(str(entry), run_name="__main__")
                self.assertTrue(db.exists())
                timer.return_value.start.assert_called_once()
                self.assertIs(timer.call_args.args[1], browser)
                self.assertRegex(timer.call_args.kwargs["args"][0], r"^http://127\.0\.0\.1:[1-9][0-9]+/$")
