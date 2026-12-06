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
 hotspot.py —— 热点雷达（多平台热榜聚合，数据层）
════════════════════════════════════════════════════════════
【职责】
  抓取各平台热榜，聚合成统一结构。任何一源失败不影响其他源。

【数据来源（按稳定度排序）】
  百度热搜   官方JSON接口，无需登录，最稳
  B站热门    官方JSON接口，无需登录
  头条热榜   官方JSON接口，无需登录
  微博热搜   官方JSON接口（weibo.com/ajax），多数可用
  知乎热榜   需登录态 → 由 engine 用 headless 浏览器（复用登录Cookie）抓

【统一结构】
  fetch_all(playwright_handle=None) → {
    "items":  { "weibo": [ {"title","hot","url"}, ... ], ... },
    "ok":     [ "weibo", ... ]              # 成功的源
    "errors": { "zhihu": "原因" }            # 失败的源与原因
  }

【关键词订阅】
  KEYWORDS_PATH 存订阅词列表 ["育儿","AI",...]；
  hit(items, keywords) → {word: [命中标题...]} 供界面标亮与邮件提醒。
"""
import json
import os
import re
import urllib.request

import config

KEYWORDS_PATH = os.path.join(config.DATA_DIR, "hot_keywords.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

SOURCE_NAMES = {
    "weibo": "微博热搜", "baidu": "百度热搜", "toutiao": "头条热榜",
    "bilibili": "B站热门", "zhihu": "知乎热榜",
}


# ============================================================
# 关键词订阅（本地存取）
# ============================================================

def load_keywords() -> list:
    """读取订阅关键词列表（小写化；去空白）"""
    try:
        if os.path.isfile(KEYWORDS_PATH):
            with open(KEYWORDS_PATH, encoding="utf-8") as fp:
                d = json.load(fp)
            if isinstance(d, list):
                return [str(k).strip() for k in d if str(k).strip()]
    except Exception:
        pass
    return []


def save_keywords(words: list) -> bool:
    """保存订阅关键词"""
    try:
        with open(KEYWORDS_PATH, "w", encoding="utf-8") as fp:
            json.dump([str(w).strip() for w in words if str(w).strip()],
                      fp, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def hit(items: dict, keywords: list) -> dict:
    """计算关键词命中：{词: [命中的标题...]}（跨全部已抓到的源）"""
    out = {}
    for kw in keywords or []:
        hits = []
        for src, rows in (items or {}).items():
            for r in rows or []:
                if kw.lower() in (r.get("title") or "").lower():
                    hits.append(r.get("title"))
        if hits:
            out[kw] = hits
    return out


# ============================================================
# 各源抓取器（全部返回 [ {title, hot, url}, ... ]）
# ============================================================

def _get_json(url: str, timeout: int = 12, referer: str = None):
    """带 UA（及可选 Referer）请求 JSON（失败抛异常，调用方降级处理）"""
    headers = {
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


def _get_json_with_referer(url: str, referer: str, timeout: int = 12):
    return _get_json(url, timeout=timeout, referer=referer)


def fetch_baidu() -> list:
    """百度热搜（官方接口，无需登录；结构：cards[0].content[0].content 为条目数组）"""
    data = _get_json("https://top.baidu.com/api/board?platform=wise&tab=realtime")
    rows = []
    for c in (data.get("data") or {}).get("cards") or []:
        for entry in c.get("content") or []:
            # 兼容两种层级：直接条目 或 包一层 content 的条目
            inner = entry.get("content") if "content" in entry else [entry]
            for it in inner or []:
                title = re.sub(r"<[^>]+>", "", it.get("word") or "").strip()
                if title:
                    rows.append({
                        "title": title,
                        "hot":  str(it.get("hotScore") or ""),
                        "url":  it.get("url") or "",
                    })
    return rows[:50]


def fetch_toutiao() -> list:
    """头条热榜（官方接口，无需登录）"""
    data = _get_json("https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc")
    rows = []
    for it in (data.get("data") or [])[:50]:
        rows.append({
            "title": it.get("Title") or "",
            "hot":   it.get("HotValue") or "",
            "url":   it.get("Link") or "",
        })
    return rows[:50]


def fetch_bilibili() -> list:
    """B站热门（官方接口，无需登录）"""
    data = _get_json("https://api.bilibili.com/x/web-interface/popular")
    rows = []
    for it in ((data.get("data") or {}).get("list") or [])[:50]:
        stat = it.get("stat") or {}
        rows.append({
            "title": it.get("title") or "",
            "hot":   f"播放{stat.get('view', '?')}",
            "url":   it.get("bvid") and f"https://www.bilibili.com/video/{it['bvid']}" or "",
        })
    return rows[:50]


def fetch_weibo() -> list:
    """微博热搜（官方 ajax 接口；必须带 Referer 否则 403）"""
    data = _get_json_with_referer("https://weibo.com/ajax/side/hotSearch",
                                  "https://weibo.com/")
    realtime = ((data.get("data") or {}).get("realtime") or [])[:50]
    rows = []
    for it in realtime:
        rows.append({
            "title": it.get("note") or it.get("word") or "",
            "hot":   it.get("num") or "",
            "url":   "https://s.weibo.com/weibo?q=" +
                     urllib.request.quote("#" + (it.get("word") or "") + "#"),
        })
    return rows


def fetch_zhihu_with_pw(pw):
    """知乎热榜：需要登录态 → 用 headless 持久化浏览器抓页面文本。
    pw 是 playwright 对象（engine 线程持有）。失败返回 []。"""
    import tempfile
    rows = []
    ctx = None
    try:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=config.PROFILE_DIR, headless=True, channel="msedge")
        page = ctx.new_page()
        page.goto("https://www.zhihu.com/hot", timeout=25000,
                  wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        # 热榜条目：标题+热度（结构简单取文本，改版风险小）
        items = page.eval_on_selector_all(
            ".HotList-item, .hot-item, [data-za-detail-view-path-module='ContentItem']",
            """els => els.slice(0, 50).map(el => {
                const t = el.querySelector('h2, .ContentItem-title');
                const h = el.innerText || '';
                return {title: t ? t.innerText.trim() : '',
                        raw: h.split('\\n').slice(0,3).join(' ')};
            })""")
        for it in items or []:
            title = (it.get("title") or "").strip()
            if not title:
                continue
            m = re.search(r"(\d[\d,]*\s*万?热度)", it.get("raw") or "")
            rows.append({"title": title, "hot": m.group(1) if m else "",
                         "url": "https://www.zhihu.com/hot"})
    except Exception:
        pass
    finally:
        if ctx is not None:
            try:
                ctx.close()
            except Exception:
                pass
    return rows[:50]


# ============================================================
# 聚合入口（engine 线程调用）
# ============================================================

def fetch_all(pw=None) -> dict:
    """聚合全部热榜源。任何一源失败只记录 error，不影响其他源。"""
    items, errors = {}, {}
    for key, fn in (("baidu", fetch_baidu), ("toutiao", fetch_toutiao),
                    ("bilibili", fetch_bilibili), ("weibo", fetch_weibo)):
        try:
            rows = fn()
            if rows:
                items[key] = rows
            else:
                errors[key] = "接口返回空（可能地区限制或改版）"
        except Exception as e:
            errors[key] = f"{type(e).__name__}: {e}"
    # 知乎需要登录态（用 Playwright，仅当传入 pw 时尝试）
    if pw is not None:
        try:
            rows = fetch_zhihu_with_pw(pw)
            if rows:
                items["zhihu"] = rows
            else:
                errors["zhihu"] = "抓取结果为空（可能未登录或改版）"
        except Exception as e:
            errors["zhihu"] = f"{type(e).__name__}: {e}"
    else:
        errors["zhihu"] = "未提供浏览器引擎（跳过）"
    return {"items": items, "ok": list(items.keys()), "errors": errors}
