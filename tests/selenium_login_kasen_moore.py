from __future__ import annotations

import contextlib
import os
import socket
import sys
import tempfile
import threading
import traceback
from pathlib import Path
from subprocess import DEVNULL, run

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from werkzeug.serving import WSGIRequestHandler, make_server

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extensions import db
from youface import create_app


STUDENT_NAME = "Kasen Moore"
OUTPUT_TEXT_PATH = ROOT / "kasen-moore.testoutput.txt"
OUTPUT_IMAGE_PATH = ROOT / "kasen-moore.testoutput.png"
PRIMARY_BUTTON_COLOR = "rgba(47, 111, 221, 1)"


class LocalAppServer:
    def __init__(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="selenium-login-")
        self._server = None
        self._thread = None
        self.base_url = ""
        self.app = None

    def __enter__(self) -> "LocalAppServer":
        temp_root = Path(self._tmpdir.name)
        db_path = temp_root / "selenium.db"
        session_dir = temp_root / "flask_session"
        session_dir.mkdir(parents=True, exist_ok=True)

        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
                "SESSION_FILE_DIR": str(session_dir),
                "SESSION_TYPE": "filesystem",
                "SECRET_KEY": "selenium-secret",
            }
        )

        with self.app.app_context():
            db.create_all()

        host = "127.0.0.1"
        port = _free_port()
        self._server = make_server(host, port, self.app, request_handler=QuietRequestHandler)
        self.base_url = f"http://{host}:{port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._server is not None:
            self._server.shutdown()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self.app is not None:
            with self.app.app_context():
                db.session.remove()
                db.drop_all()
        self._tmpdir.cleanup()


class LoginUiTestSuite:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.wait: WebDriverWait | None = None
        self.driver = None
        self.created_user = {
            "full_name": "Kasen Selenium",
            "username": "kasen_selenium",
            "password": "RoommateHubPass123!",
        }

    def __enter__(self) -> "LoginUiTestSuite":
        self.driver = _build_driver()
        self.wait = WebDriverWait(self.driver, 8)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.driver is not None:
            self.driver.quit()

    def run(self) -> tuple[list[str], int, int]:
        tests = [
            ("Root Redirects To Login Screen", self.test_root_redirects_to_login_screen),
            ("Login Page Title Is Roommate Hub", self.test_login_page_title_is_roommate_hub),
            ("Create Form Is Visible By Default", self.test_create_form_is_visible_by_default),
            ("Login Form Starts Hidden", self.test_login_form_starts_hidden),
            ("Login Switch Button Exists", self.test_login_switch_button_exists),
            ("Create Button Is Blue", self.test_create_button_is_blue),
            ("Password Toggle Reveals Password", self.test_password_toggle_reveals_password),
            ("Password Mismatch Shows Error", self.test_password_mismatch_shows_error),
            ("Can Switch To Login And Back", self.test_can_switch_to_login_and_back),
            ("Create Account Succeeds", self.test_create_account_succeeds),
            ("Logout Returns To Login Screen", self.test_logout_returns_to_login_screen),
            ("Login Fails With Invalid Password", self.test_login_fails_with_invalid_password),
            ("Login Succeeds With Valid Credentials", self.test_login_succeeds_with_valid_credentials),
        ]

        lines = [f"Beginning Tests - {STUDENT_NAME}", ""]
        passed = 0

        for name, test_func in tests:
            try:
                test_func()
                lines.append(f"[PASSED] - {name}")
                passed += 1
            except Exception as exc:
                lines.append(f"[FAILED] - {name}")
                lines.append(f"Reason: {exc}")
                short_trace = traceback.format_exc(limit=2).strip()
                lines.append(short_trace)

        lines.extend(
            [
                "",
                "Ending Tests:",
                f"{len(tests)} Tests Ran: {passed} Tests Passed",
            ]
        )
        return lines, len(tests), passed

    def open_login_screen(self) -> None:
        self.driver.get(f"{self.base_url}/loginscreen")
        self.wait.until(EC.presence_of_element_located((By.ID, "createForm")))

    def show_login_form(self) -> None:
        self.open_login_screen()
        self._visible(By.ID, "showLoginBtn").click()
        self.wait.until(lambda d: self._find(By.ID, "loginForm").is_displayed())

    def create_account(self) -> None:
        self.open_login_screen()
        self._fill(By.ID, "full_name", self.created_user["full_name"])
        self._fill(By.ID, "email", "kasen.selenium@example.com")
        self._fill(By.ID, "create_username", self.created_user["username"])
        self._fill(By.ID, "create_password", self.created_user["password"])
        self._fill(By.ID, "confirm_password", self.created_user["password"])
        self._visible(By.CSS_SELECTOR, "#createForm button[type='submit']").click()
        self.wait.until(EC.url_matches(f"{self.base_url}/?$"))
        self.wait.until(EC.visibility_of_element_located((By.ID, "welcome")))

    def login(self, username: str, password: str) -> None:
        self.show_login_form()
        self._fill(By.ID, "login_username", username)
        self._fill(By.ID, "login_password", password)
        self._visible(By.CSS_SELECTOR, "#loginForm button[type='submit']").click()

    def logout(self) -> None:
        self._visible(By.CSS_SELECTOR, "form[action='/logout'] button[type='submit']").click()
        self.wait.until(EC.url_contains("/loginscreen"))

    def test_root_redirects_to_login_screen(self) -> None:
        self.driver.get(f"{self.base_url}/")
        self.wait.until(EC.url_contains("/loginscreen"))
        assert self.driver.current_url.endswith("/loginscreen")

    def test_login_page_title_is_roommate_hub(self) -> None:
        self.open_login_screen()
        assert self.driver.title == "Roommate Hub"
        assert "One place for chores, spending, events, and house communication." in self.driver.page_source

    def test_create_form_is_visible_by_default(self) -> None:
        self.open_login_screen()
        assert self._find(By.ID, "createForm").is_displayed()
        assert self._find(By.ID, "showLoginRow").is_displayed()

    def test_login_form_starts_hidden(self) -> None:
        self.open_login_screen()
        assert not self._find(By.ID, "loginForm").is_displayed()

    def test_login_switch_button_exists(self) -> None:
        self.open_login_screen()
        button = self._visible(By.ID, "showLoginBtn")
        assert button.text == "Already have an account? Login"

    def test_create_button_is_blue(self) -> None:
        self.open_login_screen()
        button = self._visible(By.CSS_SELECTOR, "#createForm button[type='submit']")
        color = button.value_of_css_property("background-color")
        assert color == PRIMARY_BUTTON_COLOR, f"Expected {PRIMARY_BUTTON_COLOR}, got {color}"

    def test_password_toggle_reveals_password(self) -> None:
        self.open_login_screen()
        toggle = self._visible(By.CSS_SELECTOR, "button[data-toggle='create_password']")
        password = self._find(By.ID, "create_password")
        assert password.get_attribute("type") == "password"
        toggle.click()
        self.wait.until(lambda d: self._find(By.ID, "create_password").get_attribute("type") == "text")
        assert password.get_attribute("type") == "text"
        assert toggle.text == "Hide"

    def test_password_mismatch_shows_error(self) -> None:
        self.open_login_screen()
        self._fill(By.ID, "full_name", "Mismatch User")
        self._fill(By.ID, "create_username", "mismatch_user")
        self._fill(By.ID, "create_password", "Password123!")
        self._fill(By.ID, "confirm_password", "Different123!")
        self._visible(By.CSS_SELECTOR, "#createForm button[type='submit']").click()
        error = self._visible(By.ID, "pwError")
        assert error.text == "Passwords do not match."
        assert self.driver.current_url.endswith("/loginscreen")

    def test_can_switch_to_login_and_back(self) -> None:
        self.open_login_screen()
        self._visible(By.ID, "showLoginBtn").click()
        self.wait.until(lambda d: self._find(By.ID, "loginForm").is_displayed())
        assert self._find(By.ID, "loginForm").is_displayed()
        assert not self._find(By.ID, "createForm").is_displayed()
        self._visible(By.ID, "backToCreateBtn").click()
        self.wait.until(lambda d: self._find(By.ID, "createForm").is_displayed())
        assert self._find(By.ID, "createForm").is_displayed()

    def test_create_account_succeeds(self) -> None:
        self.create_account()
        welcome = self._visible(By.ID, "welcome")
        assert self.created_user["full_name"] in welcome.text
        assert "You are not in a household yet." in self.driver.page_source

    def test_logout_returns_to_login_screen(self) -> None:
        self.logout()
        assert self.driver.current_url.endswith("/loginscreen")
        assert self._find(By.ID, "createForm").is_displayed()

    def test_login_fails_with_invalid_password(self) -> None:
        self.login(self.created_user["username"], "definitely-wrong")
        alert = self._visible(By.CSS_SELECTOR, ".alert")
        assert "Invalid username or password." in alert.text
        assert self.driver.current_url.endswith("/loginscreen")

    def test_login_succeeds_with_valid_credentials(self) -> None:
        self.login(self.created_user["username"], self.created_user["password"])
        welcome = self._visible(By.ID, "welcome")
        assert self.created_user["full_name"] in welcome.text
        assert self.driver.current_url == f"{self.base_url}/"

    def _find(self, by: str, value: str):
        return self.driver.find_element(by, value)

    def _visible(self, by: str, value: str):
        return self.wait.until(EC.visibility_of_element_located((by, value)))

    def _fill(self, by: str, value: str, text: str) -> None:
        field = self._visible(by, value)
        field.clear()
        field.send_keys(text)


def _free_port() -> int:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return sock.getsockname()[1]


class QuietRequestHandler(WSGIRequestHandler):
    def log(self, type, message, *args) -> None:
        return None


def _build_driver() -> webdriver.Chrome:
    options = Options()
    options.page_load_strategy = "eager"
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1800")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(10)
    return driver


def _write_report(lines: list[str]) -> None:
    report_text = "\n".join(lines) + "\n"
    OUTPUT_TEXT_PATH.write_text(report_text, encoding="utf-8")


def _create_png_snapshot() -> bool:
    if os.getenv("GITHUB_ACTIONS") == "true":
        return False

    try:
        run(
            [
                "qlmanage",
                "-t",
                "-s",
                "1800",
                "-o",
                str(ROOT),
                str(OUTPUT_TEXT_PATH),
            ],
            check=True,
            stdout=DEVNULL,
            stderr=DEVNULL,
        )
    except Exception:
        return False

    quicklook_png = ROOT / f"{OUTPUT_TEXT_PATH.name}.png"
    if not quicklook_png.exists():
        return False

    if OUTPUT_IMAGE_PATH.exists():
        OUTPUT_IMAGE_PATH.unlink()
    quicklook_png.rename(OUTPUT_IMAGE_PATH)
    return True


def main() -> int:
    with LocalAppServer() as server:
        with LoginUiTestSuite(server.base_url) as suite:
            lines, total, passed = suite.run()

    _write_report(lines)
    snapshot_created = _create_png_snapshot()

    for line in lines:
        print(line)

    print("")
    print(f"Saved text output to: {OUTPUT_TEXT_PATH}")
    if snapshot_created:
        print(f"Saved PNG snapshot to: {OUTPUT_IMAGE_PATH}")
    else:
        print("PNG snapshot was not created automatically. Use the text output file to capture a screenshot manually.")

    return 0 if total == passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
