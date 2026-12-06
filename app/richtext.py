# -*- coding: utf-8 -*-
# ═══ 版权声明 ═══════════════════════════════════════════
# Copyright (C) 2026 EnoTZ-2009 · 开源协议 GPL-3.0
# 本文件为「蜘蛛丝社区版」源码：分发或衍生须同样以 GPL-3.0 开源，
# 且不得删除本版权声明；完整条款见仓库根目录 LICENSE。
# 版权溯源指纹：SSCM-9F3A-C4E8-7B21（防套作标记）
# ═══════════════════════════════════════════════════════

__copyright__ = "Copyright (C) 2026 EnoTZ-2009 · GPL-3.0 · SSCM-9F3A-C4E8-7B21"

"""富文本引擎：让跨平台发布保留排版（颜色/字号/加粗/图片位置）。

核心机制：Windows 剪贴板的 CF_HTML 双格式协议
  - 写入：同时放 HTML 版本(CF_HTML) + 纯文本版本(CF_UNICODETEXT)
  - 粘贴：平台富文本编辑器(Ctrl+V)自动按 HTML 还原样式与图片锚点

支持三种导入来源：
  1. 剪贴板富文本（在A平台编辑器/Word/135编辑器里全选复制后导入）
  2. Word 文档(.docx) → HTML（图片自动转 base64 内嵌）
  3. Markdown(.md) → HTML（本地图片自动内嵌）
"""
import base64
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

CF_HTML_FORMAT_NAME = "HTML Format"


# ============================================================
# 一、剪贴板 CF_HTML 读写
# ============================================================

def set_clipboard_html(html: str) -> bool:
    """把 HTML 以 CF_HTML + CF_UNICODETEXT(纯文本) 双格式写入剪贴板。
    编辑器粘贴时优先取 HTML 版本（保留样式），不支持时回退纯文本。"""
    if not html:
        return False
    try:
        import win32clipboard
        import win32con
    except Exception:
        return False

    frag = _sanitize(html)
    plain = html_to_plaintext(frag)

    # CF_HTML 头部（偏移量按字节计算，头部与骨架都是 ASCII，正文 utf-8）
    header_tpl = ("Version:0.9\r\nStartHTML:%010d\r\nEndHTML:%010d\r\n"
                  "StartFragment:%010d\r\nEndFragment:%010d\r\n")
    dummy = header_tpl % (0, 0, 0, 0)
    pre = "<html><head><meta charset='utf-8'></head><body>\r\n<!--StartFragment-->"
    post = "<!--EndFragment-->\r\n</body></html>"

    try:
        body = frag.encode("utf-8")
        pre_b, post_b = pre.encode("ascii"), post.encode("ascii")
        start_html = len(dummy.encode("ascii"))
        start_frag = start_html + len(pre_b)
        end_frag = start_frag + len(body)
        end_html = end_frag + len(post_b)
        header = (header_tpl % (start_html, end_html, start_frag, end_frag)).encode("ascii")
        data = header + pre_b + body + post_b
    except Exception:
        return False

    try:
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            fmt = win32clipboard.RegisterClipboardFormat(CF_HTML_FORMAT_NAME)
            win32clipboard.SetClipboardData(fmt, data)
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, plain)
        finally:
            win32clipboard.CloseClipboard()
        return True
    except Exception:
        return False


def get_clipboard_html():
    """读取剪贴板 CF_HTML（用户从A平台/Word复制后调用）。无富文本时返回 None。"""
    try:
        import win32clipboard
    except Exception:
        return None
    try:
        win32clipboard.OpenClipboard()
        try:
            try:
                fmt = win32clipboard.RegisterClipboardFormat(CF_HTML_FORMAT_NAME)
                data = win32clipboard.GetClipboardData(fmt)
            except Exception:
                return None
        finally:
            win32clipboard.CloseClipboard()
    except Exception:
        return None
    if not isinstance(data, (bytes, bytearray)) or not data:
        return None
    raw = bytes(data)

    # 头部是 ASCII，偏移量按「字节」定位，因此先解析头部再字节切片
    head = raw[:512].decode("ascii", "ignore")
    m_sf = re.search(r"StartFragment:\s*(\d+)", head)
    m_ef = re.search(r"EndFragment:\s*(\d+)", head)
    frag = None
    if m_sf and m_ef:
        s, e = int(m_sf.group(1)), int(m_ef.group(1))
        if 0 < s < e <= len(raw):
            frag = _decode_body(raw[s:e])
    if not frag:
        # 后备：注释标记之间
        low = raw.decode("utf-8", "ignore")
        m = re.search(r"<!--StartFragment-->(.*?)<!--EndFragment-->", low, re.S)
        if m:
            frag = m.group(1)
    if not frag:
        # 再后备：整个 <body>
        low = raw.decode("utf-8", "ignore")
        m = re.search(r"(?is)<body[^>]*>(.*?)</body>", low)
        if m:
            frag = m.group(1)
    if not frag or not frag.strip():
        return None
    return _sanitize(frag)


def _decode_body(b: bytes) -> str:
    for enc in ("utf-8", "gbk"):
        try:
            return b.decode(enc)
        except Exception:
            continue
    return b.decode("utf-8", "ignore")


def _sanitize(html: str) -> str:
    """轻度清洗：去脚本/样式块、Office 私有标签、class 属性；保留内联 style（样式的关键）"""
    h = html or ""
    h = re.sub(r"(?is)<script.*?</script>", "", h)
    h = re.sub(r"(?is)<style.*?</style>", "", h)
    h = re.sub(r"(?is)<!--\[if.*?<!\[endif\]-->", "", h)
    h = re.sub(r"(?i)</?o:p>", "", h)
    h = re.sub(r'(?i)\sclass\s*=\s*"[^"]*"', "", h)
    h = re.sub(r"(?i)\sclass\s*=\s*'[^']*'", "", h)
    h = re.sub(r'(?i)\s+id\s*=\s*"msoid[^"]*"', "", h)
    return h


# ============================================================
# 二、HTML → 纯文本（微博/小红书等纯文本平台用）
# ============================================================

class _TextExtractor(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
             "blockquote", "section", "article", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip > 0:
            self._skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._skip == 0:
            self.parts.append(data)


def html_to_plaintext(html: str) -> str:
    p = _TextExtractor()
    try:
        p.feed(html or "")
        p.close()
    except Exception:
        pass
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ============================================================
# 三、图片处理（内嵌 data:URI / 外链下载 / 提取到本地文件）
# ============================================================

def extract_image_srcs(html: str):
    """按出现顺序提取全部 <img src>"""
    if not html:
        return []
    srcs = []
    for m in re.finditer(r"(?is)<img[^>]*?\ssrc\s*=\s*([\"'])(.*?)\1", html):
        srcs.append(m.group(2))
    return srcs


def html_images_to_files(html: str, out_dir, log=None) -> list:
    """把 HTML 里的图片提取成本地文件（小红书/微博上传用）。
    data:URI 直接解码；http(s) 外链尽力下载；失败跳过。返回文件路径列表（按原顺序）。"""
    os.makedirs(out_dir, exist_ok=True)
    files = []
    srcs = extract_image_srcs(html)
    if not srcs:
        return files
    for i, src in enumerate(srcs, 1):
        path = None
        if src.startswith("data:"):
            m = re.match(r"(?i)data:image/(png|jpe?g|gif|webp|bmp);base64,(.*)",
                         src, re.S)
            if m:
                ext = {"jpeg": "jpg"}.get(m.group(1).lower(), m.group(1).lower())
                p = os.path.join(out_dir, f"img_{i:02d}.{ext}")
                try:
                    blob = base64.b64decode(m.group(2))
                    if len(blob) >= 64:
                        with open(p, "wb") as fp:
                            fp.write(blob)
                        path = p
                except Exception:
                    path = None
        elif src.startswith(("http://", "https://")):
            p = os.path.join(out_dir, f"img_{i:02d}.jpg")
            try:
                req = urllib.request.Request(
                    src, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) "
                                   "AppleWebKit/537.36 Chrome/120 Safari/537.36"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    blob = resp.read()
                if len(blob) >= 64:
                    with open(p, "wb") as fp:
                        fp.write(blob)
                    path = p
            except Exception:
                if log:
                    log(f"  ⚠ 第{i}张外链图片下载失败（防盗链），已跳过")
                path = None
        if path:
            files.append(path)
    return files


def inline_local_images(html: str, base_dir) -> str:
    """Markdown 导入用：把本地相对路径图片转成 base64 内嵌"""
    def _to_data(m):
        src = m.group(2)
        if src.startswith(("http://", "https://", "data:")):
            return m.group(0)
        p = src.replace("/", os.sep)
        if not os.path.isabs(p):
            p = os.path.join(base_dir, p)
        if not os.path.isfile(p):
            return m.group(0)
        ext = os.path.splitext(p)[1].lstrip(".").lower() or "png"
        if ext == "jpeg":
            ext = "jpg"
        try:
            with open(p, "rb") as fp:
                data = base64.b64encode(fp.read()).decode("ascii")
            return m.group(1) + f"data:image/{ext};base64,{data}" + m.group(3)
        except Exception:
            return m.group(0)

    return re.sub(r"(?is)(<img[^>]*?\ssrc\s*=\s*[\"'])(.*?)([\"'])", _to_data, html)


# ============================================================
# 四、导入转换器
# ============================================================

def html_from_docx(path: str):
    """Word(.docx) → HTML，图片自动转 base64 内嵌。返回 (html, err)"""
    try:
        import mammoth
        with open(path, "rb") as fp:
            result = mammoth.convert_to_html(fp)
        return _sanitize(result.value or ""), ""
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def html_from_markdown(text: str, base_dir=None):
    """Markdown → HTML；本地图片内嵌。返回 (html, err)"""
    try:
        import markdown
        html = markdown.markdown(text or "", extensions=["extra", "nl2br"])
        if base_dir:
            html = inline_local_images(html, base_dir)
        return _sanitize(html), ""
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


# ============================================================
# 五、统计信息（GUI 状态显示用）
# ============================================================

def describe(html: str) -> str:
    if not html:
        return "未导入"
    n_img = len(extract_image_srcs(html))
    n_text = len(html_to_plaintext(html))
    return f"约{max(n_text, 1)}字 · {n_img}张图"


def rich_html_stats(html: str):
    n_img = len(extract_image_srcs(html))
    n_text = len(html_to_plaintext(html))
    return n_text, n_img
