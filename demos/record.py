"""Record every demo again: ``pixi run -e demos record``. See docs/demos/README.md."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import browser

ROOT = Path(__file__).parents[1]
TERMINAL = ["start", "scan", "compare"]
CHROME = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]
MAC = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# This runs inside Pixi's demos environment. Commands that start Pixi again have to leave it first.
OUTSIDE = {name: value for name, value in os.environ.items() if not name.startswith(("PIXI_", "CONDA_"))}


def find_chrome() -> str:
    found = next(filter(None, map(shutil.which, CHROME)), None) or (MAC if Path(MAC).exists() else None)
    if not found:
        sys.exit("Recording needs Google Chrome or Chromium. Install it, then try again.")
    return found


def terminal(name: str, target: Path, chrome: str, sandbox: bool):
    # VHS looks for a program called "chrome", and downloads one if it can't find it.
    with tempfile.TemporaryDirectory() as folder:
        if chrome != MAC:  # which VHS finds by itself, and which can't start from a link
            (Path(folder) / "chrome").symlink_to(chrome)
        environment = {**OUTSIDE, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}
        environment |= {"PROMPT_COMMAND": "", "BASH_SILENCE_DEPRECATION_WARNING": "1"}
        environment |= {} if sandbox else {"VHS_NO_SANDBOX": "true"}
        command = ["vhs", f"demos/terminal/{name}.tape", "--output", str(target)]
        subprocess.run(command, cwd=ROOT, env=environment, check=True, stdout=subprocess.DEVNULL)


def start_application() -> subprocess.Popen:
    log = open(ROOT / ".dev" / "recording.log", "w")
    running = subprocess.Popen(["pixi", "run", "dev"], cwd=ROOT, env=OUTSIDE, stdout=log, stderr=log)
    for _ in range(120):
        try:
            urllib.request.urlopen(f"{browser.HUB}/hub/login", timeout=2)  # noqa: S310
            return running
        except OSError:
            time.sleep(1)
    sys.exit("Statsforge didn't start. See .dev/recording.log.")


def main():
    names = [*TERMINAL, *browser.RECORDINGS]
    parser = argparse.ArgumentParser(description="Record the demos.")
    parser.add_argument("names", nargs="*", help=f"only these: {', '.join(names)}")
    parser.add_argument("--to", type=Path, default=ROOT / "docs" / "demos", help="folder for the recordings")
    parser.add_argument("--no-sandbox", action="store_true", help="for containers and CI, where Chrome's can't start")
    args = parser.parse_args()
    if unknown := set(args.names) - set(names):
        sys.exit(f"No demo called {', '.join(sorted(unknown))}. Choose from: {', '.join(names)}")
    wanted = [name for name in names if name in (args.names or names)]
    if (ROOT / ".dev").exists():
        sys.exit("Recordings start from a clean copy. Run `pixi run reset`, which deletes your local data, then retry.")

    args.to.mkdir(parents=True, exist_ok=True)
    chrome, sandbox = find_chrome(), not args.no_sandbox
    subprocess.run(["pixi", "run", "setup"], cwd=ROOT, env=OUTSIDE, check=True)
    application = None
    try:
        for name in wanted:
            print(f"Recording {name}", flush=True)
            target = args.to.resolve() / f"{name}.gif"
            if name in TERMINAL:
                terminal(name, target, chrome, sandbox)
            else:
                application = application or start_application()
                browser.record(name, target, chrome, sandbox)
            print(f"  {target.stat().st_size / 1024:,.0f} KB", flush=True)
    finally:
        if application:
            subprocess.run(["pixi", "run", "stop"], cwd=ROOT, env=OUTSIDE, stdout=subprocess.DEVNULL)
            application.wait(timeout=60)


if __name__ == "__main__":
    main()
