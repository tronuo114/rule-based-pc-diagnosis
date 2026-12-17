"""基于产生式规则的正向推理引擎（成员 2 交付）。

设计约定：
- 规则库是有序的 Rule 序列；也接受 JSON 风格的字典序列。
- 正向推理只做肯定匹配：一条规则的全部前提都在已知事实中时才能触发。
- 规则按规则库中的顺序选择；触发后立即把结论加入事实库，再从第一条规则重新扫描。
- 已得出的事实不会重复添加；某条规则的结论已经存在时，该规则不算一次有效触发。
- 直到没有任何规则能产生新事实时停止。因此循环依赖不会死循环。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


class RuleFormatError(ValueError):
    """规则定义格式错误。"""


class DuplicateRuleError(RuleFormatError):
    """规则编号重复。"""


class UnknownRuleError(ValueError):
    """尝试删除规则库中不存在的规则编号。"""


class InferenceInputError(ValueError):
    """初始事实或删减规则集合的输入格式错误。"""


def _clean_text(value: Any, label: str, error_type: type[Exception] = RuleFormatError) -> str:
    """校验并去除字符串首尾空白。"""
    if not isinstance(value, str):
        raise error_type(f"{label}必须是字符串，实际类型是 {type(value).__name__}。")
    cleaned = value.strip()
    if not cleaned:
        raise error_type(f"{label}不能为空。")
    return cleaned


@dataclass(frozen=True)
class Rule:
    """一条产生式规则： premises（全部满足） => conclusion。"""

    id: str
    premises: Tuple[str, ...]
    conclusion: str
    description: str = ""

    def __post_init__(self) -> None:
        rule_id = _clean_text(self.id, "规则编号")

        raw_premises = self.premises
        if isinstance(raw_premises, (str, bytes, Mapping)):
            raise RuleFormatError(
                f"规则 {rule_id} 的 premises 必须是前提字符串的序列，不能是单个字符串或字典。"
            )
        try:
            premise_items = list(raw_premises)
        except TypeError as exc:
            raise RuleFormatError(f"规则 {rule_id} 的 premises 必须是可迭代的前提集合。") from exc
        if not premise_items:
            raise RuleFormatError(f"规则 {rule_id} 至少需要一个前提。")

        cleaned_premises: List[str] = []
        seen_premises = set()
        for premise in premise_items:
            cleaned = _clean_text(premise, f"规则 {rule_id} 的前提")
            if cleaned not in seen_premises:
                seen_premises.add(cleaned)
                cleaned_premises.append(cleaned)

        conclusion = _clean_text(self.conclusion, f"规则 {rule_id} 的结论")

        description = self.description
        if description is None:
            description = ""
        elif not isinstance(description, str):
            raise RuleFormatError(f"规则 {rule_id} 的 description 必须是字符串。")
        else:
            description = description.strip()

        object.__setattr__(self, "id", rule_id)
        object.__setattr__(self, "premises", tuple(cleaned_premises))
        object.__setattr__(self, "conclusion", conclusion)
        object.__setattr__(self, "description", description)


def normalize_rules(rules: Iterable[Any]) -> Tuple[Rule, ...]:
    """把 Rule / 字典序列统一成不可变规则元组，并检查格式与编号唯一性。

    字典至少包含 id、premises、conclusion，可选 description；其余字段会被忽略。
    原始输入不会被修改。
    """
    if isinstance(rules, (str, bytes, Mapping)):
        raise RuleFormatError("规则库必须是规则序列，不能直接传入字符串、字节串或单个字典。")
    try:
        items = list(rules)
    except TypeError as exc:
        raise RuleFormatError("规则库必须是可迭代的规则序列。") from exc

    normalized: List[Rule] = []
    seen_ids: Dict[str, int] = {}

    for position, item in enumerate(items, start=1):
        if isinstance(item, Rule):
            rule = item
        elif isinstance(item, Mapping):
            missing = [key for key in ("id", "premises", "conclusion") if key not in item]
            if missing:
                raise RuleFormatError(
                    f"第 {position} 条规则缺少字段：{'、'.join(missing)}。"
                )
            rule = Rule(
                id=item["id"],
                premises=item["premises"],
                conclusion=item["conclusion"],
                description=item.get("description", ""),
            )
        else:
            raise RuleFormatError(
                f"第 {position} 条规则必须是 Rule 或字典，实际类型是 {type(item).__name__}。"
            )

        if rule.id in seen_ids:
            raise DuplicateRuleError(
                f"规则编号重复：{rule.id}（第 {seen_ids[rule.id]} 条和第 {position} 条）。"
            )
        seen_ids[rule.id] = position
        normalized.append(rule)

    return tuple(normalized)


def normalize_excluded_ids(excluded_ids: Any) -> Tuple[str, ...]:
    """统一“要删除的规则编号”，接受单个字符串或字符串序列，并去重。"""
    if isinstance(excluded_ids, str):
        raw_values = [excluded_ids]
    elif isinstance(excluded_ids, (bytes, Mapping)):
        raise InferenceInputError("要删除的规则编号必须是字符串或字符串序列。")
    else:
        try:
            raw_values = list(excluded_ids)
        except TypeError as exc:
            raise InferenceInputError("要删除的规则编号必须是字符串或字符串序列。") from exc

    result: List[str] = []
    seen = set()
    for index, value in enumerate(raw_values, start=1):
        cleaned = _clean_text(value, f"第 {index} 个待删除规则编号", InferenceInputError)
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return tuple(result)


def exclude_rules(rules: Iterable[Any], excluded_ids: Any) -> Tuple[Rule, ...]:
    """返回删去指定规则后的新规则库，不修改原规则库。

    excluded_ids 可以是一个字符串或字符串序列。若编号不存在则报错，避免拼写错误
    导致“以为删了 R01，实际没删”的假实验。
    """
    normalized = normalize_rules(rules)
    requested = normalize_excluded_ids(excluded_ids)
    known_ids = {rule.id for rule in normalized}
    unknown = [rule_id for rule_id in requested if rule_id not in known_ids]
    if unknown:
        raise UnknownRuleError(
            "规则库中不存在以下要删除的规则编号："
            + "、".join(unknown)
            + "。"
        )
    excluded_set = set(requested)
    return tuple(rule for rule in normalized if rule.id not in excluded_set)


def normalize_facts(facts: Iterable[Any]) -> Tuple[str, ...]:
    """校验初始事实并保持首次出现的顺序去重；不修改原输入。"""
    if isinstance(facts, (str, bytes, Mapping)):
        raise InferenceInputError(
            "初始事实必须是字符串的可迭代对象（如列表或元组），不能直接传入单个字符串。"
        )
    try:
        raw_facts = list(facts)
    except TypeError as exc:
        raise InferenceInputError("初始事实必须是字符串的可迭代对象（如列表或元组）。") from exc

    result: List[str] = []
    seen = set()
    for index, value in enumerate(raw_facts, start=1):
        cleaned = _clean_text(value, f"第 {index} 条初始事实", InferenceInputError)
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return tuple(result)


@dataclass(frozen=True)
class InferenceStep:
    """一次有效触发：第 number 次触发 rule_id，前提全部满足，新增 new_fact。"""

    number: int
    rule_id: str
    premises: Tuple[str, ...]
    new_fact: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "number": self.number,
            "rule_id": self.rule_id,
            "premises": list(self.premises),
            "new_fact": self.new_fact,
        }


@dataclass(frozen=True)
class InferenceResult:
    """一次正向推理的完整结果。"""

    initial_facts: Tuple[str, ...]
    steps: Tuple[InferenceStep, ...]
    final_facts: Tuple[str, ...]
    derived_facts: Tuple[str, ...]
    diagnoses: Tuple[str, ...]

    @property
    def trace(self) -> Tuple[InferenceStep, ...]:
        """steps 的语义化别名。"""
        return self.steps

    @property
    def triggered_rule_ids(self) -> Tuple[str, ...]:
        return tuple(step.rule_id for step in self.steps)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "initial_facts": list(self.initial_facts),
            "steps": [step.to_dict() for step in self.steps],
            "triggered_rules": list(self.triggered_rule_ids),
            "derived_facts": list(self.derived_facts),
            "diagnoses": list(self.diagnoses),
            "final_facts": list(self.final_facts),
        }


def forward_chain(
    rules: Iterable[Any], initial_facts: Iterable[Any]
) -> InferenceResult:
    """从初始事实出发做正向推理，直到不再产生新事实。

    参数
    ----
    rules:
        完整或删减后的规则库；元素可以是 Rule，也可以是含 id/premises/conclusion
        的字典。函数不会修改传入的规则库。
    initial_facts:
        初始事实名称的字符串序列；函数不会修改传入的序列。

    返回
    ----
    InferenceResult:
        - steps：每次有效触发的规则编号、满足的前提、新增事实；
        - derived_facts：本次推理推出的全部新事实（不含初始事实）；
        - diagnoses：终端结论，即已经推出、但没有被本次任何有效触发当作前提继续
          使用的事实。它用于展示诊断结果；若没有推出事实则为空；
        - final_facts：初始事实 + 推出的全部新事实。

    冲突消解
    --------
    同时有多条规则可触发时，每次选择规则库中排在最前的一条，触发后立即加入
    结论并从头扫描。这样结果只取决于规则库顺序和输入事实，不依赖集合遍历顺序。
    """
    normalized_rules = normalize_rules(rules)
    initial = normalize_facts(initial_facts)

    facts_list: List[str] = list(initial)
    known = set(initial)
    steps: List[InferenceStep] = []

    while True:
        chosen: Rule | None = None
        for rule in normalized_rules:
            if rule.conclusion in known:
                # 结论已经成立，不产生新事实，不算一次有效触发。
                continue
            if all(premise in known for premise in rule.premises):
                chosen = rule
                break

        if chosen is None:
            break

        known.add(chosen.conclusion)
        facts_list.append(chosen.conclusion)
        steps.append(
            InferenceStep(
                number=len(steps) + 1,
                rule_id=chosen.id,
                premises=chosen.premises,
                new_fact=chosen.conclusion,
            )
        )

    derived = tuple(facts_list[len(initial) :])
    used_as_premise = set()
    for step in steps:
        used_as_premise.update(step.premises)
    diagnoses = tuple(fact for fact in derived if fact not in used_as_premise)

    return InferenceResult(
        initial_facts=initial,
        steps=tuple(steps),
        final_facts=tuple(facts_list),
        derived_facts=derived,
        diagnoses=diagnoses,
    )


@dataclass(frozen=True)
class ResultDiff:
    """完整规则库结果与删减规则库结果的差异。"""

    rules_only_in_full: Tuple[str, ...]
    rules_only_in_reduced: Tuple[str, ...]
    derived_only_in_full: Tuple[str, ...]
    derived_only_in_reduced: Tuple[str, ...]
    diagnoses_only_in_full: Tuple[str, ...]
    diagnoses_only_in_reduced: Tuple[str, ...]
    trace_changed: bool

    @property
    def facts_changed(self) -> bool:
        return bool(self.derived_only_in_full or self.derived_only_in_reduced)

    @property
    def changed(self) -> bool:
        """规则、推出事实或诊断集合是否发生变化。"""
        return bool(
            self.rules_only_in_full
            or self.rules_only_in_reduced
            or self.derived_only_in_full
            or self.derived_only_in_reduced
            or self.diagnoses_only_in_full
            or self.diagnoses_only_in_reduced
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "changed": self.changed,
            "trace_changed": self.trace_changed,
            "rules_only_in_full": list(self.rules_only_in_full),
            "rules_only_in_reduced": list(self.rules_only_in_reduced),
            "derived_only_in_full": list(self.derived_only_in_full),
            "derived_only_in_reduced": list(self.derived_only_in_reduced),
            "diagnoses_only_in_full": list(self.diagnoses_only_in_full),
            "diagnoses_only_in_reduced": list(self.diagnoses_only_in_reduced),
        }


def _only_in(left: Tuple[str, ...], right: Tuple[str, ...]) -> Tuple[str, ...]:
    right_set = set(right)
    seen = set()
    result: List[str] = []
    for item in left:
        if item not in right_set and item not in seen:
            seen.add(item)
            result.append(item)
    return tuple(result)


def compare_results(full: InferenceResult, reduced: InferenceResult) -> ResultDiff:
    """比较完整规则库与删减规则库在同组初始事实上的运行结果。"""
    if full.initial_facts != reduced.initial_facts:
        raise ValueError("对照实验必须使用同一组初始事实。")
    return ResultDiff(
        rules_only_in_full=_only_in(full.triggered_rule_ids, reduced.triggered_rule_ids),
        rules_only_in_reduced=_only_in(reduced.triggered_rule_ids, full.triggered_rule_ids),
        derived_only_in_full=_only_in(full.derived_facts, reduced.derived_facts),
        derived_only_in_reduced=_only_in(reduced.derived_facts, full.derived_facts),
        diagnoses_only_in_full=_only_in(full.diagnoses, reduced.diagnoses),
        diagnoses_only_in_reduced=_only_in(reduced.diagnoses, full.diagnoses),
        trace_changed=full.steps != reduced.steps,
    )
