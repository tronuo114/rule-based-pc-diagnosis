"""成员 1 知识库的自检。

这里的 reference_forward_chain 只是测试用的最小匹配器，用来证明规则数据
可以推出预期事实；它不是成员 2 的推理程序交付物。
"""

from __future__ import annotations

import re
import sys
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import rules  # noqa: E402


EXPECTED_FIELDS = {
    "id",
    "category",
    "name",
    "premises",
    "conclusion",
    "conclusion_type",
    "advice",
}
EXPECTED_CATEGORIES = ("无法开机", "运行卡顿", "网络连接异常")
POWER_CHAIN_INPUT = (
    "按下电源键无反应",
    "电源指示灯不亮",
    "电源风扇不转",
)


def reference_forward_chain(
    initial_facts: tuple[str, ...] | set[str],
    rule_base: tuple[rules.Rule, ...],
) -> tuple[set[str], list[str]]:
    """测试用正向匹配：只触发结论为新事实的规则，直到一轮没有新增事实。"""

    facts = set(initial_facts)
    triggered: list[str] = []
    changed = True
    while changed:
        changed = False
        for rule in rule_base:
            if rule["conclusion"] in facts:
                continue
            if all(premise in facts for premise in rule["premises"]):
                facts.add(rule["conclusion"])
                triggered.append(rule["id"])
                changed = True
    return facts, triggered


class RuleSchemaTests(unittest.TestCase):
    def test_rule_count_ids_and_fields(self) -> None:
        self.assertEqual(len(rules.RULES), 12)
        self.assertEqual(rules.RULE_IDS, tuple(f"R{i:02d}" for i in range(1, 13)))
        self.assertEqual(len(set(rules.RULE_IDS)), 12)
        for rule in rules.RULES:
            with self.subTest(rule=rule.get("id")):
                self.assertEqual(set(rule), EXPECTED_FIELDS)
                self.assertRegex(rule["id"], r"^R(0[1-9]|1[0-2])$")
                self.assertIn(rule["category"], EXPECTED_CATEGORIES)
                self.assertIsInstance(rule["name"], str)
                self.assertTrue(rule["name"].strip())
                self.assertIsInstance(rule["premises"], tuple)
                self.assertGreaterEqual(len(rule["premises"]), 2)
                self.assertEqual(len(rule["premises"]), len(set(rule["premises"])))
                self.assertTrue(all(isinstance(p, str) and p.strip() for p in rule["premises"]))
                self.assertIsInstance(rule["conclusion"], str)
                self.assertTrue(rule["conclusion"].strip())
                self.assertIn(rule["conclusion_type"], {"中间事实", "诊断结论"})
                self.assertIsInstance(rule["advice"], str)
                self.assertTrue(rule["advice"].strip())

    def test_category_coverage_is_balanced(self) -> None:
        counts = Counter(rule["category"] for rule in rules.RULES)
        self.assertEqual(set(counts), set(EXPECTED_CATEGORIES))
        self.assertEqual(dict(counts), {category: 4 for category in EXPECTED_CATEGORIES})

    def test_no_duplicate_or_degenerate_conclusions(self) -> None:
        conclusions = [rule["conclusion"] for rule in rules.RULES]
        self.assertEqual(len(conclusions), len(set(conclusions)))
        for rule in rules.RULES:
            self.assertNotIn(rule["conclusion"], rule["premises"])
            self.assertNotIn(rule["conclusion"], rules.OBSERVATION_FACTS)

    def test_conclusion_types_match_derived_sets(self) -> None:
        self.assertEqual(rules.INTERMEDIATE_FACTS, {"疑似供电异常"})
        self.assertEqual(len(rules.FINAL_DIAGNOSES), 11)
        self.assertEqual(
            rules.INTERMEDIATE_FACTS | rules.FINAL_DIAGNOSES,
            frozenset(rules.INFERRED_FACTS),
        )
        self.assertFalse(rules.INTERMEDIATE_FACTS & rules.FINAL_DIAGNOSES)
        for rule in rules.RULES:
            if rule["conclusion_type"] == "中间事实":
                self.assertIn(rule["conclusion"], rules.INTERMEDIATE_FACTS)
            else:
                self.assertIn(rule["conclusion"], rules.FINAL_DIAGNOSES)


class FactVocabularyTests(unittest.TestCase):
    def test_every_rule_fact_is_in_dictionary(self) -> None:
        for rule in rules.RULES:
            for fact in (*rule["premises"], rule["conclusion"]):
                self.assertIn(fact, rules.FACT_DEFINITIONS, fact)

    def test_dictionary_has_no_unused_or_unclassified_facts(self) -> None:
        used = {
            fact
            for rule in rules.RULES
            for fact in (*rule["premises"], rule["conclusion"])
        }
        self.assertEqual(used, set(rules.FACT_DEFINITIONS))
        self.assertEqual(len(rules.OBSERVATION_FACTS), 28)
        self.assertEqual(len(rules.INFERRED_FACTS), 12)
        self.assertEqual(len(rules.FACT_DEFINITIONS), 40)
        self.assertFalse(set(rules.OBSERVATION_FACTS) & set(rules.INFERRED_FACTS))
        self.assertEqual(
            set(rules.OBSERVATION_FACTS) | set(rules.INFERRED_FACTS),
            set(rules.FACT_DEFINITIONS),
        )
        self.assertEqual(set(rules.INFERRED_FACTS), {r["conclusion"] for r in rules.RULES})
        self.assertTrue(all(desc.strip() for desc in rules.FACT_DEFINITIONS.values()))

    def test_observation_facts_are_exactly_the_non_derived_premises(self) -> None:
        premises = {p for rule in rules.RULES for p in rule["premises"]}
        self.assertEqual(premises - set(rules.INFERRED_FACTS), set(rules.OBSERVATION_FACTS))
        self.assertEqual(premises & set(rules.INFERRED_FACTS), {"疑似供电异常"})


class KeyChainTests(unittest.TestCase):
    def test_r01_is_the_designated_deletable_key_rule(self) -> None:
        self.assertEqual(rules.DELETION_RULE_ID, "R01")
        self.assertEqual(rules.KEY_INTERMEDIATE_FACT, "疑似供电异常")
        by_id = {rule["id"]: rule for rule in rules.RULES}
        r01 = by_id["R01"]
        r02 = by_id["R02"]
        self.assertEqual(r01["conclusion"], "疑似供电异常")
        self.assertEqual(r01["conclusion_type"], "中间事实")
        self.assertEqual(r01["premises"], ("按下电源键无反应", "电源指示灯不亮"))
        self.assertIn("疑似供电异常", r02["premises"])
        self.assertEqual(r02["conclusion_type"], "诊断结论")
        self.assertEqual(r02["conclusion"], "供电系统故障")
        self.assertEqual(
            [rule["id"] for rule in rules.RULES if set(rule["premises"]) & set(rules.INFERRED_FACTS)],
            ["R02"],
        )

    def test_r01_then_r02_chain_actually_runs(self) -> None:
        facts, triggered = reference_forward_chain(POWER_CHAIN_INPUT, rules.RULES)
        self.assertEqual(triggered[:2], ["R01", "R02"])
        self.assertIn("疑似供电异常", facts)
        self.assertIn("供电系统故障", facts)
        self.assertEqual(facts - set(POWER_CHAIN_INPUT), {"疑似供电异常", "供电系统故障"})
        self.assertEqual(facts & rules.FINAL_DIAGNOSES, {"供电系统故障"})

    def test_deleting_r01_blocks_r02_with_identical_input(self) -> None:
        full_facts, full_trace = reference_forward_chain(POWER_CHAIN_INPUT, rules.RULES)
        reduced_base = rules.rules_without("R01")
        reduced_facts, reduced_trace = reference_forward_chain(POWER_CHAIN_INPUT, reduced_base)
        self.assertEqual(full_trace, ["R01", "R02"])
        self.assertEqual(reduced_trace, [])
        self.assertEqual(full_facts - set(POWER_CHAIN_INPUT), {"疑似供电异常", "供电系统故障"})
        self.assertEqual(reduced_facts, set(POWER_CHAIN_INPUT))
        self.assertNotIn("疑似供电异常", reduced_facts)
        self.assertNotIn("供电系统故障", reduced_facts)
        self.assertEqual(full_facts & rules.FINAL_DIAGNOSES, {"供电系统故障"})
        self.assertEqual(reduced_facts & rules.FINAL_DIAGNOSES, set())

    def test_every_rule_can_fire_from_some_observation_facts(self) -> None:
        # 全集包含相互矛盾的观察，只用于检查每条规则均可达，不代表真实案例。
        facts, triggered = reference_forward_chain(rules.OBSERVATION_FACTS, rules.RULES)
        self.assertEqual(tuple(triggered), rules.RULE_IDS)
        self.assertTrue(set(rules.INFERRED_FACTS) <= facts)
        self.assertEqual(facts - set(rules.OBSERVATION_FACTS), set(rules.INFERRED_FACTS))


class DeletionApiTests(unittest.TestCase):
    def test_rules_without_returns_a_reduced_independent_copy(self) -> None:
        before = [dict(rule) for rule in rules.RULES]
        reduced = rules.rules_without("R01")
        self.assertIsInstance(reduced, tuple)
        self.assertEqual(len(reduced), 11)
        self.assertEqual(tuple(r["id"] for r in reduced), tuple(f"R{i:02d}" for i in range(2, 13)))
        self.assertIsNot(reduced, rules.RULES)
        self.assertEqual([dict(rule) for rule in rules.RULES], before)
        for original, kept in zip(rules.RULES[1:], reduced, strict=True):
            self.assertIsNot(original, kept)
            self.assertEqual(original, kept)
        # 修改删减副本中的字典不会污染模块中的完整规则库。
        self.assertIsInstance(reduced[0], dict)
        reduced[0]["premises"] = ("被测试修改的前提",)
        self.assertEqual(rules.RULES[1]["premises"], before[1]["premises"])
        self.assertEqual(rules.rules_without("R01")[0]["premises"], before[1]["premises"])

    def test_unknown_rule_id_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "未知规则编号"):
            rules.rules_without("R99")
        with self.assertRaisesRegex(ValueError, "未知规则编号"):
            rules.rules_without("r01")


class DocumentationConsistencyTests(unittest.TestCase):
    def test_rule_table_matches_python_data(self) -> None:
        text = (ROOT / "docs" / "规则表.md").read_text(encoding="utf-8")
        rows: dict[str, list[str]] = {}
        advice_rows: dict[str, str] = {}
        for line in text.splitlines():
            if not re.match(r"^\| R\d{2} \|", line):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) == 6:
                rows[cells[0]] = cells
            elif len(cells) == 2:
                advice_rows[cells[0]] = cells[1]
        self.assertEqual(tuple(rows), rules.RULE_IDS)
        for rule in rules.RULES:
            rid, category, name, premise_cell, conclusion, kind = rows[rule["id"]]
            premises = []
            for item in premise_cell.split("<br>"):
                match = re.match(r"^\d+\.\s*(.+)$", item)
                self.assertIsNotNone(match, item)
                premises.append(match.group(1))
            self.assertEqual(tuple(premises), rule["premises"])
            self.assertEqual(category, rule["category"])
            self.assertEqual(name, rule["name"])
            self.assertEqual(conclusion, rule["conclusion"])
            self.assertEqual(kind, rule["conclusion_type"])
        self.assertEqual(set(advice_rows), set(rules.RULE_IDS))
        for rule in rules.RULES:
            self.assertEqual(advice_rows[rule["id"]], rule["advice"])

    def test_fact_dictionary_matches_python_data(self) -> None:
        text = (ROOT / "docs" / "事实字典.md").read_text(encoding="utf-8")
        for fact, description in rules.OBSERVATION_DEFINITIONS.items():
            self.assertIn(f"| `{fact}` | {description} |", text)
        for fact, description in rules.INFERRED_DEFINITIONS.items():
            kind = next(r["conclusion_type"] for r in rules.RULES if r["conclusion"] == fact)
            self.assertIn(f"| `{fact}` | {kind} | {description} |", text)
        # 文档中带反引号的事实行总数应为 28 个观察事实 + 12 个推理结论。
        fact_rows = re.findall(r"^\| `([^`]+)` \|", text, flags=re.MULTILINE)
        self.assertEqual(len(fact_rows), 40)
        self.assertEqual(set(fact_rows), set(rules.FACT_DEFINITIONS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
