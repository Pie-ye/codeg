"""把 hub /api/homepage 的額度欄位收成額度列要用的文字與變色等級。

缺欄位或值是 null 時顯示破折號，不當成 0。
Codex 週額度的重置文字在 codex_reset_display（不是 codex_weekly_reset_display）。
Grok 週額度的重置文字在 grok_reset_display。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

USED_WARN = 80
USED_HOT = 95
CNY_WARN_BELOW = 5
DASH = "—"

# 評分時確認這四家欄位還在。值可以是 null。
HOMEPAGE_FIELDS = (
    "codex_5h_used_percent",
    "codex_5h_reset_display",
    "codex_weekly_used_percent",
    "codex_reset_display",
    "grok_weekly_used_percent",
    "grok_reset_display",
    "deepseek_cny",
    "deepseek_status",
    "antigravity_5h_used_percent",
    "antigravity_5h_reset_display",
)

_LEVEL_RANK = {"plain": 0, "missing": 1, "ok": 2, "warn": 3, "hot": 4}


@dataclass(frozen=True)
class Item:
    name: str
    value: str
    level: str
    detail: str

    @property
    def collapsed(self) -> str:
        return f"{self.name} {self.value}"


def as_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def pick(payload, key):
    if not isinstance(payload, dict) or key not in payload:
        return None
    return payload[key]


def percent_level(value) -> str:
    number = as_number(value)
    if number is None:
        return "missing"
    if number >= USED_HOT:
        return "hot"
    if number >= USED_WARN:
        return "warn"
    return "ok"


def cny_level(value) -> str:
    number = as_number(value)
    if number is None:
        return "missing"
    if number < CNY_WARN_BELOW:
        return "warn"
    return "ok"


def format_percent(value) -> str:
    number = as_number(value)
    if number is None:
        return DASH
    if abs(number - round(number)) < 1e-9:
        return f"{int(round(number))}%"
    return f"{number:.1f}%"


def format_cny(value) -> str:
    number = as_number(value)
    if number is None:
        return DASH
    return f"{number:.2f}元"


def format_reset(value) -> str:
    if not isinstance(value, str):
        return DASH
    text = value.strip()
    if not text:
        return DASH
    return f"重置 {text}"


def format_status(value) -> str:
    if not isinstance(value, str):
        return DASH
    text = value.strip()
    return text or DASH


def _percent_item(name, payload, value_key, detail_key) -> Item:
    raw = pick(payload, value_key)
    return Item(name, format_percent(raw), percent_level(raw), format_reset(pick(payload, detail_key)))


def items_from_payload(payload) -> tuple[Item, ...]:
    data = payload if isinstance(payload, dict) else {}
    deepseek = pick(data, "deepseek_cny")
    return (
        _percent_item("Codex 5h", data, "codex_5h_used_percent", "codex_5h_reset_display"),
        _percent_item("Codex 週", data, "codex_weekly_used_percent", "codex_reset_display"),
        _percent_item("Grok", data, "grok_weekly_used_percent", "grok_reset_display"),
        Item("DS", format_cny(deepseek), cny_level(deepseek), format_status(pick(data, "deepseek_status"))),
        _percent_item("AG", data, "antigravity_5h_used_percent", "antigravity_5h_reset_display"),
    )


def worst_level(items) -> str:
    if not items:
        return "missing"
    return max((item.level for item in items), key=lambda level: _LEVEL_RANK.get(level, 0))


def collapsed_text(items) -> str:
    return "  ".join(item.collapsed for item in items)


def missing_homepage_fields(payload) -> list[str]:
    if not isinstance(payload, dict):
        return list(HOMEPAGE_FIELDS)
    return [key for key in HOMEPAGE_FIELDS if key not in payload]
