import unittest


from model import (
    CNY_WARN_BELOW,
    DASH,
    USED_HOT,
    USED_WARN,
    cny_level,
    collapsed_text,
    format_cny,
    format_percent,
    items_from_payload,
    missing_homepage_fields,
    percent_level,
    worst_level,
)


class ThresholdTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(USED_WARN, 80)
        self.assertEqual(USED_HOT, 95)
        self.assertEqual(CNY_WARN_BELOW, 5)

    def test_percent_boundaries(self):
        self.assertEqual(percent_level(79.9), "ok")
        self.assertEqual(percent_level(80), "warn")
        self.assertEqual(percent_level(94.9), "warn")
        self.assertEqual(percent_level(95), "hot")
        self.assertEqual(percent_level(120), "hot")
        self.assertEqual(percent_level(0), "ok")
        self.assertEqual(percent_level(0.0), "ok")

    def test_percent_missing_is_not_zero(self):
        for value in (None, "0", "80", True, False, "—"):
            self.assertEqual(percent_level(value), "missing")
            self.assertEqual(format_percent(value), DASH)

    def test_cny_boundaries(self):
        self.assertEqual(cny_level(5), "ok")
        self.assertEqual(cny_level(5.0), "ok")
        self.assertEqual(cny_level(4.99), "warn")
        self.assertEqual(cny_level(0), "warn")
        self.assertEqual(cny_level(12.34), "ok")

    def test_cny_missing_is_not_zero(self):
        for value in (None, "0", "4", True):
            self.assertEqual(cny_level(value), "missing")
            self.assertEqual(format_cny(value), DASH)


class PayloadTests(unittest.TestCase):
    def test_live_shape(self):
        payload = {
            "codex_5h_used_percent": 0.0,
            "codex_5h_reset_display": "1小時",
            "codex_weekly_used_percent": 0.0,
            "codex_reset_display": "7天",
            "grok_weekly_used_percent": 13.0,
            "grok_reset_display": "2天",
            "deepseek_cny": 12.34,
            "deepseek_status": "ok",
            "antigravity_5h_used_percent": 96,
            "antigravity_5h_reset_display": "4小時",
        }
        items = items_from_payload(payload)
        self.assertEqual([item.collapsed for item in items], [
            "Codex 5h 0%",
            "Codex 週 0%",
            "Grok 13%",
            "DS 12.34元",
            "AG 96%",
        ])
        self.assertEqual(items[0].detail, "重置 1小時")
        self.assertEqual(items[1].detail, "重置 7天")
        self.assertEqual(items[2].detail, "重置 2天")
        self.assertEqual(items[3].detail, "ok")
        self.assertEqual(items[3].level, "ok")
        self.assertEqual(items[4].level, "hot")
        self.assertEqual(worst_level(items), "hot")
        self.assertIn("Codex 5h 0%", collapsed_text(items))

    def test_null_and_absent_are_dashes(self):
        payload = {
            "codex_5h_used_percent": None,
            "codex_5h_reset_display": None,
            "codex_weekly_used_percent": None,
            "codex_reset_display": "",
            "grok_weekly_used_percent": None,
            "grok_reset_display": None,
            "deepseek_cny": None,
            "deepseek_status": None,
            "antigravity_5h_used_percent": None,
            "antigravity_5h_reset_display": None,
        }
        items = items_from_payload(payload)
        text = collapsed_text(items)
        self.assertNotIn("0%", text)
        self.assertNotIn("0.00", text)
        self.assertEqual(text.count(DASH), 5)
        self.assertTrue(all(item.level == "missing" for item in items))
        self.assertTrue(all(item.detail == DASH for item in items))
        self.assertEqual(missing_homepage_fields(payload), [])

    def test_absent_keys_are_dashes_and_listed(self):
        items = items_from_payload({})
        self.assertTrue(all(item.value == DASH for item in items))
        self.assertEqual(percent_level(items_from_payload({})[0].value), "missing")
        missing = missing_homepage_fields({})
        self.assertIn("deepseek_cny", missing)
        self.assertIn("grok_weekly_used_percent", missing)
        self.assertEqual(missing_homepage_fields(None), missing_homepage_fields({}))

    def test_warn_band_colors_only_that_item(self):
        items = items_from_payload({
            "codex_5h_used_percent": 80,
            "codex_weekly_used_percent": 10,
            "grok_weekly_used_percent": 95,
            "deepseek_cny": 4.5,
            "antigravity_5h_used_percent": 79.9,
        })
        levels = [item.level for item in items]
        self.assertEqual(levels, ["warn", "ok", "hot", "warn", "ok"])

    def test_null_cny_with_missing_status_is_not_low_balance(self):
        items = items_from_payload({"deepseek_cny": None, "deepseek_status": "missing"})
        deepseek = items[3]
        self.assertEqual(deepseek.value, DASH)
        self.assertEqual(deepseek.level, "missing")
        self.assertEqual(deepseek.detail, "missing")


if __name__ == "__main__":
    unittest.main()
