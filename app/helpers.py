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
 helpers.py —— 浏览器自动化通用工具箱（所有平台流程共用）
════════════════════════════════════════════════════════════
【职责】
  封装 Playwright 的常用操作，屏蔽细节差异：
  · Result  —— 单个平台发布结果的统一结构
  · Flow    —— 一次发布流程的上下文（page+内容+模式）

【Flow 核心方法速查】（platforms.py 里大量使用）
  first(选择器列表)          多候选定位，返回第一个可见元素
  click(选择器列表, 说明)     点击按钮（找不到会打日志）
  fill_field(选择器, 文本)    填普通输入框（标题等）
  focus_editor(选择器列表)    聚焦富文本编辑器，光标到末尾
  type_paragraphs(文本)      按段落把正文敲进编辑器
  set_files(选择器, 文件列表) 向隐藏的 <input type=file> 塞文件（上传图/视频）
  paste_rich(选择器, html)    富文本粘贴（三层通道：系统剪贴板→浏览器API→合成事件）
  click_possible_new_page()  点可能弹新标签页的入口（公众号新建图文等）

【设计要点：为什么到处是"选择器列表"？】
  平台网页会改版。每个位置都准备多个候选选择器，
  依次尝试直到命中 —— 多数小改版可自动兼容，无需改代码。
"""
import time


class Result:
    """单个平台发布流程的执行结果（engine 收集后统一汇总/存历史）"""

    def __init__(self, filled: bool, msg: str, need_manual: bool = True):
        self.filled = filled        # 自动填写环节是否成功
        self.msg = msg              # 给用户看的说明文字
        self.need_manual = need_manual  # 是否还需要用户手动点"发布"

    def __repr__(self):
        return f"Result(filled={self.filled}, need_manual={self.need_manual}, msg={self.msg})"


def _visible(loc):
    """判断一个 Locator 是否真实可见（存在且可见才算可用）"""
    try:
        return loc.count() > 0 and loc.first.is_visible()
    except Exception:
        return False


class Flow:
    """一次发布/填写流程的上下文，封装了对 page 的常用操作"""

    def __init__(self, log, page, content, mode):
        self.log = log            # callable(str) 日志函数（engine传入）
        self.page = page          # 当前 playwright Page（可能被流程切换，如公众号新标签）
        self.content = content    # dict: title/body/images/video/html
        self.mode = mode          # "semi"（半自动） | "auto"（全自动）

    # ---------- 基础操作 ----------

    def open(self, url):
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=45000)
            return True
        except Exception as e:
            self.page.goto(url, wait_until="commit", timeout=45000)
            self.log(f"  页面加载较慢，继续尝试…（{type(e).__name__}）")
            return True

    def first(self, sels, timeout_ms=10000):
        """依次尝试选择器，返回第一个可见元素；同时轮询等待页面渲染"""
        deadline = time.time() + timeout_ms / 1000.0
        sels = list(sels)
        while time.time() < deadline:
            for sel in sels:
                try:
                    loc = self.page.locator(sel).first
                    if _visible(loc):
                        return loc
                except Exception:
                    pass
            self.page.wait_for_timeout(500)
        return None

    def click(self, sels, desc="", timeout_ms=10000, need_log=True):
        loc = self.first(sels, timeout_ms)
        if loc is None:
            if need_log:
                self.log(f"  ✗ 未找到「{desc}」按钮/元素")
            return None
        try:
            loc.scroll_into_view_if_needed(timeout=3000)
        except Exception:
            pass
        try:
            loc.click(timeout=5000)
            return loc
        except Exception:
            try:
                loc.click(force=True, timeout=5000)
                return loc
            except Exception:
                if need_log:
                    self.log(f"  ✗ 点击「{desc}」失败")
                return None

    def fill_field(self, sels, text, desc="输入框", timeout_ms=10000):
        loc = self.first(sels, timeout_ms)
        if loc is None:
            self.log(f"  ✗ 未找到「{desc}」")
            return False
        try:
            loc.click(timeout=3000)
        except Exception:
            pass
        try:
            loc.fill("")
            loc.fill(text)
            self.log(f"  ✓ 已填写{desc}")
            return True
        except Exception:
            try:
                loc.click()
                self.page.keyboard.insert_text(text)
                self.log(f"  ✓ 已填写{desc}")
                return True
            except Exception:
                self.log(f"  ✗ 填写「{desc}」失败")
                return False

    def focus_editor(self, sels, timeout_ms=12000):
        """定位富文本编辑器并聚焦，返回编辑器 Locator（光标置于内容末尾）"""
        loc = self.first(sels, timeout_ms)
        if loc is None:
            return None
        try:
            loc.click()
        except Exception:
            try:
                loc.click(position={"x": 30, "y": 30})
            except Exception:
                return None
        try:
            self.page.keyboard.press("Control+End")
        except Exception:
            pass
        return loc

    def type_paragraphs(self, text, editor_loc=None):
        """按段落把文本输入到已聚焦的编辑器：insertText 触发真实输入事件，兼容各类编辑器"""
        text = (text or "").replace("\r\n", "\n").strip("\n")
        if not text:
            return True
        if editor_loc is not None:
            try:
                editor_loc.click()
                self.page.keyboard.press("Control+End")
            except Exception:
                pass
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if line:
                self.page.keyboard.insert_text(line)
            if i < len(lines) - 1:
                self.page.keyboard.press("Enter")
        self.log("  ✓ 已输入正文")
        return True

    def set_files(self, sels, files, desc="上传控件", timeout_ms=10000):
        """向隐藏的 file input 设置文件（支持多文件）"""
        deadline = time.time() + timeout_ms / 1000.0
        sels = list(sels)
        loc = None
        while time.time() < deadline:
            for sel in sels:
                try:
                    cand = self.page.locator(sel).first
                    if cand.count() > 0:
                        loc = cand
                        break
                except Exception:
                    pass
            if loc is not None:
                break
            self.page.wait_for_timeout(400)
        if loc is None:
            self.log(f"  ✗ 未找到「{desc}」")
            return False
        try:
            loc.set_input_files(files)
            self.log(f"  ✓ 已选择文件（{len(files)} 个）")
            return True
        except Exception as e:
            self.log(f"  ✗ 文件选择失败：{type(e).__name__}")
            return False

    def click_possible_new_page(self, sels, desc="按钮", timeout_ms=9000):
        """点击可能弹出新页面的入口（如公众号写新图文），如果弹出新页面则把 self.page 切换过去"""
        loc = self.first(sels, timeout_ms)
        if loc is None:
            return False
        ctx = self.page.context
        old_pages = set(p for p in ctx.pages)
        try:
            loc.click(timeout=5000)
        except Exception:
            return False
        # 等待可能的新页面
        end = time.time() + 5
        while time.time() < end:
            for p in ctx.pages:
                if p not in old_pages:
                    try:
                        p.wait_for_load_state("domcontentloaded", timeout=20000)
                    except Exception:
                        pass
                    self.page = p
                    return True
            self.page.wait_for_timeout(500)
        # 无新页面弹出（部分环境直接在当前页跳转），保持原页即可
        return False

    def toast(self, sels, timeout_ms=5000):
        """查找并返回浮层提示文本（比如内容为空才有的提示）"""
        loc = self.first(sels, timeout_ms)
        if loc is None:
            return ""
        try:
            return (loc.inner_text() or "").strip()
        except Exception:
            return ""

    def paste_rich(self, sels, html, timeout_ms=14000):
        """富文本粘贴：三层通道依次尝试，最大化环境兼容性。
        ① 系统剪贴板 CF_HTML → Ctrl+V（真实桌面最稳）
        ② 浏览器内 navigator.clipboard.write → Ctrl+V（云桌面/受限剪贴板可用）
        ③ 合成 paste 事件（供 Draft.js 等自管粘贴的编辑器）
        全部失败 → 回退纯文本；成功返回 True。"""
        import richtext
        loc = self.first(sels, timeout_ms)
        if loc is None:
            self.log("  ✗ 未找到富文本编辑器")
            return False
        plain = richtext.html_to_plaintext(html or "")
        n_img = len(richtext.extract_image_srcs(html or ""))

        JS_WRITE = """async (args) => {
            try {
                const htmlBlob = new Blob([args.html], {type: 'text/html'});
                const plainBlob = new Blob([args.plain], {type: 'text/plain'});
                await navigator.clipboard.write([
                    new ClipboardItem({'text/html': htmlBlob, 'text/plain': plainBlob})
                ]);
                return 'OK';
            } catch (e) { return 'ERR'; }
        }"""
        JS_SYNPASTE = """(el, args) => {
            try {
                const dt = new DataTransfer();
                dt.setData('text/html', args.html);
                dt.setData('text/plain', args.plain);
                el.focus();
                const ev = new ClipboardEvent('paste',
                    {clipboardData: dt, bubbles: true, cancelable: true});
                el.dispatchEvent(ev);
                return 'OK';
            } catch (e) { return 'ERR'; }
        }"""

        def _focus():
            try:
                loc.click()
            except Exception:
                try:
                    loc.click(position={"x": 30, "y": 30})
                except Exception:
                    return False
            try:
                self.page.keyboard.press("Control+a")
                self.page.keyboard.press("Delete")
            except Exception:
                pass
            return True

        def _ver():
            try:
                return(loc.inner_text() or "").strip()
            except Exception:
                return ""

        def _finish_ok(chan):
            if n_img:
                self.page.wait_for_timeout(min(n_img * 900, 6000))
            self.log(f"  ✓ 富文本已粘贴（{richtext.describe(html)}，样式按平台兼容性适配）")
            return True

        if not _focus():
            return False

        # 第一层：系统剪贴板 CF_HTML
        if richtext.set_clipboard_html(html):
            try:
                self.page.keyboard.press("Control+v")
            except Exception:
                return False
            self.page.wait_for_timeout(1800)
            if _ver():
                return _finish_ok("sys")

        # 第二层：浏览器内 clipboard API
        try:
            r = self.page.evaluate(JS_WRITE, {"html": html, "plain": plain})
        except Exception:
            r = "ERR"
        if r == "OK":
            if not _focus():
                return False
            try:
                self.page.keyboard.press("Control+v")
            except Exception:
                return False
            self.page.wait_for_timeout(1800)
            if _ver():
                return _finish_ok("browser")

        # 第三层：合成 paste 事件（编辑器自管粘贴数据）
        try:
            r3 = loc.evaluate(JS_SYNPASTE, {"html": html, "plain": plain})
        except Exception:
            r3 = "ERR"
        if r3 == "OK":
            self.page.wait_for_timeout(1800)
            if _ver():
                return _finish_ok("event")

        self.log("  ⚠ 富文本粘贴未能生效（当前环境剪贴板受限），回退纯文本排版")
        return False
        if not richtext.set_clipboard_html(html):
            self.log("  ⚠ 富文本写入剪贴板失败，回退纯文本")
            return False
        try:
            loc.click()
        except Exception:
            try:
                loc.click(position={"x": 30, "y": 30})
            except Exception:
                return False
        try:
            self.page.keyboard.press("Control+a")
            self.page.keyboard.press("Delete")
        except Exception:
            pass
        try:
            self.page.keyboard.press("Control+v")
        except Exception:
            return False
        # 等粘贴与编辑器内部图片上传
        self.page.wait_for_timeout(2500)
        try:
            n_img = len(richtext.extract_image_srcs(html))
        except Exception:
            n_img = 0
        if n_img:
            self.page.wait_for_timeout(min(n_img * 900, 6000))
        try:
            txt = (loc.inner_text() or "").strip()
        except Exception:
            txt = ""
        if txt:
            self.log(f"  ✓ 富文本已粘贴（{richtext.describe(html)}，样式按平台兼容性适配）")
            return True
        self.log("  ⚠ 粘贴结果为空，回退纯文本输入")
        return False

    def publish_click(self, sels, desc="发布"):
        """全自动模式：尝试点击发布按钮"""
        return self.click(sels, f"「{desc}」", timeout_ms=8000)
