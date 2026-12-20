"""成员 2 的端到端测试：示例规则库、5 组案例、命令行与 JSON 导出。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import main
from forward_chaining import forward_chain

ROOT = Path(__file__).resolve().parent
MAIN_SCRIPT = ROOT / "main.py"


def run_cli(*args, cwd=ROOT):
    """运行真实命令行，按 UTF-8 解码；main() 会把被重定向的输出切到 UTF-8。"""
    return subprocess.run(
        [sys.executable, str(MAIN_SCRIPT), *args],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )


class SampleDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = main.load_rules(main.DEFAULT_RULES_PATH)
        cls.cases = main.load_cases(main.DEFAULT_CASES_PATH)
        cls.report = main.run_experiments(cls.rules, cls.cases, ["R01"])

    def test_demo_has_twelve_rules_and_five_cases(self):
        self.assertEqual(len(self.rules), 12)
        self.assertEqual(len(self.cases), 5)
        self.assertEqual(self.report.full_rule_count, 12)
        self.assertEqual(self.report.reduced_rule_count, 11)

    def test_all_five_cases_match_expected_rules_and_diagnoses(self):
        expected = {
            "C1": (("R01", "R02"), ("机箱电源故障",)),
            "C2": (("R01", "R03"), ("外部供电中断",)),
            "C3": (("R05", "R06"), ("内存资源不足",)),
            "C4": (("R07",), ("磁盘性能瓶颈",)),
            "C5": (("R09", "R10"), ("IP地址配置故障",)),
        }
        self.assertEqual(set(expected), {run.case.id for run in self.report.runs})
        for run in self.report.runs:
            with self.subTest(case=run.case.id):
                want_rules, want_diagnosis = expected[run.case.id]
                self.assertEqual(run.full.triggered_rule_ids, want_rules)
                self.assertEqual(run.full.diagnoses, want_diagnosis)

    def test_r01_chain_is_actually_used_by_r02_and_r03(self):
        by_id = {run.case.id: run for run in self.report.runs}
        c1 = by_id["C1"].full
        c2 = by_id["C2"].full

        self.assertEqual(c1.steps[0].new_fact, "疑似供电异常")
        self.assertEqual(c1.steps[1].rule_id, "R02")
        self.assertIn("疑似供电异常", c1.steps[1].premises)
        self.assertEqual(c2.steps[0].new_fact, "疑似供电异常")
        self.assertEqual(c2.steps[1].rule_id, "R03")
        self.assertIn("疑似供电异常", c2.steps[1].premises)

    def test_deleting_r01_only_changes_boot_power_cases(self):
        by_id = {run.case.id: run for run in self.report.runs}

        for case_id in ("C1", "C2"):
            with self.subTest(case=case_id):
                run = by_id[case_id]
                self.assertEqual(run.full.triggered_rule_ids[0], "R01")
                self.assertEqual(run.reduced.steps, ())
                self.assertEqual(run.reduced.derived_facts, ())
                self.assertEqual(run.reduced.diagnoses, ())
                self.assertEqual(run.reduced.final_facts, run.full.initial_facts)
                self.assertTrue(run.diff.changed)

        for case_id in ("C3", "C4", "C5"):
            with self.subTest(case=case_id):
                run = by_id[case_id]
                self.assertFalse(run.diff.changed)
                self.assertFalse(run.diff.trace_changed)
                self.assertEqual(run.full, run.reduced)

        self.assertEqual(self.report.affected_case_ids, ("C1", "C2"))

    def test_same_forward_chain_function_runs_full_and_reduced_libraries(self):
        reduced_rules = main.exclude_rules(self.rules, ["R01"])
        for run in self.report.runs:
            with self.subTest(case=run.case.id):
                self.assertEqual(
                    run.full, forward_chain(self.rules, run.case.initial_facts)
                )
                self.assertEqual(
                    run.reduced, forward_chain(reduced_rules, run.case.initial_facts)
                )

    def test_report_dict_contains_trace_for_every_case(self):
        data = self.report.to_dict()
        self.assertEqual(data["summary"]["case_count"], 5)
        self.assertEqual(data["summary"]["excluded_rule_ids"], ["R01"])
        self.assertEqual(data["summary"]["affected_case_ids"], ["C1", "C2"])
        self.assertEqual(len(data["cases"]), 5)
        for case_data in data["cases"]:
            with self.subTest(case=case_data["id"]):
                self.assertTrue(case_data["full"]["steps"])
                self.assertIn("diff", case_data)


class CliTests(unittest.TestCase):
    def test_python_main_prints_full_trace_and_comparison(self):
        proc = run_cli()
        stdout = proc.stdout.decode("utf-8")
        stderr = proc.stderr.decode("utf-8", errors="replace")

        self.assertEqual(proc.returncode, 0, stderr)
        needed = [
            "完整规则库：12 条",
            "删减规则库：删去 R01，剩余 11 条",
            "案例 C1：无法开机",
            "第 1 步：触发 R01",
            "满足前提：按下电源键无反应、电源指示灯不亮",
            "新增事实：疑似供电异常",
            "第 2 步：触发 R02",
            "新增事实：机箱电源故障",
            "仅完整版推出的事实：疑似供电异常、机箱电源故障",
            "诊断结果变化：机箱电源故障 -> 未推出诊断",
            "受影响案例（2 组）：C1、C2",
        ]
        for text in needed:
            with self.subTest(text=text):
                self.assertIn(text, stdout)

    def test_json_export_works_from_another_working_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "out" / "results.json"
            proc = run_cli("--format", "json", "--output", str(output_path), cwd=temp_dir)
            stdout = proc.stdout.decode("utf-8")
            stderr = proc.stderr.decode("utf-8", errors="replace")

            self.assertEqual(proc.returncode, 0, stderr)
            self.assertIn("JSON 实验结果已写入", stdout)
            self.assertTrue(output_path.exists())

            data = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["full_rule_count"], 12)
            self.assertEqual(data["summary"]["reduced_rule_count"], 11)
            self.assertEqual(data["summary"]["affected_case_ids"], ["C1", "C2"])
            self.assertEqual(len(data["cases"]), 5)
            c1 = data["cases"][0]
            self.assertEqual(c1["id"], "C1")
            self.assertEqual(c1["full"]["triggered_rules"], ["R01", "R02"])
            self.assertEqual(c1["full"]["steps"][0]["premises"], ["按下电源键无反应", "电源指示灯不亮"])
            self.assertEqual(c1["full"]["steps"][0]["new_fact"], "疑似供电异常")
            self.assertEqual(c1["reduced"]["steps"], [])
            self.assertEqual(c1["diff"]["derived_only_in_full"], ["疑似供电异常", "机箱电源故障"])

    def test_unknown_drop_id_fails_with_clear_error(self):
        proc = run_cli("--drop", "R99")

        self.assertEqual(proc.returncode, 2)
        stderr = proc.stderr.decode("utf-8", errors="replace")
        self.assertIn("规则库中不存在以下要删除的规则编号：R99", stderr)

    def test_custom_rule_and_case_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            rules_path = Path(temp_dir) / "rules.json"
            cases_path = Path(temp_dir) / "cases.json"
            rules_path.write_text(
                json.dumps(
                    [
                        {"id": "D01", "premises": ["甲"], "conclusion": "乙"},
                        {"id": "D02", "premises": ["乙", "丙"], "conclusion": "丁"},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cases_path.write_text(
                json.dumps(
                    [
                        {"id": "T1", "name": "自定义链路", "initial_facts": ["甲", "丙"]},
                        {"id": "T2", "initial_facts": ["乙", "丙"]},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            proc = run_cli(
                "--rules", str(rules_path), "--cases", str(cases_path), "--drop", "D01"
            )
            stdout = proc.stdout.decode("utf-8")
            stderr = proc.stderr.decode("utf-8", errors="replace")

            self.assertEqual(proc.returncode, 0, stderr)
            self.assertIn("完整规则库：2 条", stdout)
            self.assertIn("删减规则库：删去 D01，剩余 1 条", stdout)
            self.assertIn("第 1 步：触发 D01", stdout)
            self.assertIn("第 2 步：触发 D02", stdout)
            self.assertIn("新增事实：丁", stdout)
            self.assertIn("受影响案例（1 组）：T1", stdout)

    def test_bad_case_file_fails_with_readable_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cases_path = Path(temp_dir) / "cases.json"
            cases_path.write_text(
                json.dumps([{"id": "T1", "initial_facts": ["A"]}, {"id": "T1", "initial_facts": ["B"]}]),
                encoding="utf-8",
            )
            proc = run_cli("--cases", str(cases_path))

            self.assertEqual(proc.returncode, 2)
            stderr = proc.stderr.decode("utf-8", errors="replace")
            self.assertIn("案例编号重复：T1", stderr)


if __name__ == "__main__":
    unittest.main()
