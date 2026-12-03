#!/usr/bin/env python3
"""貼在 codeg 視窗客戶區底欄中央的額度列。codeg 沒開就隱藏。"""

from __future__ import annotations

import ctypes
import fcntl
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GLib, Gtk, Wnck

from model import items_from_payload, worst_level
from x11win import place_bottom_center

RUNTIME = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "codeg/usage-chip"
LOCK_PATH = RUNTIME / "usage-chip.lock"
LOG_PATH = RUNTIME / "usage-chip.log"
HOMEPAGE_URL = "http://127.0.0.1:50048/api/homepage"
POLL_SECONDS = 60
FOLLOW_MS = 200

# 只跟這組 WM_CLASS。不要用螢幕座標當退路。
CODEG_INSTANCE = "codeg"
CODEG_CLASS = "Codeg"


def log(message: str) -> None:
    try:
        RUNTIME.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().isoformat(timespec="seconds")
        with LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {message}\n")
    except OSError:
        pass


def acquire_lock():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    handle = LOCK_PATH.open("a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def fetch_homepage():
    request = urllib.request.Request(HOMEPAGE_URL, method="GET", headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as response:
        payload = json.loads(response.read().decode())
    if not isinstance(payload, dict):
        raise ValueError("homepage 不是物件")
    return payload


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "ensure"
    if command not in {"ensure", "serve"}:
        print("用法：usage-chip ensure", file=sys.stderr)
        return 2
    lock = acquire_lock()
    if lock is None:
        return 0

    Gtk.init([])
    Chip(lock).run()
    return 0


class Chip:
    def __init__(self, lock):
        self._lock = lock
        self.payload = None
        self.last_error = None
        self.expanded = False
        self.items = items_from_payload(None)
        self._placed = False
        self._hidden_logged = False
        self._watched_window = None
        self._geometry_handler = None
        self._parent_xid = None
        self._xdisplay = None
        self._xlib = None

        self.win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self.win.set_title("codeg-usage-chip")
        self.win.set_decorated(False)
        self.win.set_resizable(False)
        self.win.set_keep_above(False)
        # 要收得到點擊才展得開。出現時不搶焦點；點完把焦點還給 codeg。
        self.win.set_accept_focus(True)
        self.win.set_focus_on_map(False)
        self.win.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.win.set_skip_taskbar_hint(True)
        self.win.set_skip_pager_hint(True)
        self.win.set_name("usage-chip")

        event = Gtk.EventBox()
        # 不另開子視窗。文字直接畫在被嵌進去的那一層，避免子視窗停在 1×1。
        event.set_visible_window(False)
        event.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        event.connect("button-press-event", self._on_click)
        event.get_style_context().add_class("bar")
        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.box.set_margin_start(8)
        self.box.set_margin_end(8)
        self.box.set_margin_top(1)
        self.box.set_margin_bottom(1)
        event.add(self.box)
        self.win.add(event)
        self._apply_css()
        self._rebuild()

    def run(self):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, self._quit)  # SIGTERM
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 2, self._quit)  # SIGINT
        self.refresh()
        GLib.timeout_add_seconds(POLL_SECONDS, self.refresh)
        GLib.timeout_add(FOLLOW_MS, self.follow)
        Gtk.main()

    def _quit(self):
        self._watch_geometry(None)
        Gtk.main_quit()
        return False

    def _apply_css(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(
            b"""
            #usage-chip,
            #usage-chip .bar {
              background-color: #262626;
            }
            #usage-chip label {
              font-family: sans-serif;
              font-size: 12px;
            }
            .pill { padding: 1px 6px; border-radius: 4px; }
            .level-ok { color: #f2f4f8; }
            .level-plain { color: #c5cad3; }
            .level-missing { color: #9aa3ad; }
            .level-warn { background-color: #f0b429; color: #1a1200; }
            .level-hot { background-color: #d7263d; color: #ffffff; font-weight: 700; }
            .detail { color: #d5dbe3; font-size: 12px; }
            """
        )
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def refresh(self):
        threading.Thread(target=self._fetch, daemon=True).start()
        return True

    def _fetch(self):
        try:
            payload = fetch_homepage()
            error = None
        except (OSError, urllib.error.URLError, json.JSONDecodeError, TimeoutError, ValueError) as exc:
            payload = None
            error = str(exc)
        GLib.idle_add(self._apply, payload, error)

    def _apply(self, payload, error):
        if payload is not None:
            self.payload = payload
            self.last_error = None
        else:
            self.last_error = error
            log(f"homepage: {error}")
        self.items = items_from_payload(self.payload)
        self._rebuild()
        return False

    def _rebuild(self):
        for child in self.box.get_children():
            self.box.remove(child)
        level = worst_level(self.items)
        self.win.get_style_context().remove_class("level-ok")
        self.win.get_style_context().remove_class("level-warn")
        self.win.get_style_context().remove_class("level-hot")
        self.win.get_style_context().remove_class("level-missing")
        self.win.get_style_context().add_class(f"level-{level}")
        for item in self.items:
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            label = Gtk.Label(label=item.collapsed)
            label.set_halign(Gtk.Align.START)
            label.get_style_context().add_class("pill")
            label.get_style_context().add_class(f"level-{item.level}")
            column.pack_start(label, False, False, 0)
            if self.expanded:
                detail = Gtk.Label(label=item.detail)
                detail.set_halign(Gtk.Align.START)
                detail.get_style_context().add_class("detail")
                column.pack_start(detail, False, False, 0)
            self.box.pack_start(column, False, False, 0)
        if self.expanded and self.last_error:
            note = "這次沒讀到，畫面上是上一筆" if self.payload is not None else "這次沒讀到"
            extra = Gtk.Label(label=note)
            extra.get_style_context().add_class("detail")
            self.box.pack_start(extra, False, False, 0)
        self.box.show_all()
        width, height = self._preferred()
        self.win.set_size_request(width, height)
        self.win.resize(width, height)
        self.follow()

    def _on_click(self, _widget, event):
        if getattr(event, "button", None) != 1:
            return False
        self.expanded = not self.expanded
        log("展開" if self.expanded else "收合")
        self._rebuild()
        self._refocus_codeg()
        return True

    def _refocus_codeg(self):
        if not self._parent_xid:
            return
        try:
            self._ensure_x()
            if self._xdisplay is None:
                return
            # RevertToParent = 2。CurrentTime = 0。
            self._xlib.XSetInputFocus(self._xdisplay, self._parent_xid, 2, 0)
            self._xlib.XFlush(self._xdisplay)
        except Exception as exc:
            log(f"refocus: {exc}")

    def _preferred(self):
        _minimum, natural = self.box.get_preferred_size()
        return max(natural.width, 1), max(natural.height, 1)

    def _codeg_client(self):
        screen = Wnck.Screen.get_default()
        if screen is None:
            return None
        screen.force_update()
        workspace = screen.get_active_workspace()
        found = []
        for window in screen.get_windows():
            if (window.get_name() or "").casefold() in {"設定", "设置", "settings"}:
                continue
            if window.get_class_instance_name() != CODEG_INSTANCE:
                continue
            if window.get_class_group_name() != CODEG_CLASS:
                continue
            if window.is_minimized():
                continue
            if workspace is not None and not window.is_on_workspace(workspace):
                continue
            x_pos, y_pos, width, height = window.get_client_window_geometry()
            if width < 100 or height < 80:
                continue
            found.append((window, int(x_pos), int(y_pos), int(width), int(height)))
        if not found:
            return None
        for item in found:
            if item[0].is_active():
                return item
        return max(found, key=lambda item: item[3] * item[4])

    def _watch_geometry(self, window):
        if window == self._watched_window:
            return
        if self._watched_window is not None:
            self._watched_window.disconnect(self._geometry_handler)
        self._watched_window = window
        self._geometry_handler = (window.connect("geometry-changed", self._geometry_changed)
                                  if window is not None else None)

    def _geometry_changed(self, window):
        self._align(window, *window.get_client_window_geometry())

    def follow(self):
        target = self._codeg_client()
        self._watch_geometry(target[0] if target else None)
        if target is None:
            if self.win.get_visible():
                self.win.hide()
            if not self._hidden_logged:
                log(f"隱藏：沒有可跟隨的視窗（instance={CODEG_INSTANCE} class={CODEG_CLASS}，且在目前工作區、未最小化）")
                self._hidden_logged = True
            self._placed = False
            return True

        self._align(*target)
        return True

    def _align(self, window, origin_x, origin_y, width, height):
        pref_w, pref_h = self._preferred()
        placed = place_bottom_center(origin_x, origin_y, width, height, pref_w, pref_h)
        if placed is None and self.expanded:
            self.expanded = False
            self._rebuild()
            return
        if placed is None:
            if self.win.get_visible():
                self.win.hide()
            if not self._hidden_logged:
                log("隱藏：codeg 視窗比額度列加邊距還小，不畫到視窗外")
                self._hidden_logged = True
            self._placed = False
            return

        abs_x, abs_y = placed
        self._place_over(window.get_xid(), abs_x, abs_y, pref_w, pref_h)
        if not self._placed:
            log(
                f"貼在視窗底欄中央 xid={window.get_xid():#x} client={origin_x},{origin_y} {width}x{height} "
                f"位置={abs_x},{abs_y} {pref_w}x{pref_h}"
            )
            self._placed = True
            self._hidden_logged = False

    def _place_over(self, parent_xid: int, abs_x: int, abs_y: int, width: int, height: int):
        # 掛成 codeg 的子視窗時，這個 compositor 不會把子視窗畫出來。
        # 額度列維持自己的視窗，座標落在客戶區底欄中央，並且只排在 codeg 的正上方。
        self.win.set_size_request(width, height)
        self.win.resize(width, height)
        self.win.move(abs_x, abs_y)
        if not self.win.get_visible():
            self.win.show_all()
        gdk_window = self.win.get_window()
        if gdk_window is None:
            return
        # GTK visibility stays true when Muffin leaves the transient iconified.
        managed = Wnck.Window.get(gdk_window.get_xid())
        if managed and managed.is_minimized():
            self.win.hide()
            self.win.deiconify()
            self.win.show_all()
        try:
            self._ensure_x()
            if self._xdisplay is None:
                return
            child = gdk_window.get_xid()
            self._parent_xid = parent_xid
            self._xlib.XSetTransientForHint(self._xdisplay, child, parent_xid)
            order = (ctypes.c_ulong * 2)(parent_xid, child)
            self._xlib.XRestackWindows(self._xdisplay, order, 2)
            self._xlib.XFlush(self._xdisplay)
        except Exception as exc:
            log(f"place: {exc}")
            if self.win.get_visible():
                self.win.hide()

    def _ensure_x(self):
        if self._xlib is not None:
            return
        lib = ctypes.CDLL("libX11.so.6")
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XFlush.argtypes = [ctypes.c_void_p]
        lib.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        lib.XSetTransientForHint.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
        lib.XRestackWindows.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.c_int]
        self._xlib = lib
        self._xdisplay = lib.XOpenDisplay(None)


if __name__ == "__main__":
    raise SystemExit(main())
