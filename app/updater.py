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
  updater.py —— 自动检查更新（社区版 v1.2）
════════════════════════════════════════════════════════════
【职责】
  每天首次启动时静默问一次 GitHub：有没有比本机更新的正式版。
  只读一个 JSON（releases/latest），有新版才让界面提示。

【红线（改代码时别破）】
  · 绝不自动下载、绝不替换任何文件——只提示 + 给发布页链接。
  · 开关关闭时调用方直接 return，一个字节都不发。
  · 任何网络失败都静默返回 None，不弹窗、不报错、不重试。
  · 不上传任何本机信息：请求里只有程序名/版本号（User-Agent，必须
    ASCII——HTTP 头按 latin-1 编码，带中文会让 urllib 当场抛编码错误，
    更新检查静默全线失效；v1.2.0/v1.2.1 就栽在这，线上没成功请求过一次）。

【为什么 tag 要剥前缀】
  Release 的 tag 是大写 V（V1.2.0），而 APP_VERSION 是 1.2.0（无前缀）。
  不剥前缀直接比，"V1.2.0" 永远大于 "1.2.0" → 每次启动都误报新版。

【对外接口】
  should_check(state, today) -> bool     今天该不该查（开关 + 每日一次）
  parse_version(text) -> tuple | None    "V1.2.0" → (1, 2, 0)
  is_newer(tag, current) -> bool         语义化版本比较
  fetch_latest(timeout) -> dict | None   取最新正式版（失败 None）
  check(timeout) -> dict | None          有新版返回 {latest, current, url}
"""
import json
import urllib.request

import config

API_URL = ("https://api.github.com/repos/EnoTZ-2009/"
           "spidersilk-community/releases/latest")
RELEASES_PAGE = "https://github.com/EnoTZ-2009/spidersilk-community/releases"
TIMEOUT = 8


def should_check(state: dict, today: str) -> bool:
    """今天该不该发起检查：开关关闭 → 不查；今天已查过 → 不查。"""
    if not state.get("update_check", True):
        return False
    return state.get("update_checked_on") != today


def parse_version(text):
    """版本串 → (major, minor, patch)；认不出返回 None。
    剥掉 v/V 前缀与 -beta / +build 后缀：'V1.2.0' / 'v1.2' / '1.2.0-beta'。"""
    s = (text or "").strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    s = s.split("-", 1)[0].split("+", 1)[0]
    parts = s.split(".")
    if not parts or len(parts) > 3:
        return None
    nums = []
    for p in parts:
        if not p.isdigit():
            return None
        nums.append(int(p))
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def is_newer(tag: str, current: str = "") -> bool:
    """tag 是否比 current 新；任一方认不出 → False（宁可不提示也不误报）。"""
    lat = parse_version(tag)
    cur = parse_version(current or config.APP_VERSION)
    if lat is None or cur is None:
        return False
    return lat > cur


def _user_agent():
    """请求 User-Agent（必须 ASCII，v1.2.2 修复）：
    v1.2.0/v1.2.1 用中文 APP_NAME 拼 UA，urllib 按 latin-1 编码 HTTP 头
    当场抛 UnicodeEncodeError 且被静默吞掉——自动检查更新在所有用户
    机器上从未成功过。品牌名用 ASCII 转写，只保留版本号。"""
    return f"SpiderSilk-Community/{config.APP_VERSION}"


def fetch_latest(timeout: int = TIMEOUT):
    """取 GitHub 最新正式版：{'tag', 'url'}；超时/断网/格式不对一律 None。"""
    req = urllib.request.Request(API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": _user_agent(),
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    tag = (data.get("tag_name") or "").strip()
    if not tag:
        return None
    return {"tag": tag, "url": data.get("html_url") or RELEASES_PAGE}


def check(timeout: int = TIMEOUT):
    """有新版 → {'latest': tag, 'current': 本机版本, 'url': 发布页}；否则 None。"""
    rel = fetch_latest(timeout)
    if not rel or not is_newer(rel["tag"]):
        return None
    return {"latest": rel["tag"], "current": config.APP_VERSION,
            "url": rel["url"]}
