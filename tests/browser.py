"""Launch a disposable server for the two Playwright suites. No persistent demo data."""
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run  # noqa: E402


def main():
    for key in list(os.environ):
        if key.startswith("INTEROPX_") or key == "OPENAI_API_KEY":
            del os.environ[key]
    with tempfile.TemporaryDirectory() as folder:
        with run.server(Path(folder) / "test.sqlite3", port=0) as app:
            worker = threading.Thread(target=app.serve_forever, daemon=True)
            worker.start()
            try:
                env = {**os.environ, "PORT": str(app.server_port)}
                for suite in ("journey.cjs", "workspace.cjs"):
                    subprocess.run(["node", str(ROOT / "tests" / suite)], cwd=ROOT, env=env,
                                   timeout=180, check=True)
            finally:
                app.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
