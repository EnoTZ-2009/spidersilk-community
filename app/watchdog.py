# -*- coding: utf-8 -*-
# ═══ 版权声明 ═══════════════════════════════════════════
# Copyright (C) 2026 EnoTZ-2009 · 开源协议 GPL-3.0
# 本文件为「蜘蛛丝社区版」源码：分发或衍生须同样以 GPL-3.0 开源，
# 且不得删除本版权声明；完整条款见仓库根目录 LICENSE。
# 版权溯源指纹：SSCM-9F3A-C4E8-7B21（防套作标记）
# ═══════════════════════════════════════════════════════

__copyright__ = "Copyright (C) 2026 EnoTZ-2009 · GPL-3.0 · SSCM-9F3A-C4E8-7B21"

"""
════════════════════════════════════════════════════════════
 watchdog.py —— 平台状态看门狗（防邮件轰炸的状态机）
════════════════════════════════════════════════════════════
【职责】
  记录每个平台的登录状态（platform_state.json，只存本机），
  判断"这次状态变化要不要发邮件"。

【状态机规则（自测2/9会验证全部9种场景）】
  1. 首见平台（状态未知）          → 不预警（避免第一次使用就轰炸）
  2. 从未成功登录过的平台失效       → 一直沉默，只显示在界面横幅
  3. 正常 → 失效                   → 发预警邮件
  4. 失效持续中（24小时内）         → 沉默（不重复发）
  5. 失效持续超24小时              → 补发一次提醒
  6. 失效 → 恢复（没登录过操作）    → 发恢复通知邮件

【对外接口】
  evaluate(states, name映射) → (需预警的平台名列表, 已恢复的平台名列表)
  current_status()           → {平台key: True/False} 供界面显示
"""
import json
import os
import time

import config

STATE_PATH = os.path.join(config.DATA_DIR, "platform_state.json")
RE_ALERT_SEC = 24 * 3600     # 持续失效时的补发间隔（24小时）


def _load() -> dict:
    """读取状态文件；不存在/损坏时返回全新结构"""
    try:
        if os.path.isfile(STATE_PATH):
            with open(STATE_PATH, encoding="utf-8") as fp:
                d = json.load(fp)
            if isinstance(d, dict):
                d.setdefault("status", {})      # {平台key: True/False} 当前状态
                d.setdefault("last_alert", {})  # {平台key: 上次发预警的时间戳}
                return d
    except Exception:
        pass
    return {"status": {}, "last_alert": {}}


def _save(d: dict):
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as fp:
            json.dump(d, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


def evaluate(states: dict, platform_names: dict):
    """输入 {key: 是否已登录}，内部记录状态并给出应发预警/恢复通知的平台名列表。

    返回 (to_alert_names, recovered_names)
    """
    d = _load()
    prev = d["status"]
    last_alert = d["last_alert"]
    now = time.time()
    to_alert, recovered = [], []

    for key, ok in states.items():
        was = prev.get(key)
        if ok:
            if was is False:
                recovered.append(platform_names.get(key, key))
            prev[key] = True
            if key in last_alert:
                # 已恢复，清掉计时，下次失效重新按新失效处理
                last_alert.pop(key, None)
            continue
        # 当前失效
        prev[key] = False
        if was is None:
            continue                      # 从未记录过（首次使用），不预警
        if was is True:
            to_alert.append(platform_names.get(key, key))
            last_alert[key] = now
        elif key in last_alert and now - last_alert[key] >= RE_ALERT_SEC:
            # 只有之前正常过（发过预警）的平台，才在持续失效 24h 后补发提醒；
            # 从未正常登录过的平台保持沉默，只通过首页横幅提示
            to_alert.append(platform_names.get(key, key))
            last_alert[key] = now

    d["status"] = prev
    d["last_alert"] = last_alert
    _save(d)
    return to_alert, recovered


def current_status() -> dict:
    """读取已记录的状态（供界面显示），{key: True/False}"""
    return dict(_load()["status"])
