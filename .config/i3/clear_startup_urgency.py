#!/usr/bin/env python3
"""Clear startup app urgency for one minute, then leave later alerts alone."""

import ctypes
import json
import subprocess
import time


class WMHints(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_long),
        ("input", ctypes.c_int),
        ("initial_state", ctypes.c_int),
        ("icon_pixmap", ctypes.c_ulong),
        ("icon_window", ctypes.c_ulong),
        ("icon_x", ctypes.c_int),
        ("icon_y", ctypes.c_int),
        ("icon_mask", ctypes.c_ulong),
        ("window_group", ctypes.c_ulong),
    ]


def x11_library():
    lib = ctypes.CDLL("libX11.so.6")
    lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
    lib.XOpenDisplay.restype = ctypes.c_void_p
    lib.XGetWMHints.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    lib.XGetWMHints.restype = ctypes.POINTER(WMHints)
    lib.XSetWMHints.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(WMHints)]
    lib.XFree.argtypes = [ctypes.c_void_p]
    lib.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
    return lib


def clear_urgency(lib, display, window):
    hints = lib.XGetWMHints(display, window)
    try:
        value = hints.contents if hints else WMHints()
        value.flags &= ~(1 << 8)  # XUrgencyHint; preserve every other hint.
        lib.XSetWMHints(display, window, ctypes.byref(value))
        lib.XSync(display, False)
    finally:
        if hints:
            lib.XFree(hints)


def startup_windows(node, workspace=None):
    if node.get("type") == "workspace":
        workspace = node.get("num")
    props = node.get("window_properties") or {}
    app = props.get("class", "").lower()
    if (
        workspace in (2, 3, 4)
        and app in {"google-chrome", "obsidian", "md.obsidian.obsidian", "slack"}
        and node.get("window")
        and node.get("urgent")
    ):
        yield node["window"]
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        yield from startup_windows(child, workspace)


def main():
    lib = x11_library()
    display = lib.XOpenDisplay(None)
    if not display:
        raise SystemExit("Cannot open X display to clear startup urgency")
    # A window can disappear between the i3 query and the X request.
    error_handler_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    ignore_stale_window = error_handler_type(lambda display, event: 0)
    lib.XSetErrorHandler.argtypes = [error_handler_type]
    lib.XSetErrorHandler(ignore_stale_window)
    # Electron apps can request attention repeatedly while loading their UI.
    # Keep clearing during startup, rather than remembering a window as done.
    deadline = time.monotonic() + 60
    try:
        while time.monotonic() < deadline:
            result = subprocess.run(
                ["i3-msg", "-t", "get_tree"],
                capture_output=True, text=True, timeout=2, check=True,
            )
            for window in startup_windows(json.loads(result.stdout)):
                clear_urgency(lib, display, window)
            time.sleep(1)
    finally:
        lib.XCloseDisplay(display)


if __name__ == "__main__":
    main()
