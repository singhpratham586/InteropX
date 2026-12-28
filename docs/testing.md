# Verification

Python 3.11 or newer suffices for application and backend tests. The frontend tests also use Node.js 22.16 and Playwright with Chromium. The test runner starts a loopback server on a free port in demo mode with a temporary SQLite file. Its storage disappears when the run finishes.

```sh
python -B -m unittest discover -s tests
python -B -m benchmarks.run
node tests/precision.cjs
npm install --no-save --no-package-lock playwright@1.62.1
npx playwright install chromium
python -B tests/browser.py
```

For an existing browser, set `PW_BROWSER` to the Chrome or Chromium executable and skip the browser download. If using an existing Playwright installation, set `NODE_PATH` to the directory containing that package and skip the npm install. Browser installation is only required for automated browser tests.

The desktop suite covers the pointer, motion setting, keyboard navigation, demo verification and both integration releases. It triggers a breaking rename, verifies a repair, runs the replacement and checks that all six replays are suppressed. The responsive suite opens each of the 13 modules at phone and tablet widths, tests onboarding, mapping edits, a CSV import and a duplicate webhook.

See [backend scenarios](server-verification.md) and [measured benchmark methodology](../benchmarks/README.md). GitHub Actions runs verification only. It has no publishing or deployment step.
