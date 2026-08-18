import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from providers import FixtureProvider
from supervision_engine import InputRecord, analyze, analyze_batch, parse_time


class SkillTest(unittest.TestCase):
    def setUp(self):
        self.provider = FixtureProvider(ROOT / "examples/fixture.json")
        self.mapping = json.loads((ROOT / "references/process_mapping.example.json").read_text())
        self.record = InputRecord(
            data_id="demo-data-1",
            scene_id="demo-scene",
            risk_level="L2",
            inspection_cutoff=parse_time("2026-08-05 16:20:00"),
            updated_at=parse_time("2026-07-31 06:29:00"),
        )

    def test_skill_contract(self):
        completed = subprocess.run([sys.executable, str(SCRIPTS / "validate_skill.py")], check=True, capture_output=True, text=True)
        self.assertIn("passed", completed.stdout)

    def test_fixture_analysis_preserves_path(self):
        result = analyze(self.record, self.provider, self.mapping)
        self.assertEqual(result["final_supervision_category"], "人工漏判")
        self.assertEqual(result["analysis_results"][0]["session_id"], "demo-session-1")
        self.assertIn("策略风险类型一致", result["analysis_results"][0]["supervision"]["path"])

    def test_batch_isolates_failure(self):
        broken = InputRecord("missing", "demo-scene", "L2", parse_time("2026-08-05 16:20:00"), parse_time("2026-07-31 06:29:00"))
        results, failures = analyze_batch([self.record, broken], self.provider, self.mapping, workers=2)
        self.assertEqual(len(results), 2)
        self.assertFalse(failures)
        self.assertEqual(results[1]["final_supervision_category"], "无日志")

    def test_wrapper_outputs_one_json_and_excel(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "result.xlsx"
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "supervision_upload.py"), "single",
                "--data-id", "demo-data-1", "--scene-id", "demo-scene",
                "--risk-level", "L2", "--inspection-date", "2026-08-05",
                "--inspection-process-time", "16:20:00",
                "--updated-at", "2026-07-31 06:29:00",
                "--fixture", str(ROOT / "examples/fixture.json"),
                "--output", str(output),
            ], check=True, capture_output=True, text=True)
            payload = json.loads(completed.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["statistics"]["session_count"], 1)
            workbook = load_workbook(output, read_only=True)
            self.assertEqual(workbook.sheetnames, ["督导结果", "失败明细"])
            workbook.close()


if __name__ == "__main__":
    unittest.main()
