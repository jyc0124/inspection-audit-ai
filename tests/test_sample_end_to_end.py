"""샘플 데이터에 대한 엔드투엔드 검증 (ground_truth 대조)."""
from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.engine import analyze_rows, build_results  # noqa: E402
from core.loader import load_table, standardize  # noqa: E402

SAMPLE = ROOT / "data" / "sample_inspection.xlsx"
GT = ROOT / "data" / "ground_truth.csv"
TODAY = dt.date(2026, 12, 29)


@unittest.skipUnless(SAMPLE.exists() and GT.exists(), "샘플 데이터 없음")
class TestSampleEndToEnd(unittest.TestCase):
    def setUp(self):
        df, _ = standardize(load_table(SAMPLE))
        self.findings = analyze_rows(df, TODAY)
        self.results = build_results(df, self.findings)
        self.gt = pd.read_csv(GT, dtype=str).fillna("")

    def test_codes_match_ground_truth(self):
        det = {}
        for f in self.findings:
            det.setdefault(f["row_id"], set()).add(f["code"])
        for _, r in self.gt.iterrows():
            exp = {c for c in r["expected_codes"].split("|") if c}
            self.assertEqual(det.get(r["점검ID"], set()), exp, msg=r["점검ID"])

    def test_verdict_match_ground_truth(self):
        for _, r in self.gt.iterrows():
            v = self.results.loc[self.results["점검ID"] == r["점검ID"], "판정"].iloc[0]
            self.assertEqual(v, r["expected_verdict"], msg=r["점검ID"])


if __name__ == "__main__":
    unittest.main()