"""의미 분석(T1) A-01/A-02 단위 테스트."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.semantic_analyzer import (  # noqa: E402
    analyze_row,
    is_administrative_only,
    matched_signals,
)


class TestSignals(unittest.TestCase):
    def test_incompletion_detected(self):
        sig = matched_signals("부품 입고 후 교체 예정")
        self.assertTrue(any("예정" in s for s in sig), msg=str(sig))
        self.assertIn("입고 후", sig)

    def test_completion_sentences_are_clean(self):
        for text in [
            "부품 교체 완료",
            "밸브 교체 및 시험운전 확인 완료",
            "현장 확인 후 이상 없음",
            "배수 및 방수 보수 완료",
        ]:
            self.assertEqual(matched_signals(text), [], msg=text)

    def test_future_sentences_detected(self):
        for text in ["차기 점검 시 보수 계획", "추후 정밀 점검 실시", "정비 요청", "교체 예정"]:
            self.assertTrue(matched_signals(text), msg=text)


class TestAdministrative(unittest.TestCase):
    def test_admin_only(self):
        self.assertTrue(is_administrative_only("수리 요청"))
        self.assertTrue(is_administrative_only("베어링 교체 요청"))
        self.assertTrue(is_administrative_only("정비 요청"))

    def test_real_action(self):
        self.assertFalse(is_administrative_only("표시등 램프 교체 진행 중"))
        self.assertFalse(is_administrative_only("오일 보충"))
        self.assertFalse(is_administrative_only("-"))


class TestA01A02(unittest.TestCase):
    def codes(self, status, content):
        return [f.code for f in analyze_row({"점검ID": "T", "조치상태": status, "조치내용": content})]

    def test_b_valve_case(self):
        cs = self.codes("완료", "부품 입고 후 교체 예정")
        self.assertIn("A-01", cs)

    def test_a01_requires_completed_status(self):
        self.assertNotIn("A-01", self.codes("조치 중", "부품 입고 후 교체 예정"))

    def test_a02_request(self):
        self.assertIn("A-02", self.codes("조치 중", "베어링 교체 요청"))


if __name__ == "__main__":
    unittest.main()