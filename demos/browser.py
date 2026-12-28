"""Record the browser demos: use the running application, take a picture after each step, and join them."""

import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

HUB = "http://127.0.0.1:8000"
FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"
SIZE = {"width": 960, "height": 600}
CAPTION = """(text) => {
  let bar = document.getElementById('demo-caption');
  if (!bar) {
    bar = document.createElement('div'); bar.id = 'demo-caption'; document.documentElement.append(bar);
    bar.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:99999;padding:14px 22px;' +
      'background:#1f3440;color:#fff;border-top:4px solid #ebcb7c;font:600 21px/1.3 system-ui,sans-serif';
  }
  bar.textContent = text;
}"""
# Larger text, so the recordings can be read on a phone.
LARGER = """:root{--jp-code-font-size:16px!important;--jp-content-font-size1:17px!important;
--jp-ui-font-size1:14px!important} .jp-NotebookPanel-notebook{padding-bottom:90px!important}"""


class Film:
    """Pictures with the time each one stays on screen."""

    def __init__(self, page: Page, folder: Path):
        self.page, self.folder, self.shots, self.text = page, folder, [], ""

    def say(self, text: str, seconds: float = 2.5):
        self.text = text
        self.hold(seconds)

    def hold(self, seconds: float):
        self.page.evaluate(CAPTION, self.text)
        path = self.folder / f"{len(self.shots):04}.png"
        self.page.screenshot(path=path)
        self.shots.append((path, seconds))

    def click(self, target, seconds: float = 0.8):
        """Outline what is about to be clicked, so people can follow without a pointer."""
        found = self.page.locator(target).first
        found.evaluate("e => { e.style.outline = '4px solid #ebcb7c'; e.style.outlineOffset = '2px' }")
        self.hold(seconds)
        found.evaluate("e => { e.style.outline = '' }")
        found.click()

    def save(self, target: Path):
        listing = self.folder / "shots.txt"
        lines = [f"file '{path.as_posix()}'\nduration {seconds}" for path, seconds in self.shots]
        listing.write_text("\n".join([*lines, f"file '{self.shots[-1][0].as_posix()}'"]))
        colors = "split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];[b][p]paletteuse=dither=none"
        command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing)]
        subprocess.run([*command, "-vf", colors, "-fps_mode", "vfr", str(target)], check=True)


def sign_in(film: Film, user: str, team: str, quick: bool = False):
    page = film.page
    page.goto(f"{HUB}/hub/login")
    if not quick:
        film.say("People sign in with their company account")
        film.click("a.btn-jupyter, .service-login a")
    else:
        page.click("a.btn-jupyter, .service-login a")
    page.wait_for_selector("h1:has-text('Sign in as')")
    if not quick:
        film.say("This copy has made-up users. Cam is on two teams.")
        film.click(f"a:text-is('{user}')")
    else:
        page.click(f"a:text-is('{user}')")
    page.wait_for_url(f"{HUB}/hub/**")
    page.goto(f"{HUB}/hub/spawn/{user}")
    page.check(f'input[value="{team}"]')
    if not quick:
        film.say("Each session belongs to one team, so data never mixes", 3)
        film.click("[type=submit]")
    else:
        page.click("[type=submit]")
    page.wait_for_url(f"**/user/{user}/lab**", timeout=120_000)
    page.wait_for_selector("#jp-main-dock-panel", timeout=120_000)


def open_notebook(film: Film, user: str, path: str):
    page = film.page
    page.goto(f"{HUB}/user/{user}/lab/tree/{path}?reset")  # closes notebooks left open earlier
    page.locator(".jp-Cell").first.wait_for(timeout=120_000)
    page.add_style_tag(content=LARGER)
    page.wait_for_selector("text=/\\| Idle/", timeout=120_000)
    # Jupyter asks every new person about its news.
    if (question := page.locator("button:text-is('No')")).count():
        question.first.click()
    if page.locator(".jp-FileBrowser:visible").count():
        page.keyboard.press("ControlOrMeta+b")
    page.wait_for_timeout(1000)


def run_cell(film: Film, text: str, caption: str, seconds: float = 3, expect: str = "", wait: float = 60):
    """Run the code cell that contains some text, and check what it prints."""
    page = film.page
    cell = page.locator(".jp-CodeCell", has_text=text).first
    cell.scroll_into_view_if_needed()
    cell.locator(".cm-content").click()
    cell.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(300)
    film.say(caption, 1.6)
    page.keyboard.press("ControlOrMeta+Enter")
    done = cell.locator(".jp-InputPrompt", has_text="[")
    page.wait_for_function("e => /\\[\\d+\\]/.test(e.textContent)", arg=done.element_handle(), timeout=wait * 1000)
    if expect:
        cell.locator(".jp-OutputArea", has_text=expect).first.wait_for(timeout=10_000)
    cell.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(400)
    film.hold(seconds)


def type_cell(film: Film, code: str):
    """Add a cell at the end of the notebook and type in it."""
    page = film.page
    page.locator(".jp-Notebook-footer").click()
    page.wait_for_timeout(300)
    cell = page.locator(".jp-CodeCell").last
    cell.evaluate("e => e.scrollIntoView({block: 'center'})")
    cell.locator(".cm-content").click()
    for part in range(0, len(code), 6):
        page.keyboard.insert_text(code[part : part + 6])
        film.hold(0.12)
    if cell.locator(".cm-content").inner_text().split() != code.split():
        raise RuntimeError("The code wasn't typed as expected.")
    film.hold(0.8)


# --- The recordings ---------------------------------------------------------


def sign_in_and_choose(film: Film):
    sign_in(film, "cam", FRAUD)
    open_notebook(film, "cam", "home/getting-started.ipynb")
    film.say("JupyterLab opens with the tools and data already set up", 3)
    run_cell(film, "libraries()", "Cam sees only the fraud team's libraries here", 4, "fraud")


def use_data(film: Film):
    sign_in(film, "ana", FRAUD, quick=True)
    open_notebook(film, "ana", "home/getting-started.ipynb")
    run_cell(film, "from statsforge_sas import", "Libraries work like LIBNAME in SAS", 2, "warehouse")
    run_cell(film, "files = lib(", "Open a folder of SAS files by name", 2, "alerts")
    run_cell(film, "dataset.read()", "Read a SAS file, without SAS", 3.5, "AMOUNT")
    run_cell(film, "list(warehouse)", "Database tables work the same way", 2, "alerts")
    run_cell(film, "rows = table.read()", "No database password is needed", 3.5, "opened")
    run_cell(film, "duckdb.sql", "Use SQL on data you've already read", 3, "latest")
    run_cell(film, "Rows saved", "Save the result for the team", 4, "Rows saved: 1")


def read_only(film: Film):
    sign_in(film, "fay", FRAUD, quick=True)
    open_notebook(film, "fay", "home/getting-started.ipynb")
    run_cell(film, "from statsforge_sas import", "Fay is on the same team, but can only read", 2.5, "warehouse")
    run_cell(film, "list(warehouse)", "She can see the team's tables", 2, "alerts")
    run_cell(film, "rows = table.read()", "She can open the team's tables", 3, "opened")
    run_cell(film, "duckdb.sql", "She can analyze them", 2.5, "latest")
    run_cell(film, "Rows saved", "Saving is refused, whatever code she writes", 5, "Not saved")


def add_packages(film: Film):
    sign_in(film, "ben", CREDIT, quick=True)
    open_notebook(film, "ben", "home/getting-started.ipynb")
    film.text = "Need a package that isn't in the pack? Make a project."
    type_cell(film, 'from statsforge_sas import new_project\n\nfolder = new_project("trends", pypi=["cowsay"])')
    page = film.page
    cell = page.locator(".jp-CodeCell").last
    page.keyboard.press("ControlOrMeta+Enter")
    page.wait_for_timeout(1500)
    film.say("Pixi installs it from your team's sources (shortened here)", 2.5)
    page.wait_for_function(
        "e => /\\[\\d+\\]/.test(e.textContent)", arg=cell.locator(".jp-InputPrompt").element_handle(), timeout=300_000
    )
    cell.locator(".jp-OutputArea", has_text="trends").first.wait_for(timeout=10_000)
    cell.evaluate("e => e.scrollIntoView({block: 'center'})")
    film.say("The project has its own packages, and the pack is unchanged", 3)
    open_notebook(film, "ben", "home/projects/trends/start.ipynb")
    film.text = "Its notebook runs inside the project"
    type_cell(film, 'import cowsay\n\ncowsay.cow("Hello from my own package")')
    page.keyboard.press("ControlOrMeta+Enter")
    page.locator(".jp-OutputArea", has_text="^__^").first.wait_for(timeout=120_000)
    page.locator(".jp-CodeCell").last.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(400)
    film.hold(4)


RECORDINGS = {
    "sign-in": sign_in_and_choose,
    "use-data": use_data,
    "read-only": read_only,
    "add-packages": add_packages,
}


@contextmanager
def chrome(program: str, sandbox: bool):
    with sync_playwright() as tools:
        browser = tools.chromium.launch(executable_path=program, chromium_sandbox=sandbox)
        yield browser
        browser.close()


def record(name: str, target: Path, program: str, sandbox: bool = True):
    with chrome(program, sandbox) as browser, tempfile.TemporaryDirectory() as folder:
        page = browser.new_context(viewport=SIZE, color_scheme="light").new_page()
        film = Film(page, Path(folder))
        try:
            RECORDINGS[name](film)
        except Exception:
            page.screenshot(path=target.with_name(f"{name}-failed.png"))
            raise
        film.save(target)
