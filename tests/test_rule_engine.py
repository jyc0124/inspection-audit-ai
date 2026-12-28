"""규칙 엔진 R-01~R-05 단위 테스트."""
from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.rule_engine import run_rules  # noqa: E402

TODAY = dt.date(2026, 12, 29)


def row(**kw):
    base = {
        "점검ID": "TEST-1", "점검일": "2026-12-01", "조치기한": "2027-01-31",
        "시설구분": "댐", "점검대상": "A 펌프", "점검내용": "이상",
        "조치상태": "조치 중", "조치내용": "교체 진행 중", "담당자": "홍길동",
        "증빙사진": "없음", "중요도": "중",
    }
    base.update(kw)
    return pd.Series(base)


class TestRuleEngine(unittest.TestCase):
    def codes(self, r):
        return [f.code for f in run_rules(r, TODAY)]

    def test_clean_row(self):
        self.assertEqual(self.codes(row()), [])

    def test_r01_overdue(self):
        r = row(조치기한="2026-12-10")
        self.assertIn("R-01", self.codes(r))
        # 완료면 기한 초과 아님
        r2 = row(조치기한="2026-12-10", 조치상태="완료", 조치내용="교체 완료", 증빙사진="있음")
        self.assertEqual(self.codes(r2), [])

    def test_r02_missing_evidence(self):
        r = row(조치상태="완료", 조치내용="교체 완료", 증빙사진="없음")
        self.assertIn("R-02", self.codes(r))
        r2 = row(조치상태="완료", 조치내용="교체 완료", 증빙사진="있음")
        self.assertNotIn("R-02", self.codes(r2))

    def test_r03_no_owner(self):
        self.assertIn("R-03", self.codes(row(담당자="")))
        self.assertIn("R-03", self.codes(row(담당자=" ")))

    def test_r04_nonstandard_status(self):
        self.assertIn("R-04", self.codes(row(조치상태="진행")))
        self.assertIn("R-04", self.codes(row(조치상태="완료됨", 조치내용="교체 완료", 증빙사진="있음")))
        self.assertNotIn("R-04", self.codes(row(조치상태="조치중", 조치내용="교체 중")))

    def test_r05_no_due(self):
        self.assertIn("R-05", self.codes(row(조치기한="", 조치상태="미조치")))


if __name__ == "__main__":
    unittest.main()