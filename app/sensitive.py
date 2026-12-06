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
 sensitive.py —— 发布前敏感词体检（纯本地，不联网）
════════════════════════════════════════════════════════════
【职责】
  扫描 标题/正文，找出两类风险词并给替换建议：
  · high  高风险：广告法极限词等，建议必改（发布前会弹窗拦截确认）
  · warn  疑似：可能误报（如"最近"里的"最"），提示看上下文

【词表结构】
  DEFAULT_WORDS = {类别: {词: 建议}}，内置克制版词表（只收录高频词，
  避免误伤正常表达）。用户可在数据目录 sensitive_custom.json 自定义：
  {"词": {"category": "自定义", "level": "high/warn", "tip": "建议"}}

【对外接口】
  check(text) → [ {word, category, level, tip, count}, ... ]
  按首次出现顺序返回，count 为出现次数
"""
import json
import os
import re

import config

CUSTOM_PATH = os.path.join(config.DATA_DIR, "sensitive_custom.json")

# ── 内置词表（克制的常见集，误报率优先） ──
DEFAULT_WORDS = {
    "广告法极限词": {
        "最好":     "改为「很好/不错」",
        "最佳":     "改为「优选/不错」",
        "最强":     "改为「很强」",
        "最优秀":   "改为「优秀」",
        "最先进":   "改为「先进」",
        "最高级":   "改为「高级」",
        "第一品牌": "改为「知名品牌」",
        "第一名":   "改为「名列前茅」",
        "行业第一": "改为「行业领先」",
        "顶级":     "改为「高档/优质」",
        "顶尖":     "改为「一流」",
        "绝对":     "改为「确实/相当」",
        "100%":     "改为「绝大多数情况」",
        "百分百":   "改为「几乎全部」",
        "国家级":   "删除或改为「官方」",
        "世界级":   "改为「国际知名」",
        "全网最低": "改为「价格实惠」",
        "史上最低": "改为「近期低价」",
        "独家":     "改为「特别」",
        "首个":     "改为「较早推出」",
        "唯一":     "改为「少见/罕见」",
    },
    "导流营销词": {
        "加微信":   "平台严查站外导流，建议删除",
        "加V":     "易被判导流，建议删除",
        "加威":     "谐音导流，建议删除",
        "私聊转账": "高风险词，建议删除",
        "扫码进群": "易被判违规导流，建议删除",
        "点击链接": "外链易限流，建议删或改站内",
        "免费领取": "营销敏感词，建议改为「留言领取」",
    },
}

# warn 级：单字极限词最容易误伤（"最近""最终"），单独放疑似区
WARN_WORDS = {
    "极限词·疑似": {
        "史上最":   "看上下文，广告语境必改",
        "全世界最": "看上下文，广告语境必改",
        "独家秘方": "涉医疗宣传风险，建议删除",
    },
}


def _load_custom() -> dict:
    """读取用户自定义词表，格式不对则忽略"""
    try:
        if os.path.isfile(CUSTOM_PATH):
            with open(CUSTOM_PATH, encoding="utf-8") as fp:
                d = json.load(fp)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def check(text: str) -> list:
    """体检入口：返回 [{word, category, level, tip, count}, ...]
    level: "high"（高风险，发布前拦截确认） / "warn"（疑似，仅提示）"""
    text = text or ""
    findings = {}
    order = []

    def _scan(word, category, level, tip):
        if not word:
            return
        n = text.count(word) if len(word) == 1 else len(re.findall(re.escape(word), text))
        if n > 0:
            if word not in findings:
                order.append(word)
            findings[word] = {
                "word": word, "category": category,
                "level": level, "tip": tip, "count": n,
            }

    for cat, words in DEFAULT_WORDS.items():
        for w, tip in words.items():
            _scan(w, cat, "high", tip)
    for cat, words in WARN_WORDS.items():
        for w, tip in words.items():
            _scan(w, cat, "warn", tip)

    # 用户自定义词表合并（level 缺省 high）
    for w, meta in _load_custom().items():
        if isinstance(meta, dict):
            _scan(w, meta.get("category", "自定义"),
                  meta.get("level", "high"), meta.get("tip", "自定义风险词"))
        else:
            _scan(w, "自定义", "high", "自定义风险词")

    return [findings[w] for w in order]


def summarize(findings: list) -> str:
    """体检结果的一句话摘要（日志/弹窗用）"""
    high = [f for f in findings if f["level"] == "high"]
    warn = [f for f in findings if f["level"] == "warn"]
    parts = []
    if high:
        parts.append(f"高风险 {len(high)} 处（" +
                     "、".join(f["word"] for f in high[:8]) +
                     ("等" if len(high) > 8 else "") + "）")
    if warn:
        parts.append(f"疑似 {len(warn)} 处（" +
                     "、".join(f["word"] for f in warn[:8]) + "）")
    return "；".join(parts) if parts else "未发现风险词 ✅"


def write_custom_template_if_absent():
    """首次使用时生成自定义词表示例文件（带注释性字段）"""
    if os.path.isfile(CUSTOM_PATH):
        return
    try:
        with open(CUSTOM_PATH, "w", encoding="utf-8") as fp:
            json.dump({
                "_说明": "自定义敏感词表：{词: {category, level(high/warn), tip}}",
                "稳赚不赔": {"category": "自定义·金融风险", "level": "high",
                            "tip": "金融夸张宣传，建议删除"},
            }, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass
