"""辨識 codeg 桌面視窗，並把額度列算在客戶區底欄中央。

只認 WM_CLASS instance=codeg、class=Codeg。
放不下時回傳 None，呼叫端要隱藏，不可改去佔螢幕角落。
"""

from __future__ import annotations

# 兩側保留給版本、命令與警示按鈕；底欄高 32 px。
SIDE_RESERVE = 224
BOTTOM_GAP = 5


def is_codeg_identity(instance: str | None, klass: str | None) -> bool:
    return instance == "codeg" and klass == "Codeg"


def parse_wmctrl_lx(text: str) -> list[dict]:
    windows = []
    for line in text.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        windows.append(
            {
                "id": parts[0],
                "desktop": parts[1],
                "wm_class": parts[2],
                "host": parts[3],
                "title": parts[4],
            }
        )
    return windows


def place_bottom_center(
    origin_x: int,
    origin_y: int,
    width: int,
    height: int,
    chip_w: int,
    chip_h: int,
) -> tuple[int, int] | None:
    if chip_w < 1 or chip_h < 1:
        return None
    if width < chip_w + 2 * SIDE_RESERVE or height < chip_h + BOTTOM_GAP:
        return None
    return origin_x + (width - chip_w) // 2, origin_y + height - chip_h - BOTTOM_GAP


def codeg_windows_from_wmctrl(text: str) -> list[dict]:
    found = []
    for window in parse_wmctrl_lx(text):
        wm_class = window["wm_class"]
        if "." not in wm_class:
            continue
        instance, klass = wm_class.split(".", 1)
        if is_codeg_identity(instance, klass):
            found.append(window)
    return found
