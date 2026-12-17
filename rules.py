"""计算机故障诊断知识库（成员 1 交付）。

本文件只保存产生式规则和事实字典，不包含推理过程。
约定：

* 每条规则是一个字典，字段为 id / category / name / premises / conclusion /
  conclusion_type / advice；
* premises 是元组，只有全部前提都已在事实集合中，规则才可触发；
* 规则只使用肯定前提，不实现否定、模糊推理或冲突消解；
* conclusion_type 为“中间事实”的结论还需要下游规则继续推理，
  为“诊断结论”的结论才是最终诊断。

供成员 2、成员 3 使用的稳定接口：

    from rules import RULES, DELETION_RULE_ID, rules_without

    full_rules = RULES
    reduced_rules = rules_without(DELETION_RULE_ID)  # 删除 R01，原规则库不变

两次推理必须使用同一组初始事实；rules_without 返回新的元组，不修改 RULES。
"""

from __future__ import annotations

from typing import Literal, TypedDict, cast


Category = Literal["无法开机", "运行卡顿", "网络连接异常"]
ConclusionType = Literal["中间事实", "诊断结论"]


class Rule(TypedDict):
    """一条产生式规则的数据结构。"""

    id: str
    category: Category
    name: str
    premises: tuple[str, ...]
    conclusion: str
    conclusion_type: ConclusionType
    advice: str


# 供对照实验和报告引用的常量。
DELETION_RULE_ID = "R01"
KEY_INTERMEDIATE_FACT = "疑似供电异常"


RULES: tuple[Rule, ...] = (
    # ------------------------- 无法开机（R01～R04） -------------------------
    {
        "id": "R01",
        "category": "无法开机",
        "name": "供电异常初判",
        "premises": ("按下电源键无反应", "电源指示灯不亮"),
        "conclusion": "疑似供电异常",
        "conclusion_type": "中间事实",
        "advice": "先检查市电插座、电源开关和电源线连接；断电后再检查机箱内部供电接口。",
    },
    {
        "id": "R02",
        "category": "无法开机",
        "name": "供电系统故障判定",
        "premises": ("疑似供电异常", "电源风扇不转"),
        "conclusion": "供电系统故障",
        "conclusion_type": "诊断结论",
        "advice": "检查电源线、插座及电源供应器；可用已知良好的电源替换测试，确认故障后更换。",
    },
    {
        "id": "R03",
        "category": "无法开机",
        "name": "显示输出链路故障判定",
        "premises": ("机箱风扇正常转动", "屏幕无显示", "键盘指示灯可切换"),
        "conclusion": "显示输出链路故障",
        "conclusion_type": "诊断结论",
        "advice": "检查显示器电源和输入源，重新插紧或更换视频线；必要时用替换法检查显卡输出接口。",
    },
    {
        "id": "R04",
        "category": "无法开机",
        "name": "内存自检异常判定",
        "premises": ("机箱风扇正常转动", "开机时蜂鸣器连续报警", "屏幕无显示"),
        "conclusion": "内存自检异常",
        "conclusion_type": "诊断结论",
        "advice": "断电后重新插紧内存条并清洁金手指，必要时逐条替换内存测试。",
    },
    # ------------------------- 运行卡顿（R05～R08） -------------------------
    {
        "id": "R05",
        "category": "运行卡顿",
        "name": "CPU过热降频判定",
        "premises": (
            "CPU温度持续高于90℃",
            "CPU风扇转速接近最高值",
            "CPU运行频率低于基础频率",
        ),
        "conclusion": "CPU过热降频",
        "conclusion_type": "诊断结论",
        "advice": "清理散热器灰尘，检查CPU风扇、硅脂和散热器扣具；恢复正常温度后复测。",
    },
    {
        "id": "R06",
        "category": "运行卡顿",
        "name": "内存不足导致频繁换页判定",
        "premises": (
            "内存使用率持续高于90%",
            "页面文件读写持续频繁",
            "CPU占用率低于30%",
        ),
        "conclusion": "内存不足导致频繁换页",
        "conclusion_type": "诊断结论",
        "advice": "关闭高内存占用的程序和浏览器标签页，检查后台进程；若仍频繁发生，再评估增加内存。",
    },
    {
        "id": "R07",
        "category": "运行卡顿",
        "name": "系统盘空间不足导致I/O瓶颈判定",
        "premises": (
            "系统盘可用空间低于10%",
            "系统盘活动时间持续高于95%",
            "系统盘读写速度明显下降",
        ),
        "conclusion": "系统盘空间不足导致I/O瓶颈",
        "conclusion_type": "诊断结论",
        "advice": "清理临时文件、回收站和大文件，确保系统盘保留足够可用空间；同时检查磁盘健康状态。",
    },
    {
        "id": "R08",
        "category": "运行卡顿",
        "name": "启动项过多导致后台负载过高判定",
        "premises": (
            "开机启动项数量明显偏多",
            "关闭全部前台程序后系统仍然卡顿",
            "空闲时CPU占用率持续高于50%",
        ),
        "conclusion": "启动项过多导致后台负载过高",
        "conclusion_type": "诊断结论",
        "advice": "在任务管理器或系统设置中禁用不必要的开机启动项和常驻后台程序，重启后复测。",
    },
    # ------------------------ 网络连接异常（R09～R12） ------------------------
    {
        "id": "R09",
        "category": "网络连接异常",
        "name": "DHCP自动获取失败判定",
        "premises": (
            "设备管理器显示网络适配器已启用",
            "IPv4地址设置为自动获取",
            "IPv4地址以169.254开头",
        ),
        "conclusion": "DHCP自动获取失败",
        "conclusion_type": "诊断结论",
        "advice": "检查路由器或DHCP服务是否正常，重新连接网络并执行 ipconfig /renew；必要时重启路由器。",
    },
    {
        "id": "R10",
        "category": "网络连接异常",
        "name": "DNS解析故障判定",
        "premises": ("可ping通公网IP地址", "无法通过域名打开网页"),
        "conclusion": "DNS解析故障",
        "conclusion_type": "诊断结论",
        "advice": "检查DNS服务器设置，可临时改用可信的公共DNS，并执行 ipconfig /flushdns 后重试。",
    },
    {
        "id": "R11",
        "category": "网络连接异常",
        "name": "网络适配器被禁用判定",
        "premises": ("设备管理器显示网络适配器被禁用", "网络连接图标显示红叉"),
        "conclusion": "网络适配器被禁用",
        "conclusion_type": "诊断结论",
        "advice": "在设备管理器中启用该网络适配器，然后重新检查网络连接。",
    },
    {
        "id": "R12",
        "category": "网络连接异常",
        "name": "本地物理链路故障判定",
        "premises": (
            "网络连接图标显示红叉",
            "网线两端已正确插入",
            "网卡接口指示灯不亮",
            "设备管理器显示网络适配器已启用",
        ),
        "conclusion": "本地物理链路故障",
        "conclusion_type": "诊断结论",
        "advice": "重新插拔网线并更换网口或网线测试；若指示灯仍不亮，再检查网卡和路由器端口。",
    },
)


# 事实字典：前 28 项是可由模拟案例直接给出的观察事实；
# 后 12 项是规则推出的结论，其中只有“疑似供电异常”是中间事实。
OBSERVATION_DEFINITIONS: dict[str, str] = {
    # 无法开机
    "按下电源键无反应": "按下主机电源键后，主机没有任何启动反应。",
    "电源指示灯不亮": "按下开机键后，电源指示灯不亮。",
    "电源风扇不转": "开机时电源供应器风扇不转动。",
    "机箱风扇正常转动": "按下开机键后，机箱风扇能够正常转动。",
    "屏幕无显示": "开机后显示器没有画面输出。",
    "键盘指示灯可切换": "开机后按 Caps Lock 或 Num Lock，键盘指示灯能正常亮灭切换。",
    "开机时蜂鸣器连续报警": "开机自检阶段主板蜂鸣器持续发出报警声。",
    # 运行卡顿
    "CPU温度持续高于90℃": "一段时间内 CPU 温度持续高于 90℃。",
    "CPU风扇转速接近最高值": "CPU 风扇转速接近其可达到的最高值。",
    "CPU运行频率低于基础频率": "CPU 的实际运行频率低于其基础频率。",
    "内存使用率持续高于90%": "一段时间内内存使用率持续高于 90%。",
    "页面文件读写持续频繁": "系统持续、频繁地读写页面文件。",
    "CPU占用率低于30%": "卡顿发生时 CPU 占用率低于 30%。",
    "系统盘可用空间低于10%": "安装操作系统的系统盘可用空间低于总容量的 10%。",
    "系统盘活动时间持续高于95%": "一段时间内系统盘的活动时间百分比持续高于 95%。",
    "系统盘读写速度明显下降": "系统盘的读写速度明显低于其正常水平。",
    "开机启动项数量明显偏多": "开机自动启动的程序数量明显多于正常水平。",
    "关闭全部前台程序后系统仍然卡顿": "关闭所有前台应用后，系统依然明显卡顿。",
    "空闲时CPU占用率持续高于50%": "没有运行前台程序时，CPU 占用率仍持续高于 50%。",
    # 网络连接异常
    "设备管理器显示网络适配器已启用": "设备管理器中对应的网络适配器处于已启用状态。",
    "IPv4地址设置为自动获取": "该网络连接的 IPv4 地址配置为自动获取。",
    "IPv4地址以169.254开头": "该网络连接获得的 IPv4 地址以 169.254 开头。",
    "可ping通公网IP地址": "可以成功 ping 通一个公网 IP 地址。",
    "无法通过域名打开网页": "使用域名访问网站时网页无法打开。",
    "设备管理器显示网络适配器被禁用": "设备管理器中对应的网络适配器处于被禁用状态。",
    "网络连接图标显示红叉": "系统任务栏的网络连接图标显示红叉。",
    "网线两端已正确插入": "网线已正确插入本机网口和路由器（或交换机）端口。",
    "网卡接口指示灯不亮": "插好网线后，网卡接口上的指示灯不亮。",
}


INFERRED_DEFINITIONS: dict[str, str] = {
    "疑似供电异常": "根据启动反应和电源指示灯状态得到的供电问题初步判断，是需要继续推理的中间事实。",
    "供电系统故障": "供电链路（市电输入、电源线、电源供应器或相关接口）存在故障。",
    "显示输出链路故障": "主机已通电，但显示输出链路（显示器、视频线或显卡输出接口等）存在故障。",
    "内存自检异常": "开机自检阶段内存检测未通过，可能存在内存接触不良或内存条故障。",
    "CPU过热降频": "CPU 温度过高触发保护，运行频率低于基础频率。",
    "内存不足导致频繁换页": "物理内存不足，系统频繁使用页面文件并因此出现运行卡顿。",
    "系统盘空间不足导致I/O瓶颈": "系统盘可用空间过低并伴随持续高磁盘活动，读写性能明显下降。",
    "启动项过多导致后台负载过高": "开机启动项和常驻后台程序过多，空闲时仍持续占用 CPU 并造成卡顿。",
    "DHCP自动获取失败": "适配器已启用并设置为自动获取 IP，却获得 169.254 开头的地址，未能从 DHCP 服务器取得有效地址。",
    "DNS解析故障": "公网 IP 可达但无法通过域名访问网页，域名解析环节存在故障。",
    "网络适配器被禁用": "网络适配器在设备管理器中被禁用，导致网络连接不可用。",
    "本地物理链路故障": "网卡已启用且网线已插入，但网络连接显示红叉且接口指示灯不亮，本地物理链路存在故障。",
}

FACT_DEFINITIONS: dict[str, str] = {
    **OBSERVATION_DEFINITIONS,
    **INFERRED_DEFINITIONS,
}

# 名称集合均由同一份规则数据派生，避免手工维护多个版本时出现不一致。
RULE_IDS: tuple[str, ...] = tuple(rule["id"] for rule in RULES)
OBSERVATION_FACTS: tuple[str, ...] = tuple(OBSERVATION_DEFINITIONS)
INFERRED_FACTS: tuple[str, ...] = tuple(INFERRED_DEFINITIONS)
INTERMEDIATE_FACTS: frozenset[str] = frozenset(
    rule["conclusion"] for rule in RULES if rule["conclusion_type"] == "中间事实"
)
FINAL_DIAGNOSES: frozenset[str] = frozenset(
    rule["conclusion"] for rule in RULES if rule["conclusion_type"] == "诊断结论"
)


def rules_without(rule_id: str) -> tuple[Rule, ...]:
    """返回独立删去指定编号后的新规则库，不修改模块中的 RULES。

    参数 rule_id 必须是 R01～R12 中的一个；未知编号会触发 ValueError，
    这样删减规则时写错编号不会被静默忽略。
    """

    if rule_id not in RULE_IDS:
        raise ValueError(f"未知规则编号：{rule_id!r}；可用编号：{', '.join(RULE_IDS)}")
    return tuple(cast(Rule, dict(rule)) for rule in RULES if rule["id"] != rule_id)
