# -*- coding: utf-8 -*-
# ═══ 版权声明 ═══════════════════════════════════════════
# Copyright (C) 2026 EnoTZ-2009 · 开源协议 GPL-3.0
# 本文件为「蜘蛛丝社区版」源码：分发或衍生须同样以 GPL-3.0 开源，
# 且不得删除本版权声明；完整条款见仓库根目录 LICENSE。
# 版权溯源指纹：SSCM-9F3A-C4E8-7B21（防套作标记）
# ═══════════════════════════════════════════════════════
"""
integrity.py —— 版权关键区自校验（防套作·反向宣示）【社区版】

【设计理念】（为什么"校验失败也不锁死程序"）
  · 校验目标只锁"版权区"：版权头文本 / 溯源指纹 / 作者署名。
    业务代码随便改（这正是 GPL 给社区的修改自由）——版权不能碰。
  · 校验失败 → 不禁用、不退出，而是「反向宣示」：
    弹窗 + 启动日志 + 诊断包都大声说"版权信息被移除，原作者是谁、
    官方仓库在哪"。套作者删版权 = 每次启动替原作者打广告；
    保留版权 = 替原作者署名卖货。两头原作者都不亏。
  · GPL 合规：本模块不限制任何人运行/修改程序，只多说了一段话。

【校验层次】（源码 / EXE 双形态都有效）
  ① 模块常量：20 个模块各带 __copyright__ 常量（含主指纹），
     逐一比对期望值——批量改写的套作者极易漏掉一两处。
  ② config 署名：APP_AUTHOR / APP_HOMEPAGE / SPIDERSILK_FP。
  ③ 源码形态额外读文件头：每个 .py 头部 15 行内须有版权行与指纹行
     （EXE 里没有 .py 文件，此层自动跳过）。

【对外接口】
  verify() -> (ok: bool, issues: list[str])   全部校验，返回问题清单
  copyright_section() -> str                 诊断报告用的「版权区校验」段
"""
import importlib
import os
import sys

import config

# ── 版权关键文本（期望值：所有模块常量必须与此完全一致）──
# 套作者要过校验，就得把 20 处常量 + config + 文件头全部同步改干净；
# 漏任何一处 → verify() 失败 → 每次启动反向宣示原作者。
CR_TEXT = "Copyright (C) 2026 EnoTZ-2009 · GPL-3.0 · SSCM-9F3A-C4E8-7B21"

# 被保护的模块清单（= app/ 下全部业务模块；新增模块记得加进来）
PROTECTED_MODULES = [
    "config", "platforms", "engine", "helpers", "main_qt", "qwin_extra",
    "qtheme", "richtext", "clipboardimg", "sensitive", "snippet",
    "hotspot", "mailer", "watchdog", "uistate", "updater", "diagnostics",
    "main", "selftest", "integrity",
]

# config 里署名/指纹相关的关键属性（属性名 → 期望值）
CONFIG_EXPECT = {
    "APP_AUTHOR": "EnoTZ-2009",
    "APP_HOMEPAGE": "https://github.com/EnoTZ-2009/spidersilk-community",
    "SPIDERSILK_FP": "SSCM-9F3A-C4E8-7B21",
    "APP_LICENSE": "GPL-3.0",
}


def _check_modules(issues):
    """① 模块常量层：逐个 import 检查 __copyright__（EXE 内同样有效，
    因为字符串常量编译进 PYZ 后仍存在）。
    注意：入口脚本 main.py 在 EXE 里以 __main__ 身份运行、
    import 不到 "main"，故用 sys.modules 双路取（源码/EXE 都覆盖）。"""
    for name in PROTECTED_MODULES:
        try:
            if name == "main":
                mod = sys.modules.get("main") or sys.modules.get("__main__")
            else:
                mod = importlib.import_module(name)
            got = getattr(mod, "__copyright__", "")
            if got != CR_TEXT:
                issues.append(
                    f"模块 {name} 的版权常量缺失或不符"
                    + (f"（实际值：{got[:40]}…）" if got else "（未定义）"))
        except Exception as e:                       # 模块本身坏了也算异常项
            issues.append(f"模块 {name} 导入失败：{type(e).__name__}")


def _check_config(issues):
    """② config 署名层：作者/仓库地址/指纹/协议 四项期望值比对"""
    for attr, want in CONFIG_EXPECT.items():
        got = getattr(config, attr, "")
        if got != want:
            issues.append(
                f"config.{attr} 被改动（期望 {want!r}，实际 {str(got)[:40]!r}）")


def _check_source_headers(issues):
    """③ 源码文件头层：仅源码形态生效（EXE 里没有 .py 文件，跳过）。
    检查每个 .py 头部 15 行内须出现版权行与指纹行——
    贡献者改业务代码不碰文件头，校验不受影响；删版权头即触发。"""
    if config.is_frozen():                          # EXE 形态：无源文件可读
        return
    app_dir = os.path.dirname(os.path.abspath(__file__))
    for fn in sorted(os.listdir(app_dir)):
        if not fn.endswith(".py"):
            continue
        try:
            with open(os.path.join(app_dir, fn), encoding="utf-8-sig") as fp:
                head = fp.read(2000)                # 头部约 2KB 足够
        except Exception:
            continue                                 # 读不动就算了（模块层兜底）
        if "Copyright (C) 2026 EnoTZ-2009" not in head:
            issues.append(f"{fn} 文件头版权行被移除")
        if "SSCM-" not in head:
            issues.append(f"{fn} 文件头溯源指纹被移除")


def verify():
    """完整校验：返回 (是否全部通过, 问题清单)。只读不写、不弹窗、
    不锁死程序——展示策略由调用方（界面/诊断包/自测）自行决定。"""
    issues = []
    _check_modules(issues)
    _check_config(issues)
    _check_source_headers(issues)
    return (len(issues) == 0), issues


def copyright_section():
    """诊断报告用的「版权区校验」段（PASS 时一句话；FAIL 列出缺失清单）"""
    ok, issues = verify()
    if ok:
        return ("【版权区校验】PASS\n"
                 f"  版权头/指纹/署名完整（{CR_TEXT}）")
    lines = ["【版权区校验】FAIL（版权信息被移除或篡改，共 "
             f"{len(issues)} 处）"]
    lines += [f"  · {i}" for i in issues[:20]]       # 最多列 20 条防刷屏
    lines.append(f"  原作者：EnoTZ-2009 · GPL-3.0 · "
                 "官方仓库：https://github.com/EnoTZ-2009/spidersilk-community")
    return "\n".join(lines)


# 本模块自身也在保护清单里：__copyright__ 必须与期望值一致
__copyright__ = CR_TEXT
