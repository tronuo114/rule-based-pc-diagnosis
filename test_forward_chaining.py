"""成员 2 的推理引擎单元测试：python -m unittest -v"""

from __future__ import annotations

import unittest

from forward_chaining import (
    DuplicateRuleError,
    InferenceInputError,
    InferenceResult,
    Rule,
    RuleFormatError,
    UnknownRuleError,
    compare_results,
    exclude_rules,
    forward_chain,
    normalize_excluded_ids,
    normalize_facts,
    normalize_rules,
)


def make_rules(*items):
    """items 为 (id, premises, conclusion) 三元组。"""
    return [
        Rule(rule_id, tuple(premises), conclusion)
        for rule_id, premises, conclusion in items
    ]


class ForwardChainTests(unittest.TestCase):
    def test_two_level_chain_records_intermediate_fact_and_diagnosis(self):
        rules = make_rules(
            ("R01", ("按下电源键无反应", "电源指示灯不亮"), "疑似供电异常"),
            ("R02", ("疑似供电异常", "市电插座有电"), "机箱电源故障"),
        )
        initial = ["按下电源键无反应", "电源指示灯不亮", "市电插座有电"]

        result = forward_chain(rules, initial)

        self.assertIsInstance(result, InferenceResult)
        self.assertEqual(result.triggered_rule_ids, ("R01", "R02"))
        self.assertEqual([step.number for step in result.steps], [1, 2])
        self.assertEqual(result.steps[0].premises, ("按下电源键无反应", "电源指示灯不亮"))
        self.assertEqual(result.steps[0].new_fact, "疑似供电异常")
        self.assertEqual(result.steps[1].premises, ("疑似供电异常", "市电插座有电"))
        self.assertEqual(result.steps[1].new_fact, "机箱电源故障")
        self.assertEqual(result.derived_facts, ("疑似供电异常", "机箱电源故障"))
        self.assertEqual(result.diagnoses, ("机箱电源故障",))
        self.assertEqual(result.final_facts, tuple(initial) + ("疑似供电异常", "机箱电源故障"))
        self.assertEqual(result.trace, result.steps)

    def test_multiple_enabled_rules_use_rule_library_order(self):
        rules = make_rules(
            ("R1", ("A",), "B"),
            ("R2", ("A",), "C"),
            ("R3", ("C",), "D"),
        )

        result = forward_chain(rules, ["A"])

        self.assertEqual(result.triggered_rule_ids, ("R1", "R2", "R3"))
        self.assertEqual(result.derived_facts, ("B", "C", "D"))
        self.assertEqual(result.diagnoses, ("B", "D"))

    def test_rule_with_one_missing_premise_does_not_fire(self):
        rules = make_rules(("R1", ("A", "B"), "C"))

        result = forward_chain(rules, ["A"])

        self.assertEqual(result.steps, ())
        self.assertEqual(result.derived_facts, ())
        self.assertEqual(result.diagnoses, ())
        self.assertEqual(result.final_facts, ("A",))

    def test_rule_whose_conclusion_is_already_known_is_not_recorded(self):
        rules = make_rules(
            ("R1", ("A",), "B"),
            ("R2", ("B",), "C"),
        )

        result = forward_chain(rules, ["A", "B"])

        # R1 的结论 B 已经成立，不算一次有效触发；但 R2 仍可以使用 B。
        self.assertEqual(result.triggered_rule_ids, ("R2",))
        self.assertEqual(result.derived_facts, ("C",))
        self.assertEqual(result.diagnoses, ("C",))

    def test_cycle_terminates_when_no_new_fact_can_be_produced(self):
        rules = make_rules(
            ("R1", ("A",), "B"),
            ("R2", ("B",), "C"),
            ("R3", ("C",), "A"),
        )

        result = forward_chain(rules, ["A"])

        self.assertEqual(result.triggered_rule_ids, ("R1", "R2"))
        self.assertEqual(result.derived_facts, ("B", "C"))
        self.assertEqual(result.diagnoses, ("C",))

    def test_accepts_dict_and_rule_objects_and_does_not_mutate_inputs(self):
        rules = [
            {"id": "R1", "premises": ["A"], "conclusion": "B", "description": "测试"},
            Rule("R2", ("B",), "C"),
        ]
        initial = ["A", "A"]
        rules_before = [dict(rule) if isinstance(rule, dict) else rule for rule in rules]
        initial_before = list(initial)

        first = forward_chain(rules, initial)
        second = forward_chain(rules, initial)

        self.assertEqual(first, second)
        self.assertEqual(first.triggered_rule_ids, ("R1", "R2"))
        self.assertEqual(rules, rules_before)
        self.assertEqual(initial, initial_before)

    def test_duplicate_initial_facts_and_duplicate_premises_are_deduplicated(self):
        rules = make_rules(("R1", ("A", "A"), "B"))

        result = forward_chain(rules, ["A", " A ", "A"])

        self.assertEqual(result.initial_facts, ("A",))
        self.assertEqual(result.steps[0].premises, ("A",))
        self.assertEqual(result.triggered_rule_ids, ("R1",))


class RuleLibraryTests(unittest.TestCase):
    def test_exclude_rules_returns_new_library_and_keeps_original_intact(self):
        full = make_rules(
            ("R01", ("A",), "B"),
            ("R02", ("B",), "C"),
            ("R03", ("D",), "E"),
        )

        reduced = exclude_rules(full, "R01")

        self.assertIsInstance(reduced, tuple)
        self.assertEqual([rule.id for rule in full], ["R01", "R02", "R03"])
        self.assertEqual([rule.id for rule in reduced], ["R02", "R03"])
        self.assertEqual(forward_chain(reduced, ["A"]).derived_facts, ())
        self.assertEqual(forward_chain(full, ["A"]).derived_facts, ("B", "C"))

    def test_exclude_rules_accepts_several_ids_and_deduplicates(self):
        full = make_rules(
            ("R01", ("A",), "B"),
            ("R02", ("B",), "C"),
            ("R03", ("C",), "D"),
        )

        reduced = exclude_rules(full, ["R01", "R02", "R02"])

        self.assertEqual([rule.id for rule in reduced], ["R03"])

    def test_excluding_unknown_rule_id_raises_instead_of_silently_continuing(self):
        full = make_rules(("R01", ("A",), "B"))

        with self.assertRaises(UnknownRuleError) as caught:
            exclude_rules(full, "R99")
        self.assertIn("R99", str(caught.exception))

    def test_duplicate_rule_ids_are_rejected(self):
        rules = [
            {"id": "R1", "premises": ["A"], "conclusion": "B"},
            {"id": "R1", "premises": ["C"], "conclusion": "D"},
        ]

        with self.assertRaises(DuplicateRuleError):
            normalize_rules(rules)

    def test_malformed_rules_are_rejected(self):
        bad_rules = [
            {"id": "R1", "premises": ["A"]},  # 缺少 conclusion
            {"id": "R1", "premises": [], "conclusion": "B"},  # 没有前提
            {"id": "R1", "premises": "A", "conclusion": "B"},  # premises 不是序列
            {"id": "", "premises": ["A"], "conclusion": "B"},  # 空编号
            {"id": "R1", "premises": [1], "conclusion": "B"},  # 前提不是字符串
        ]
        for index, rule in enumerate(bad_rules):
            with self.subTest(index=index):
                with self.assertRaises(RuleFormatError):
                    normalize_rules([rule])

    def test_rules_container_cannot_be_a_single_dict_or_string(self):
        with self.assertRaises(RuleFormatError):
            normalize_rules({"id": "R1", "premises": ["A"], "conclusion": "B"})
        with self.assertRaises(RuleFormatError):
            normalize_rules("R1")

    def test_initial_facts_accept_list_and_reject_bare_string(self):
        self.assertEqual(normalize_facts(["A", " B ", "A"]), ("A", "B"))
        with self.assertRaises(InferenceInputError):
            normalize_facts("A")

    def test_excluded_ids_normalization(self):
        self.assertEqual(normalize_excluded_ids("R01"), ("R01",))
        self.assertEqual(normalize_excluded_ids(["R01", " R02 ", "R01"]), ("R01", "R02"))
        self.assertEqual(normalize_excluded_ids([]), ())
        with self.assertRaises(InferenceInputError):
            normalize_excluded_ids([""])


class ComparisonTests(unittest.TestCase):
    def test_comparison_reports_lost_rules_facts_and_diagnosis(self):
        full_rules = make_rules(
            ("R01", ("A",), "B"),
            ("R02", ("B",), "C"),
            ("R03", ("D",), "E"),
        )
        reduced_rules = exclude_rules(full_rules, "R01")

        full = forward_chain(full_rules, ["A", "D"])
        reduced = forward_chain(reduced_rules, ["A", "D"])
        diff = compare_results(full, reduced)

        self.assertTrue(diff.changed)
        self.assertTrue(diff.trace_changed)
        self.assertTrue(diff.facts_changed)
        self.assertEqual(diff.rules_only_in_full, ("R01", "R02"))
        self.assertEqual(diff.rules_only_in_reduced, ())
        self.assertEqual(diff.derived_only_in_full, ("B", "C"))
        self.assertEqual(diff.derived_only_in_reduced, ())
        self.assertEqual(diff.diagnoses_only_in_full, ("C",))
        self.assertEqual(diff.diagnoses_only_in_reduced, ())
        # 与 R01 无关的 R03 仍可触发，不能被误报为受影响。
        self.assertIn("R03", reduced.triggered_rule_ids)

    def test_comparison_reports_unchanged_result_for_unrelated_rule(self):
        full_rules = make_rules(
            ("R1", ("A",), "B"),
            ("R2", ("C",), "D"),
        )
        reduced_rules = exclude_rules(full_rules, "R1")

        diff = compare_results(
            forward_chain(full_rules, ["C"]),
            forward_chain(reduced_rules, ["C"]),
        )

        self.assertFalse(diff.changed)
        self.assertFalse(diff.trace_changed)
        self.assertFalse(diff.facts_changed)

    def test_comparison_detects_alternative_rule_with_same_closure(self):
        full_rules = make_rules(
            ("R0", ("A",), "B"),
            ("R1", ("A",), "B"),
            ("R2", ("B",), "C"),
        )
        reduced_rules = exclude_rules(full_rules, "R0")

        full = forward_chain(full_rules, ["A"])
        reduced = forward_chain(reduced_rules, ["A"])
        diff = compare_results(full, reduced)

        self.assertEqual(full.triggered_rule_ids, ("R0", "R2"))
        self.assertEqual(reduced.triggered_rule_ids, ("R1", "R2"))
        self.assertFalse(diff.facts_changed)
        self.assertTrue(diff.changed)
        self.assertEqual(diff.rules_only_in_full, ("R0",))
        self.assertEqual(diff.rules_only_in_reduced, ("R1",))
        self.assertEqual(diff.diagnoses_only_in_full, ())
        self.assertEqual(diff.diagnoses_only_in_reduced, ())

    def test_comparison_requires_same_initial_facts(self):
        rules = make_rules(("R1", ("A",), "B"))

        with self.assertRaises(ValueError):
            compare_results(
                forward_chain(rules, ["A"]),
                forward_chain(rules, ["X"]),
            )

    def test_result_and_diff_to_dict_are_json_friendly(self):
        rules = make_rules(
            ("R1", ("A",), "B"),
            ("R2", ("B",), "C"),
        )
        full = forward_chain(rules, ["A"])
        reduced = forward_chain(exclude_rules(rules, "R1"), ["A"])
        diff = compare_results(full, reduced)

        result_dict = full.to_dict()
        diff_dict = diff.to_dict()
        self.assertEqual(result_dict["triggered_rules"], ["R1", "R2"])
        self.assertEqual(result_dict["steps"][1]["new_fact"], "C")
        self.assertTrue(diff_dict["changed"])
        self.assertEqual(diff_dict["derived_only_in_full"], ["B", "C"])


if __name__ == "__main__":
    unittest.main()
