#!/usr/bin/env python3
"""成员 2 交付入口：用完整/删减规则库运行全部案例并打印对照结果。

直接运行（不需要安装第三方库）：
    python main.py
    python main.py --format json --output results.json
    python main.py --rules 我的规则.json --cases 我的案例.json --drop R01
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from forward_chaining import (
    InferenceResult,
    ResultDiff,
    Rule,
    compare_results,
    exclude_rules,
    forward_chain,
    normalize_excluded_ids,
    normalize_facts,
    normalize_rules,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_RULES_PATH = BASE_DIR / "data" / "rules.json"
DEFAULT_CASES_PATH = BASE_DIR / "data" / "cases.json"
DEFAULT_EXCLUDED_RULE_ID = "R01"


@dataclass(frozen=True)
class Case:
    """一组模拟案例的输入。"""

    id: str
    name: str
    initial_facts: Tuple[str, ...]


@dataclass(frozen=True)
class CaseRun:
    """一个案例在完整规则库和删减规则库下的运行记录。"""

    case: Case
    full: InferenceResult
    reduced: InferenceResult
    diff: ResultDiff

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.case.id,
            "name": self.case.name,
            "initial_facts": list(self.case.initial_facts),
            "full": self.full.to_dict(),
            "reduced": self.reduced.to_dict(),
            "diff": self.diff.to_dict(),
        }


@dataclass(frozen=True)
class ExperimentReport:
    """全部对照实验的结果，可直接导出给成员 3/4。"""

    full_rule_count: int
    reduced_rule_count: int
    excluded_rule_ids: Tuple[str, ...]
    runs: Tuple[CaseRun, ...]

    @property
    def affected_case_ids(self) -> Tuple[str, ...]:
        return tuple(
            run.case.id for run in self.runs if run.diff.changed or run.diff.trace_changed
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary": {
                "full_rule_count": self.full_rule_count,
                "reduced_rule_count": self.reduced_rule_count,
                "excluded_rule_ids": list(self.excluded_rule_ids),
                "case_count": len(self.runs),
                "affected_case_ids": list(self.affected_case_ids),
            },
            "cases": [run.to_dict() for run in self.runs],
        }


def _load_json(path: Path) -> Any:
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"无法读取文件 {file_path}：{exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"文件 {file_path} 不是合法 JSON（第 {exc.lineno} 行，第 {exc.colno} 列）：{exc.msg}"
        ) from exc


def load_rules(path: Path) -> Tuple[Rule, ...]:
    """从 UTF-8 JSON 文件加载并校验规则库。"""
    return normalize_rules(_load_json(path))


def load_cases(path: Path) -> Tuple[Case, ...]:
    """从 UTF-8 JSON 文件加载案例；只使用 id、name、initial_facts。

    案例文件里的 expected_rules、expected_diagnosis 等预期字段会被忽略，
    程序只记录实际运行结果，预期与实际的核对由成员 3 完成。
    """
    raw_cases = _load_json(path)
    if not isinstance(raw_cases, list):
        raise ValueError(f"案例文件 {path} 的根节点必须是数组。")

    cases = []
    seen_ids = set()
    for position, raw in enumerate(raw_cases, start=1):
        if not isinstance(raw, Mapping):
            raise ValueError(f"第 {position} 组案例必须是 JSON 对象。")
        missing = [key for key in ("id", "initial_facts") if key not in raw]
        if missing:
            raise ValueError(f"第 {position} 组案例缺少字段：{'、'.join(missing)}。")

        case_id = raw["id"]
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"第 {position} 组案例的 id 必须是非空字符串。")
        case_id = case_id.strip()
        if case_id in seen_ids:
            raise ValueError(f"案例编号重复：{case_id}。")
        seen_ids.add(case_id)

        name = raw.get("name", case_id)
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"第 {position} 组案例的 name 必须是非空字符串。")

        try:
            initial_facts = normalize_facts(raw["initial_facts"])
        except ValueError as exc:
            raise ValueError(f"第 {position} 组案例 {case_id} 的 initial_facts 有误：{exc}") from exc

        cases.append(Case(id=case_id, name=name.strip(), initial_facts=initial_facts))

    if not cases:
        raise ValueError(f"案例文件 {path} 中没有任何案例。")
    return tuple(cases)


def run_experiments(
    rules: Iterable[Any],
    cases: Iterable[Case],
    excluded_rule_ids: Any = (DEFAULT_EXCLUDED_RULE_ID,),
) -> ExperimentReport:
    """对每组案例用同一初始事实分别运行完整规则库与删减副本。

    这是成员 3 可调用的实验入口，也是 main.py 的核心。
    """
    full_rules = normalize_rules(rules)
    excluded_ids = normalize_excluded_ids(excluded_rule_ids)
    # 生成新元组，原规则库保持不变；两者随后共用同一个 forward_chain。
    reduced_rules = exclude_rules(full_rules, excluded_ids)

    case_tuple = tuple(cases)
    runs = []
    for case in case_tuple:
        if not isinstance(case, Case):
            raise TypeError("cases 的元素必须是 Case 对象。")
        full_result = forward_chain(full_rules, case.initial_facts)
        reduced_result = forward_chain(reduced_rules, case.initial_facts)
        diff = compare_results(full_result, reduced_result)
        runs.append(CaseRun(case=case, full=full_result, reduced=reduced_result, diff=diff))

    return ExperimentReport(
        full_rule_count=len(full_rules),
        reduced_rule_count=len(reduced_rules),
        excluded_rule_ids=excluded_ids,
        runs=tuple(runs),
    )


def _join(items: Sequence[str], empty: str = "无") -> str:
    return "、".join(items) if items else empty


def _trigger_text(result: InferenceResult) -> str:
    return " -> ".join(result.triggered_rule_ids) if result.triggered_rule_ids else "无"


def _diagnosis_text(result: InferenceResult) -> str:
    return "、".join(result.diagnoses) if result.diagnoses else "未推出诊断"


def _format_inference(result: InferenceResult, title: str) -> list[str]:
    lines = [title]
    if not result.steps:
        lines.append("  没有规则可触发，未产生新事实。")
    else:
        for step in result.steps:
            lines.append(f"  第 {step.number} 步：触发 {step.rule_id}")
            lines.append(f"          满足前提：{_join(step.premises)}")
            lines.append(f"          新增事实：{step.new_fact}")

    lines.append(f"  触发规则：{_trigger_text(result)}")
    lines.append(f"  推出的新事实：{_join(result.derived_facts)}")
    lines.append(f"  诊断结果（终端结论）：{_diagnosis_text(result)}")
    lines.append(f"  最终事实：{_join(result.final_facts)}")
    return lines


def _format_case_run(
    run: CaseRun,
    full_rule_count: int,
    reduced_rule_count: int,
    excluded_rule_ids: Tuple[str, ...],
) -> list[str]:
    case = run.case
    excluded_text = _join(excluded_rule_ids)
    lines = [
        "=" * 78,
        f"案例 {case.id}：{case.name}",
        "=" * 78,
        f"初始事实（{len(case.initial_facts)} 条）：{_join(case.initial_facts)}",
        "",
    ]
    lines.extend(_format_inference(run.full, f"--- 完整规则库（{full_rule_count} 条） ---"))
    lines.append("")
    lines.extend(
        _format_inference(
            run.reduced,
            f"--- 删减规则库（去掉 {excluded_text} 后剩余 {reduced_rule_count} 条） ---",
        )
    )
    lines.extend(["", "--- 删除前后对照 ---"])
    lines.append(f"  完整版触发规则：{_trigger_text(run.full)}")
    lines.append(f"  删减版触发规则：{_trigger_text(run.reduced)}")

    diff = run.diff
    if not diff.changed and not diff.trace_changed:
        lines.append("  结果未变化：两版触发了相同的规则，推出了相同的事实，诊断也相同。")
        return lines

    lines.append(f"  仅完整版触发的规则：{_join(diff.rules_only_in_full)}")
    lines.append(f"  仅删减版触发的规则：{_join(diff.rules_only_in_reduced)}")
    lines.append(f"  仅完整版推出的事实：{_join(diff.derived_only_in_full)}")
    lines.append(f"  仅删减版推出的事实：{_join(diff.derived_only_in_reduced)}")

    if run.full.diagnoses == run.reduced.diagnoses:
        lines.append(f"  诊断结果：未变化（{_diagnosis_text(run.full)}）")
    else:
        lines.append(
            f"  诊断结果变化：{_diagnosis_text(run.full)} -> {_diagnosis_text(run.reduced)}"
        )

    if diff.trace_changed and not diff.changed:
        lines.append("  触发顺序发生变化，但触发的规则集合、推出事实和诊断集合都相同。")
    return lines


def format_report(report: ExperimentReport) -> str:
    """把实验报告渲染成适合终端和报告附录的纯文本。"""
    lines = [
        "=" * 78,
        "基于产生式规则的计算机故障诊断 - 正向推理实验",
        "=" * 78,
        f"完整规则库：{report.full_rule_count} 条",
        f"删减规则库：删去 {_join(report.excluded_rule_ids)}，剩余 {report.reduced_rule_count} 条",
        f"案例数：{len(report.runs)}",
    ]

    for run in report.runs:
        lines.append("")
        lines.extend(
            _format_case_run(
                run,
                report.full_rule_count,
                report.reduced_rule_count,
                report.excluded_rule_ids,
            )
        )

    lines.extend(["", "=" * 78, "实验汇总", "=" * 78])
    for run in report.runs:
        changed = run.diff.changed or run.diff.trace_changed
        lines.append(f"{run.case.id} {run.case.name}")
        lines.append(
            f"  完整版：触发 {_trigger_text(run.full)}；诊断：{_diagnosis_text(run.full)}"
        )
        lines.append(
            f"  删减版：触发 {_trigger_text(run.reduced)}；诊断：{_diagnosis_text(run.reduced)}"
        )
        lines.append(f"  对照：{'有变化' if changed else '未变化'}")

    affected = report.affected_case_ids
    lines.append("")
    lines.append(f"受影响案例（{len(affected)} 组）：{_join(affected)}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="基于产生式规则的计算机故障诊断：完整规则库与删减规则库对照实验。"
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=DEFAULT_RULES_PATH,
        help=f"规则库 JSON 文件（默认：{DEFAULT_RULES_PATH}）",
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=DEFAULT_CASES_PATH,
        help=f"案例 JSON 文件（默认：{DEFAULT_CASES_PATH}）",
    )
    parser.add_argument(
        "--drop",
        action="append",
        metavar="RULE_ID",
        help="要从副本中删除的规则编号，可重复指定；不指定时默认删除 R01。",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="输出格式：text（默认，逐条跟踪）或 json（便于成员 4 引用）。",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="同时把结果写入指定文件（UTF-8）。",
    )
    return parser


def _use_utf8_when_redirected() -> None:
    """输出到管道/文件时统一用 UTF-8，避免 Windows 默认 GBK 造成乱码。

    直接显示在终端（isatty 为真）时保留终端自身的编码，不改动控制台设置。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None or stream.isatty():
            continue
        try:
            reconfigure(encoding="utf-8")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv: Optional[Sequence[str]] = None) -> int:
    _use_utf8_when_redirected()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        rules = load_rules(args.rules)
        cases = load_cases(args.cases)
        excluded_ids = tuple(args.drop) if args.drop else (DEFAULT_EXCLUDED_RULE_ID,)
        report = run_experiments(rules, cases, excluded_ids)

        if args.format == "json":
            rendered = json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"
        else:
            rendered = format_report(report)

        if args.output is not None:
            output_path = args.output.expanduser()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(rendered, encoding="utf-8")
            if args.format == "json":
                print(f"JSON 实验结果已写入：{output_path}")
            else:
                print(rendered, end="")
                print(f"文本结果已写入：{output_path}")
        else:
            print(rendered, end="")
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
