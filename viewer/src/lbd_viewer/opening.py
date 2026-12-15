"""How LBD Viewer's pages are shown on this computer (plan 40): three ways, set in one place.

    "window"          LBD's own window: the system's web engine (WebView2 on Windows, WebKit on
                      macOS, WebKitGTK on Linux) shows the page in a window with LBD's name and
                      icon, no address bar, no tabs. Nothing of a browser is carried in LBD.
    "browser-window"  a Chrome, Edge, Chromium or Brave "app" window (`--app=URL`).
    "tab"             a tab of the default browser, as LBD always did.

If the way chosen isn't possible here, the next one is used, in this order, and the reason is
said once in words (`Choice.note`). What this computer has is looked up by `available()`; the rule
itself (`choose`) is pure, so tests give it any computer.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

WAYS = ("window", "browser-window", "tab")
DEFAULT = "window"

NAMES = {
    "window": "LBD's own window",
    "browser-window": "a Chrome or Edge window",
    "tab": "a browser tab",
}

# The Chrome-like browsers that open a page as an app window with --app=URL, in the order tried.
# Windows: the names in the registry's "App Paths"; macOS: the apps; Linux: the commands.
WINDOWS_BROWSERS = ("msedge.exe", "chrome.exe", "brave.exe")
MAC_BROWSERS = ("Google Chrome.app", "Microsoft Edge.app", "Chromium.app", "Brave Browser.app")
LINUX_BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                  "microsoft-edge", "microsoft-edge-stable", "brave-browser")

# The WebView2 runtime registers itself here (Microsoft's documented check: a version "pv" other
# than empty or 0.0.0.0). Windows 11 always has it; Windows 10 gets it with Edge's updates.
WEBVIEW2_KEY = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


@dataclass(frozen=True)
class Choice:
    way: str                 # one of WAYS
    browser: Optional[str]   # for "browser-window": the browser program (or .app) to start
    note: Optional[str]      # why this isn't the way asked for; None when it is


def choose(wanted: str, window_problem: Optional[str], browser: Optional[str]) -> Choice:
    """The way to use when `wanted` was asked for. `window_problem` is why LBD's own window can't
    be shown here (None: it can), `browser` the Chrome-like browser found (None: none)."""
    if wanted not in WAYS:
        raise ValueError(f"unknown way to open LBD Viewer {wanted!r}; one of {', '.join(WAYS)}")
    if wanted == "window" and window_problem is None:
        return Choice("window", None, None)
    if wanted in ("window", "browser-window") and browser is not None:
        note = None if wanted == "browser-window" else f"LBD's own window can't be shown: {window_problem}. LBD opens in a Chrome or Edge window instead."
        return Choice("browser-window", browser, note)
    if wanted == "tab":
        return Choice("tab", None, None)
    if wanted == "window":
        note = (f"LBD's own window can't be shown: {window_problem}, and no Chrome or Edge is installed. "
                "LBD opens in a browser tab instead.")
    else:
        note = "No Chrome, Edge, Chromium or Brave was found on this computer. LBD opens in a browser tab instead."
    return Choice("tab", None, note)


# -- what this computer has

def window_problem(platform: str = sys.platform) -> Optional[str]:
    """Why LBD's own window can't be shown on this computer, in words; None when it can."""
    try:
        import webview  # noqa: F401 - pywebview, which talks to the system's web engine
    except ImportError as e:
        return f"the part of LBD that makes windows is missing ({e})"
    if platform == "win32":
        return None if _webview2_version() else (
            "Microsoft's WebView2 runtime isn't installed (it comes with Windows 11 and with Edge's updates; "
            "Microsoft offers it as \"WebView2 Runtime\")")
    if platform == "darwin":
        return None                                    # WebKit is part of macOS
    try:
        import gi
        for version in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", version)
                return None
            except ValueError:
                continue
        return "WebKitGTK isn't installed (Debian, Ubuntu: libwebkit2gtk-4.1-0; Fedora: webkit2gtk4.1)"
    except ImportError:
        return "GTK's Python part (PyGObject) isn't available"


def _webview2_version() -> Optional[str]:
    import winreg

    places = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node" + WEBVIEW2_KEY[len("SOFTWARE"):]),
              (winreg.HKEY_LOCAL_MACHINE, WEBVIEW2_KEY), (winreg.HKEY_CURRENT_USER, WEBVIEW2_KEY)]
    for root, key in places:
        try:
            with winreg.OpenKey(root, key) as k:
                version = str(winreg.QueryValueEx(k, "pv")[0])
        except OSError:
            continue
        if version and version != "0.0.0.0":
            return version
    return None


def find_browser(platform: str = sys.platform, which: Callable[[str], Optional[str]] = shutil.which,
                 app_paths: Optional[Callable[[str], Optional[str]]] = None,
                 app_folders: Optional[Sequence[Path]] = None) -> Optional[str]:
    """The first Chrome-like browser on this computer that opens app windows: a program, or on
    macOS an .app folder; None when there is none. The arguments let tests give any computer."""
    if platform == "win32":
        look = app_paths or _registry_app_path
        for name in WINDOWS_BROWSERS:
            found = look(name)
            if found and Path(found).is_file():
                return found
        return None
    if platform == "darwin":
        folders = app_folders if app_folders is not None else [Path("/Applications"), Path.home() / "Applications"]
        for name in MAC_BROWSERS:
            for folder in folders:
                if (Path(folder) / name).is_dir():
                    return str(Path(folder) / name)
        return None
    for name in LINUX_BROWSERS:
        found = which(name)
        if found:
            return found
    return None


def _registry_app_path(exe: str) -> Optional[str]:
    """Where Windows says a program is installed ("App Paths", as the Run box finds it)."""
    import winreg

    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, key) as k:
                return str(winreg.QueryValueEx(k, "")[0]).strip('"')
        except OSError:
            continue
    return None


def available(platform: str = sys.platform) -> Dict[str, Optional[str]]:
    """For Settings: each way and why it can't be used here (None: it can)."""
    browser = find_browser(platform)
    return {
        "window": window_problem(platform),
        "browser-window": None if browser else "no Chrome, Edge, Chromium or Brave on this computer",
        "tab": None,
    }


def pick(wanted: str, platform: str = sys.platform) -> Choice:
    """`choose` with what this computer has."""
    problem = window_problem(platform) if wanted == "window" else None
    browser = find_browser(platform) if wanted != "tab" and (wanted == "browser-window" or problem) else None
    return choose(wanted, problem, browser)


# -- opening pages the two ways that don't need LBD's own window

def browser_window_command(browser: str, url: str, platform: str = sys.platform) -> List[str]:
    """The command that opens `url` as an app window of `browser`."""
    if platform == "darwin" and browser.endswith(".app"):
        return ["open", "-n", "-a", browser, "--args", f"--app={url}"]
    return [browser, f"--app={url}"]


def open_in_browser_window(browser: str, url: str, platform: str = sys.platform) -> None:
    """Start the browser with an app window of `url`; it runs on by itself."""
    flags = 0
    if platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(browser_window_command(browser, url, platform), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
                     close_fds=True)


class Opener:
    """Shows the viewer's pages the way chosen (one per running viewer, `AppState.opener`)."""

    def __init__(self, choice: Choice, host=None, open_tab: Callable[[str], object] = None):
        import webbrowser

        self.choice, self.host = choice, host
        self.open_tab = open_tab or webbrowser.open

    @property
    def way(self) -> str:
        return self.choice.way

    def show(self, urls: Sequence[str], main_url: str, forward_only: bool = False) -> bool:
        """Open `urls`, each as a page; with none, bring LBD's window forward, or open the main
        page. `forward_only`: only bring a window forward, never open a page (files were handed
        to an open page). False when nothing could be done."""
        if not urls:
            if self.choice.way == "window" and self.host is not None and self.host.focus():
                return True
            if forward_only:
                return False      # a browser tab or a Chrome window can't be brought forward by LBD
            urls = [main_url]
        for url in urls:
            if self.choice.way == "window" and self.host is not None:
                self.host.open(url)
            elif self.choice.way == "browser-window" and self.choice.browser:
                open_in_browser_window(self.choice.browser, url)
            else:
                self.open_tab(url)
        return True
