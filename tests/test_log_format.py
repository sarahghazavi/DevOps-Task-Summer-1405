#!/usr/bin/env python3
"""Unit tests for myfirsylog format (no running stack required)."""
from __future__ import annotations

import json
import re
import unittest

SAMPLE = (
    'myfirsylog : 2026-09-01T20:00:00Z hello devops '
    '{"iran":{"city":"tehran","population":8500000,"men":4200000,"women":4250000,'
    '"hOffset":17000000,"vOffset":100,'
    '"weather":"sun1.city = (sun1.city / 100) * 90; result=81.00",'
    '"sun1_city_before":90.0,"sun1_city_after":81.0,"women_divisor":2}}'
)

PATTERN = re.compile(
    r"^myfirsylog : \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z hello devops (\{.*\})$"
)


class LogFormatTests(unittest.TestCase):
    def test_header_and_json(self):
        match = PATTERN.match(SAMPLE)
        self.assertIsNotNone(match)
        payload = json.loads(match.group(1))
        iran = payload["iran"]
        self.assertEqual(iran["city"], "tehran")
        self.assertEqual(iran["hOffset"], 2 * iran["population"])
        self.assertEqual(iran["vOffset"], 100)
        self.assertEqual(iran["women"], iran["population"] // iran["women_divisor"])
        self.assertIn("sun1.city = (sun1.city / 100) * 90", iran["weather"])
        expected_sun = (iran["sun1_city_before"] / 100) * 90
        self.assertAlmostEqual(iran["sun1_city_after"], expected_sun, places=2)
        self.assertIsInstance(iran["men"], int)
        self.assertIsInstance(iran["population"], int)


if __name__ == "__main__":
    unittest.main()
