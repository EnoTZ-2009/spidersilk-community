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
 uistate.py —— 界面状态记忆（v1.8 体验优化）
════════════════════════════════════════════════════════════
【职责】
  把"用户的使用习惯"保存下来，下次打开自动恢复：
  · 窗口大小/位置（geometry 字符串，如 "1100x870+80+40"）
  · 平台勾选状态（{平台key: 是否勾选}，下次不用重新勾）

【存哪】
  %LOCALAPPDATA%\\SpiderSilk\\ui_state.json（仅本机，无敏感信息）

【对外接口】
  load() -> dict          读状态（损坏/不存在时返回空 dict）
  save(state: dict) -> bool   写状态

【改哪里】
  想再记点别的（比如上次用的发布模式），往 state dict 里加字段，
  GUI 读写都在 app_gui.py 搜 "uistate"。
"""
import json
import os

import config

STATE_PATH = os.path.join(config.DATA_DIR, "ui_state.json")


def load() -> dict:
    """读取界面状态；文件不存在/损坏时返回 {}（界面走默认值，不报错）"""
    try:
        if os.path.isfile(STATE_PATH):
            with open(STATE_PATH, encoding="utf-8") as fp:
                d = json.load(fp)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def save(state: dict) -> bool:
    """保存界面状态（geometry/平台勾选等）。返回是否成功"""
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as fp:
            json.dump(state, fp, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False
