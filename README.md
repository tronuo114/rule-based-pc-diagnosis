# 基于产生式规则的计算机故障诊断

Python 课程项目：基于产生式规则的计算机故障诊断。

本仓库当前包含“计算机故障诊断”小组中成员 2 的交付：正向推理引擎、可运行的 `main.py`、对照实验入口和测试。

由于开始时目录里没有成员 1 的规则和成员 3 的案例，附了一套**可直接运行、也可整体替换**的联调数据：12 条规则、5 组案例。正式提交前，成员 1 用最终规则表替换 [rules.json](data/rules.json)，成员 3 用最终案例替换 [cases.json](data/cases.json)，程序无需改动。

## 1. 运行方式

环境：Python 3.9 及以上（已在 Python 3.13.14 验证），只用标准库，无需安装依赖。

在当前目录执行：

```powershell
# 复现全部实验：完整规则库运行一次，再删去 R01 运行一次，最后给出逐组对照
python main.py

# 运行 31 个自动化测试
python -m unittest -v

# 把实际运行记录导出为 JSON，交给成员 3 核对、成员 4 写报告
python main.py --format json --output experiment_results.json
```

常用参数：

```powershell
python main.py --rules 我的规则.json --cases 我的案例.json
python main.py --drop R01                 # 默认就是删 R01，可省略
python main.py --drop R01 --drop R02      # 需要删多条时重复使用 --drop
```

不指定 `--drop` 时默认只删除 `R01`；如果最终知识库的关键规则不叫 R01，请用 `--drop` 指定，或者修改 [main.py](main.py) 中的 `DEFAULT_EXCLUDED_RULE_ID`。若删了一个不存在的编号（例如拼错成 `R99`），程序会直接报错并以退出码 2 结束，不会把“没删成”当作实验成功。

## 2. 文件说明

| 文件 | 作用 | 归属 |
| --- | --- | --- |
| [forward_chaining.py](forward_chaining.py) | 规则/事实校验、规则库删减副本、正向推理、结果对照 | **成员 2 核心交付** |
| [main.py](main.py) | 读取 JSON、逐组运行完整版/删减版、打印跟踪与对照、导出 JSON | **成员 2 核心交付** |
| [data/rules.json](data/rules.json) | 12 条示例规则：无法开机、运行卡顿、网络连接异常各 4 条 | 示例，最终由成员 1 替换 |
| [data/cases.json](data/cases.json) | 5 组示例输入与预期结果 | 示例，最终由成员 3 替换/核对 |
| [test_forward_chaining.py](test_forward_chaining.py) | 引擎单元测试：推理链、冲突顺序、循环终止、删减、对照等 | 成员 2 |
| [test_main.py](test_main.py) | 端到端测试：示例数据、`python main.py`、JSON 导出、自定义数据 | 成员 2 |
| [README.md](README.md) | 本交接说明 | 成员 2 |

## 3. 推理算法

核心函数是 `forward_chain(rules, initial_facts)`，完整规则库和删减规则库都调用这同一个函数。

```text
已知事实 = 初始事实（去重，保持首次出现顺序）
重复：
    按规则库顺序，寻找第一条“结论还不存在，且全部前提都已在已知事实中”的规则
    如果找不到：结束
    把该规则的结论加入已知事实，并记录：
        第几次触发、规则编号、满足的全部前提、新增事实
返回：完整触发记录、推出的事实、最终事实
```

实现要点：

- **正向推理**：只从已有事实向前推，不做反向目标分解，也没有否定、置信度或模糊匹配。
- **全部前提才触发**：规则的每个前提都在事实库中才算匹配；缺一个都不触发。
- **结论已存在不算有效触发**：不会重复添加事实，也不会在跟踪记录里出现“新增事实为空”的步骤。其前提仍可被其他规则直接使用。
- **冲突消解固定**：多条规则同时可触发时，每次选规则库中排在最前的一条；触发后立即把结论写回事实库，再从第一条规则重新扫描。结果只取决于规则顺序和输入事实。
- **终止条件**：每一有效步都新增一个此前不存在的事实，事实数量有限，所以必然终止；即使规则首尾成环也不会死循环。
- **中间事实可见**：`steps[i].new_fact` 就是该步新增的事实，它会留在 `final_facts` 中，并可作为后续规则的前提。
- **诊断的定义**：本次推出、且没有被本次任何有效触发当作前提继续使用的“终端结论”。删去关键规则后没有推出事实时，`diagnoses` 为空，输出“未推出诊断”，不会沿用完整版的答案。
- **输入不被修改**：`exclude_rules` 返回新的规则元组，原规则库保留；初始事实列表也不会被改动，因此同一组输入可以重复对照。

## 4. 成员 3/4 可直接调用的接口

```python
from forward_chaining import forward_chain, exclude_rules
from main import load_rules, load_cases, run_experiments

rules = load_rules("data/rules.json")          # 完整规则库（12 条示例）
cases = load_cases("data/cases.json")          # 5 组案例
report = run_experiments(rules, cases, ["R01"])  # 同一输入，完整版 vs 删减版

for run in report.runs:
    print(run.case.id, run.case.name)
    for step in run.full.steps:
        print(step.number, step.rule_id, step.premises, step.new_fact)
    print("完整版诊断：", run.full.diagnoses)
    print("删减版诊断：", run.reduced.diagnoses)
    print("仅有完整版推出的规则：", run.diff.rules_only_in_full)
    print("仅有完整版推出的事实：", run.diff.derived_only_in_full)

data = report.to_dict()   # 可直接给 json.dumps(..., ensure_ascii=False)
```

`forward_chain` 也可以单独使用，`rules` 可以是 `Rule` 对象列表，也可以是字典列表：

```python
from forward_chaining import forward_chain

rules = [
    {"id": "R01", "premises": ["A", "B"], "conclusion": "C"},
    {"id": "R02", "premises": ["C"], "conclusion": "D"},
]
result = forward_chain(rules, ["A", "B"])
assert result.triggered_rule_ids == ("R01", "R02")
assert result.derived_facts == ("C", "D")
assert result.diagnoses == ("D",)
```

### 返回对象字段

`InferenceResult`：

| 字段 | 含义 |
| --- | --- |
| `initial_facts` | 规范化后的初始事实元组 |
| `steps` | 每次有效触发组成的元组，每步含 `number`、`rule_id`、`premises`、`new_fact` |
| `triggered_rule_ids` | 只取规则编号的元组，例如 `("R01", "R02")` |
| `final_facts` | 初始事实 + 推出的新事实 |
| `derived_facts` | 本次推出的全部新事实（不含初始事实） |
| `diagnoses` | 终端结论元组；没有推出事实时为空元组 |

`ResultDiff`（删减前后差异）：

- `rules_only_in_full` / `rules_only_in_reduced`：仅在其中一版触发的规则编号。
- `derived_only_in_full` / `derived_only_in_reduced`：仅在其中一版推出的事实。
- `diagnoses_only_in_full` / `diagnoses_only_in_reduced`：仅在其中一版出现的诊断。
- `changed`：上述集合是否有变化；`trace_changed`：触发步骤序列是否不同；`facts_changed`：推出事实集合是否不同。

`run_experiments` 返回的 `ExperimentReport` 还提供 `affected_case_ids`、`to_dict()`，JSON 中每组案例含 `initial_facts`、`full`、`reduced`、`diff` 四块，完整保留每一步的前提和新增事实。

## 5. 数据文件格式

规则文件是 JSON 数组，每条规则至少包含 `id`、`premises`、`conclusion`：

```json
{
  "id": "R01",
  "premises": ["按下电源键无反应", "电源指示灯不亮"],
  "conclusion": "疑似供电异常",
  "description": "可选说明，推理时不使用"
}
```

- `id` 不能重复；`premises` 必须是字符串数组且至少有一个；`conclusion` 是非空字符串。
- 规则库的数组顺序就是冲突消解优先级。
- 同一条规则不要写两个不同结论；需要多结论时拆成多条规则。

案例文件是 JSON 数组：

```json
{
  "id": "C1",
  "name": "案例名称",
  "initial_facts": ["事实一", "事实二"],
  "expected_rules": ["R01", "R02"],
  "expected_diagnosis": ["机箱电源故障"]
}
```

- 程序只读取 `id`、`name`、`initial_facts`；`name` 可省略（默认用 `id`）。
- `expected_rules`、`expected_diagnosis` 等预期字段只是示例/给成员 3 核对用，**程序刻意忽略它们**，只根据规则和初始事实输出实际结果。
- 规则前提、规则结论、案例初始事实必须使用**完全一致**的中文事实名（首尾空格会被去除，中间字词和标点不会自动纠正）。案例可以包含没有规则使用的初始事实，但拼错一个事实名通常就会导致该规则不触发。

## 6. 示例数据实际运行结果

示例知识库的 12 条规则中，无法开机、运行卡顿、网络连接异常各有 4 条。5 组示例全部用同一份 `rules.json` 运行；删减版只把副本中的 R01 去掉。

| 案例 | 完整版实际触发 | 完整版实际诊断 | 删去 R01 后触发 | 删去 R01 后诊断 |
| --- | --- | --- | --- | --- |
| C1 无法开机（机箱电源故障） | R01 -> R02 | 机箱电源故障 | 无 | 未推出诊断 |
| C2 无法开机（外部供电中断） | R01 -> R03 | 外部供电中断 | 无 | 未推出诊断 |
| C3 运行卡顿（内存资源不足） | R05 -> R06 | 内存资源不足 | R05 -> R06 | 内存资源不足 |
| C4 运行卡顿（磁盘性能瓶颈） | R07 | 磁盘性能瓶颈 | R07 | 磁盘性能瓶颈 |
| C5 网络连接异常（IP地址配置故障） | R09 -> R10 | IP地址配置故障 | R09 -> R10 | IP地址配置故障 |

关键链路说明：

- C1：R01 先推出中间事实“疑似供电异常”；R02 的前提“疑似供电异常、市电插座有电”全部满足，再推出“机箱电源故障”。删去 R01 后，“疑似供电异常”不再产生，R02 的前提无法满足，最终没有任何规则触发，诊断从“机箱电源故障”变为“未推出诊断”。
- C2：同样因为缺了 R01 推出的“疑似供电异常”，依赖它的 R03 也无法触发；诊断从“外部供电中断”变为“未推出诊断”。
- C3、C4、C5 的触发链不依赖 R01，删除后过程、事实和诊断都不变。这说明删除关键规则的影响只沿依赖链传播，不会影响无关诊断。
- 示例的 5 组案例实际覆盖 R01、R02、R03、R05、R06、R07、R09、R10 共 8 条规则；R04、R08、R11、R12 未被这 5 组触发，但规则本身已写入知识库。成员 3 若需要覆盖全部规则，可增加或替换案例输入；引擎不需要改。

## 7. 已验证事项

`python -m unittest -v` 共 31 个测试，覆盖：

- 规则对象与字典两种输入；多前提全匹配；缺前提不触发；结论已存在不重复记录。
- R01 -> R02 两级推理链，逐项检查触发规则、满足前提、新增事实和终端诊断。
- 多条规则可触发时按规则库顺序；规则成环时仍能终止。
- 删除 R01 后原完整规则库保持不变；删减规则库由同一个 `forward_chain` 运行。
- 删除编号不存在时报错；重复规则编号、空前提等错误数据被拒绝。
- 示例 12 条规则、5 组案例全量运行，预期规则/诊断逐组一致；C1、C2 受影响，C3-C5 不变。
- 直接执行 `python main.py` 可看到每步前提与新增事实；从其他工作目录运行、导出自定义 JSON 路径也可用；自定义规则/案例文件和错误输入路径有端到端测试。
