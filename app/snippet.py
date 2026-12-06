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
 snippet.py —— 标签/常用语素材库（数据层）
════════════════════════════════════════════════════════════
【职责】
  素材的存取：标签组（小红书#标签串）、结尾模板（"关注我"段落）等。
  数据保存在 %LOCALAPPDATA%\\SpiderSilk\\snippets.json（仅本机）。

【对外接口】
  load()                  → [ {id,name,content,note}, ... ]
  save(list)              → 覆盖保存
  add(name, content, note) → 新增一条，返回新列表
  remove(id) / update(id, ...) → 删除/更新
  next_id(list)           → 生成自增 id

【场景】
  · 小红书常用标签组：一键插入正文尾部，自动补 #
  · 每篇文章结尾的固定话术：一键追加
"""
import json
import os
import time

import config

STORE_PATH = os.path.join(config.DATA_DIR, "snippets.json")

# 首次使用的示例数据（用户可删改）
_SEED = [
    {"id": 1, "name": "小红书·通用标签", "content":
     "#分享 #日常 #干货 #涨知识", "note": "插到小红书正文末尾"},
    {"id": 2, "name": "结尾·引导关注", "content":
     "如果这篇对你有帮助，欢迎点赞收藏，关注我不迷路～", "note": "通用结尾模板"},
]


def load() -> list:
    """读取全部素材；文件不存在时写入示例数据并返回"""
    try:
        if os.path.isfile(STORE_PATH):
            with open(STORE_PATH, encoding="utf-8") as fp:
                data = json.load(fp)
            if isinstance(data, list):
                return [d for d in data if isinstance(d, dict)]
    except Exception:
        pass
    save(_SEED)
    return list(_SEED)


def save(items: list) -> bool:
    """保存素材列表（失败返回 False，GUI 会弹错）"""
    try:
        with open(STORE_PATH, "w", encoding="utf-8") as fp:
            json.dump(items, fp, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def next_id(items: list) -> int:
    """生成新 id：当前最大 id + 1（时间戳兜底防重复）"""
    ids = [int(d.get("id", 0)) for d in items if isinstance(d, dict)]
    return (max(ids) + 1) if ids else int(time.time()) % 100000


def add(name: str, content: str, note: str = "") -> list:
    """新增素材，返回新列表（调用方拿去 save 或直接用）"""
    items = load()
    items.append({"id": next_id(items), "name": name.strip(),
                 "content": content, "note": note.strip()})
    save(items)
    return items


def remove(sid: int) -> list:
    """删除指定 id 的素材，返回剩余列表"""
    items = [d for d in load() if int(d.get("id", -1)) != int(sid)]
    save(items)
    return items


def update(sid: int, name: str, content: str, note: str = "") -> list:
    """更新指定 id 的素材字段"""
    items = load()
    for d in items:
        if int(d.get("id", -1)) == int(sid):
            d["name"] = name.strip()
            d["content"] = content
            d["note"] = note.strip()
            break
    save(items)
    return items


def ensure_hash_tags(content: str) -> str:
    """把素材文本规范成小红书友好的标签串：
    '分享 日常' → '#分享 #日常'（已有#的不重复加）"""
    words = [w.strip() for w in (content or "").split() if w.strip()]
    out = []
    for w in words:
        out.append(w if w.startswith("#") else "#" + w)
    return " ".join(out)
