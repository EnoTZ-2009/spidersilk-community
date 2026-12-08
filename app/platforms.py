# -*- coding: utf-8 -*-
# ═══ 版权声明 ═══════════════════════════════════════════
# Copyright (C) 2026 EnoTZ-2009 · 开源协议 GPL-3.0
# 本文件为「蜘蛛丝社区版」源码：分发或衍生须同样以 GPL-3.0 开源，
# 且不得删除本版权声明；完整条款见仓库根目录 LICENSE。
# 版权溯源指纹：SSCM-9F3A-C4E8-7B21（防套作标记）
# ═══════════════════════════════════════════════════════

__copyright__ = "Copyright (C) 2026 EnoTZ-2009 · GPL-3.0 · SSCM-9F3A-C4E8-7B21"

"""
═══════════════════════════════════════════════════════════
  platforms.py —— 6个主流平台的登录与发布流程定义【最常改的文件】
══════════════════════════════════════════════════════════
【职责】
  每个平台一个类，全部注册进底部 PLATFORMS/ORDER：
  · logged_in()  → 靠特征Cookie判断是否已登录
  · publish()    → 打开发布页并自动填写（富文本优先→纯文本回退）

【社区版平台表】（完整付费版支持 14 平台）
  图文为主：微信公众号 / 知乎
  视频+图文：今日头条 / 小红书 / 微博 / 哔哩哔哩(含专栏)

【★新平台选择器说明★】
  各平台选择器经过实测；若某平台页面改版导致失效：
  欢迎 Issue 反馈，按下面的方法补一个选择器即可修复。

【★★ 平台改版后怎么修（最常见的维护场景）★★】
  症状：某平台"标题填不上 / 找不到发布按钮"
  步骤：1. 手动打开发布页，F12 检查元素，右键→复制 selector
        2. 找到该平台类里的 TITLE / BODY / PUB 常量
        3. 把新选择器加到列表【最前面】（旧的可保留当后备）
        4. 重新打包（见 README「维护指南」或 main.py 顶部打包命令）
  例：头条标题框新版是 <textarea class="new-title">，则把
      TITLE = ["textarea.new-title", "textarea[placeholder*='标题']", ...]

【想再加新平台？】
  照葫芦画瓢：拷贝一个相似平台的类（图文拷 Zhihu，视频拷 Bilibili），
  改 key/name/login_url/login_cookies/TITLE/BODY/PUB 和 publish() 里的发布页 URL，
  最后把类加进底部 PLATFORMS/ORDER 注册即可（界面/体检/预警全自动适配）。
"""
import richtext
from helpers import Result
from clipboardimg import copy_image_to_clipboard

# 版权溯源指纹（防套作暗桩之一：自测会校验；版权声明见文件头部）
SPIDERSILK_FP2 = "SSCM-B7D2-41AE-05C3"


def _cookie_ok(ctx, names):
    """检查 context 中是否存在指定会话 Cookie 且未过期
    （Cookie 记录里存有到期时间戳，已到期的视为失效，避免误报"已登录"）"""
    import time as _time
    now = _time.time()
    try:
        for c in ctx.cookies():                 # ctx.cookies() 返回全部cookie列表
            if c.get("name") in names and c.get("value"):
                exp = c.get("expires", -1)      # -1/0 表示会话cookie（关浏览器才失效）
                if isinstance(exp, (int, float)) and exp > 0 and exp < now:
                    continue                    # 这枚 Cookie 已过期，继续找下一枚
                return True
    except Exception:
        pass
    return False


class Platform:
    """平台基类：所有平台类的公共属性与默认行为"""
    key = ""                 # 平台唯一标识（引擎/看门狗/界面都用它）
    name = ""                # 显示名
    emoji = ""               # 界面图标
    kind = "article"         # article=图文 video=视频 both=通用（界面徽标用）
    default_on = True        # 新帖子默认是否勾选发布（视频类默认不勾）
    login_url = ""          # 登录页地址
    domains = ()             # 域名（预留）
    login_cookies = ()       # 登录态特征 Cookie 名（判断登录用）
    supports_video = False   # 是否支持视频发布
    supports_collection = False   # 合集/专辑支持（B站/头条）
    RICH = False             # 平台编辑器是否支持富文本粘贴（颜色/字号/排版）
    TITLE_LIMIT = 0          # v2.6 标题字数硬上限（0=未设公开硬限，不参与红线检查；
                             # 各平台规则会变，抓到新上限改这里即可，界面实时生效）

    # 子类覆写
    def logged_in(self, ctx) -> bool:
        return _cookie_ok(ctx, self.login_cookies)

    def publish(self, f):  # f: Flow
        raise NotImplementedError


# --------------------------------------------------------------------------
# 1. 微信公众号
# --------------------------------------------------------------------------
class Wechat(Platform):
    TITLE_LIMIT = 64             # 公众号图文标题上限 64 字
    key = "wechat"
    name = "微信公众号"
    emoji = "💬"
    kind = "article"             # 图文平台（视频需通过公众号号内另行处理）
    login_url = "https://mp.weixin.qq.com/"
    domains = ("mp.weixin.qq.com",)
    login_cookies = ("data_ticket", "slave_sid", "slave_user_uin")
    supports_video = False
    RICH = True

    TITLE = ["textarea#title", "textarea[placeholder*='标题']", "input[placeholder*='标题']"]
    BODY = [".edui-body-container", "div[contenteditable='true']#ueditor_0",
            ".ProseMirror[contenteditable='true']", "div[contenteditable='true']"]
    PUB = ["button:has-text('发表')", "a.weui-desktop-btn_primary:has-text('发表')",
           ".tool-bar button:has-text('发表')", "button:has-text('群发')"]

    def publish(self, f):
        c = f.content
        if c.get("video"):
            return Result(False, "公众号暂不支持自动上传视频，请在打开的页面手动发布视频内容")

        f.open("https://mp.weixin.qq.com/")
        f.page.wait_for_timeout(2500)

        # 已登录则进入首页；点击「新的创作」→「写新图文」（部分账号为「图文」）
        if "/cgi-bin/home" not in f.page.url and "appmsg" not in f.page.url:
            return Result(False, "公众号登录状态可能已过期，请先点击左侧「登录」重新扫码")

        if "appmsg" not in f.page.url:
            clicked = f.click(["text=新的创作", ".weui-desktop-btn_primary",
                               "text=图文消息", "text=新的创作2.0"], "新的创作", 12000, need_log=False)
            if clicked:
                # 「写新图文」会打开新标签页，点击失败则尝试备选入口
                f.click_possible_new_page(
                    ["text=写新图文", "text=写图文", "a:has-text('图文')", "text=文章"],
                    "写新图文")
                f.page.wait_for_timeout(2500)
            else:
                # 兜底：直接尝试内容管理页入口
                f.open("https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=77")
                f.page.wait_for_timeout(2500)

        ok_title = f.fill_field(self.TITLE, c.get("title", ""), "标题", 15000)

        html = c.get("html")
        pasted = False
        if html:
            pasted = f.paste_rich(self.BODY, html, 16000)
        if not pasted:
            editor = f.focus_editor(self.BODY, 15000)
            if editor is None:
                return Result(False, "公众号编辑器打开失败（页面改版或网络问题），请在打开的浏览器中手动操作")
            f.type_paragraphs(c.get("body", ""), editor)

            # 图片：逐张复制到剪贴板后 Ctrl+V 粘贴进正文（公众号编辑器原生支持粘贴上传）
            images = c.get("images") or []
            pasted = 0
            if images:
                editor.click()
                f.page.keyboard.press("Control+End")
                for img in images:
                    try:
                        f.page.keyboard.press("Enter")
                    except Exception:
                        pass
                    if copy_image_to_clipboard(img):
                        f.page.keyboard.press("Control+v")
                        f.page.wait_for_timeout(2800)  # 等待编辑器上传
                        pasted += 1
                    else:
                        f.log(f"  ✗ 图片读取失败：{img}")
                if pasted:
                    f.log(f"  ✓ 已粘贴 {pasted}/{len(images)} 张图片到正文")

        if f.mode == "auto":
            f.publish_click(self.PUB, "发表")
            return Result(True, "已自动填写并尝试点击「发表」；公众号需要封面图，如弹出确认窗口请手动完成", need_manual=True)

        return Result(True, "标题/正文/图片已自动填写；请在公众号页面选择封面后点「发表」", need_manual=True)


# --------------------------------------------------------------------------
# 2. 今日头条
# --------------------------------------------------------------------------
class Toutiao(Platform):
    TITLE_LIMIT = 30             # 头条标题 5~30 字
    key = "toutiao"
    name = "今日头条"
    emoji = "🔥"
    kind = "both"                # 图文+视频都支持（西瓜视频同账号覆盖）
    login_url = "https://mp.toutiao.com/auth/page/login"
    domains = ("mp.toutiao.com",)
    login_cookies = ("sessionid", "sessionid_ss")
    supports_video = True
    supports_collection = True          # 头条/西瓜视频支持合集
    RICH = True

    TITLE = ["textarea[placeholder*='标题']", "textarea[placeholder*='题目']",
             "input[placeholder*='标题']"]
    BODY = [".ProseMirror[contenteditable='true']", "div[contenteditable='true']",
            ".ql-editor[contenteditable='true']"]
    PUB = [".publish-btn", "button:has-text('发布')", "button.publish"]

    def publish(self, f):
        c = f.content
        if c.get("video"):
            return self._publish_video(f, c)
        return self._publish_article(f, c)

    def _publish_article(self, f, c):
        f.open("https://mp.toutiao.com/profile_v4/graphic/publish")
        f.page.wait_for_timeout(3000)

        ok_title = f.fill_field(self.TITLE, c.get("title", ""), "标题", 15000)
        html = c.get("html")
        pasted = False
        if html:
            pasted = f.paste_rich(self.BODY, html, 16000)
        if not pasted:
            editor = f.focus_editor(self.BODY, 15000)
            if editor is None:
                return Result(False, "头条文章编辑器打开失败或登录过期，请在浏览器中检查")
            f.type_paragraphs(c.get("body", ""), editor)

            images = c.get("images") or []
            pasted = 0
            if images:
                editor.click()
                f.page.keyboard.press("Control+End")
                for img in images:
                    try:
                        f.page.keyboard.press("Enter")
                    except Exception:
                        pass
                    if copy_image_to_clipboard(img):
                        f.page.keyboard.press("Control+v")
                        f.page.wait_for_timeout(2800)
                        pasted += 1
                    else:
                        f.log(f"  ✗ 图片读取失败：{img}")
                if pasted:
                    f.log(f"  ✓ 已粘贴 {pasted}/{len(images)} 张图片到正文")

        if f.mode == "auto":
            f.publish_click(self.PUB, "发布")
            return Result(True, "文章已自动填写并尝试点击「发布」", need_manual=True)
        return Result(True, "文章已自动填写；请在头条页面检查后点「发布」", need_manual=True)

    def _publish_video(self, f, c):
        f.open("https://mp.toutiao.com/profile_v4/video/publish")
        f.page.wait_for_timeout(2000)
        ok = f.set_files(["input[type=file][accept*='video']", "input[type=file]"],
                         [c["video"]], "视频上传框", 12000)
        if not ok:
            return Result(False, "头条视频上传框未找到，请在浏览器中手动上传")
        f.log("  视频上传中，等待视频信息加载…")
        f.page.wait_for_timeout(9000)
        f.fill_field(self.TITLE, c.get("title", "") or "", "标题", 15000)
        # 头条视频简介
        f.fill_field(["textarea[placeholder*='简介']", "textarea[placeholder*='描述']",
                      "div[contenteditable='true']"], c.get("body", "")[:200], "视频简介", 8000)
        cover_set = False
        if c.get("video_cover"):
            cover_set = _set_video_cover(f, c["video_cover"])
        # 头条视频也可归入合集（西瓜视频同账号）
        coll_set = False
        if c.get("collection"):
            coll_set = _set_video_collection(f, c["collection"])
        f.log("  提示：头条视频需转码完成才能发布，请等待页面上传完成")
        if f.mode == "auto":
            f.publish_click(self.PUB, "发布")
        notes = "，封面已设" if cover_set else ""
        if coll_set:
            notes += "，已归入合集"
        if c.get("episodes_total", 0) > 1:
            notes += f"（第{c.get('episode', 1)}/{c['episodes_total']}集）"
        return Result(True, "视频+标题+简介已填写" + notes
                      + "；请等视频上传/转码完成后点「发布」", need_manual=True)


# --------------------------------------------------------------------------
# 3. 知乎
# --------------------------------------------------------------------------
class Zhihu(Platform):
    TITLE_LIMIT = 50             # 知乎标题建议上限（实际更宽松，保守预警用）
    key = "zhihu"
    name = "知乎"
    emoji = "🔵"
    kind = "article"             # 图文平台
    login_url = "https://www.zhihu.com/signin?next=%2F"
    domains = ("zhihu.com", "zhuanlan.zhihu.com")
    login_cookies = ("z_c0",)
    supports_video = False
    RICH = True

    TITLE = ["textarea[placeholder*='标题']", "textarea[placeholder*='题目']",
             "textarea.Input", "input[placeholder*='标题']"]
    BODY = [".public-DraftEditor-content[contenteditable='true']",
            ".ProseMirror[contenteditable='true']", "div[contenteditable='true']"]
    PUB = ["button:has-text('发布')", ".PublishPanel button:has-text('发布')",
           "button.Button--primary:has-text('发布')"]

    def publish(self, f):
        c = f.content
        if c.get("video"):
            return Result(False, "知乎暂不支持自动上传视频，请手动发布（文章已可自动填写但视频需手动）")

        f.open("https://zhuanlan.zhihu.com/write")
        f.page.wait_for_timeout(3000)
        if "signin" in f.page.url:
            return Result(False, "知乎登录状态可能已过期，请先点击左侧「登录」重新登录")

        f.fill_field(self.TITLE, c.get("title", ""), "标题", 15000)
        html = c.get("html")
        pasted = False
        if html:
            pasted = f.paste_rich(self.BODY, html, 16000)
        if not pasted:
            editor = f.focus_editor(self.BODY, 15000)
            if editor is None:
                return Result(False, "知乎文章编辑器打开失败，请在浏览器中检查")
            f.type_paragraphs(c.get("body", ""), editor)

            images = c.get("images") or []
            pasted = 0
            if images:
                editor.click()
                f.page.keyboard.press("Control+End")
                for img in images:
                    try:
                        f.page.keyboard.press("Enter")
                    except Exception:
                        pass
                    if copy_image_to_clipboard(img):
                        f.page.keyboard.press("Control+v")
                        f.page.wait_for_timeout(2800)
                        pasted += 1
                    else:
                        f.log(f"  ✗ 图片读取失败：{img}")
            if pasted:
                f.log(f"  ✓ 已粘贴 {pasted}/{len(images)} 张图片到正文")

        if f.mode == "auto":
            f.publish_click(self.PUB, "发布")
            # 知乎点击发布后会弹出设置弹窗（选择专栏/声明等），通常还需一次确认
            f.page.wait_for_timeout(1500)
            f.publish_click(["button:has-text('确认发布')", "button:has-text('发布')"], "确认发布")
            return Result(True, "文章已自动填写并尝试点击「发布」；知乎会弹出发布设置窗，请确认", need_manual=True)
        return Result(True, "文章已自动填写；请在知乎页面检查后点「发布」", need_manual=True)


# --------------------------------------------------------------------------
# 4. 小红书
# --------------------------------------------------------------------------
class Xiaohongshu(Platform):
    TITLE_LIMIT = 20             # 小红书标题硬限 20 字（最严，特别注意）
    key = "xiaohongshu"
    name = "小红书"
    emoji = "📕"
    kind = "both"                # 图文笔记+视频笔记
    login_url = "https://creator.xiaohongshu.com/login"
    domains = ("xiaohongshu.com", "creator.xiaohongshu.com")
    login_cookies = ("web_session", "customerClientId")
    supports_video = True

    TITLE = ["input[placeholder*='标题']", "input#title", "textarea[placeholder*='标题']"]
    BODY = ["div[contenteditable='true']", ".ql-editor[contenteditable='true']",
            "textarea[placeholder*='正文']", "textarea"]
    PUB = ["button:has-text('发布')", ".publishBtn", "button[class*='publish']"]

    def publish(self, f):
        c = f.content
        html = c.get("html")
        # 小红书不支持富文本样式：自动降级 —— 提取纯文字 + 按原文顺序提取图片上传
        images = c.get("images") or []
        if not images and html:
            import tempfile, os
            images = richtext.html_images_to_files(
                html, os.path.join(tempfile.gettempdir(), "mediahub_imgs"),
                log=f.log)
            if images:
                f.log(f"  ℹ 小红书不支持富文本，已自动提取 {len(images)} 张图片（按原文顺序）")
        video = c.get("video")

        if not images and not video:
            return Result(False, "小红书必须至少有 1 张图片或 1 个视频，已跳过；"
                          "（富文本模式请在文中含图，或手动添加图片）")

        f.open("https://creator.xiaohongshu.com/publish/publish")
        f.page.wait_for_timeout(3000)

        if video:
            f.click(["text=上传视频", "text=上传视频/图片", "div:has-text('上传视频')"],
                    "上传视频入口", 8000, need_log=False)
            ok = f.set_files(["input[type=file][accept*='video']", "input[type=file]"],
                             [video], "视频上传框", 12000)
            if not ok:
                return Result(False, "小红书视频上传框未找到，请在浏览器中手动上传")
            f.log("  视频上传中（等待封面与信息加载）…")
            f.page.wait_for_timeout(10000)
            # 视频封面（小红书视频笔记支持上传自定义封面，尽力设置）
            if c.get("video_cover"):
                _set_video_cover(f, c["video_cover"])
        else:
            f.click(["text=上传图文", "text=上传图片"], "上传图文入口", 8000, need_log=False)
            ok = f.set_files(["input[type=file][accept*='image']", "input[type=file]"],
                             images, "图片上传框", 12000)
            if not ok:
                return Result(False, "小红书图片上传框未找到，请在浏览器中手动上传")
            f.log("  图片上传中…")
            f.page.wait_for_timeout(6000)

        # 标题（小红书限 20 字）
        title = (c.get("title") or "").strip()
        if not title and html:
            title = richtext.html_to_plaintext(html).split("\n")[0][:20]
        if len(title) > 20:
            title = title[:20]
            f.log("  ⚠ 小红书标题限 20 字，已自动截断")
        f.fill_field(self.TITLE, title, "标题", 20000)

        body = (c.get("body") or "").strip()
        if not body and html:
            body = richtext.html_to_plaintext(html)
        if len(body) > 1000:
            body = body[:1000]
            f.log("  ⚠ 小红书正文限 1000 字，已自动截断")
        editor = f.focus_editor(self.BODY, 15000)
        if editor is not None:
            f.type_paragraphs(body, editor)

        if f.mode == "auto":
            f.publish_click(self.PUB, "发布")
            return Result(True, "图文/视频已自动填写并尝试点击「发布」（视频需等转码完成）", need_manual=True)
        return Result(True, "图文/视频已自动填写；请在小红书页面检查后点「发布」", need_manual=True)


# --------------------------------------------------------------------------
# 5. 微博
# --------------------------------------------------------------------------
class Weibo(Platform):
    TITLE_LIMIT = 30             # 微博头条文章标题上限
    key = "weibo"
    name = "微博"
    emoji = "🟡"
    kind = "both"                # 文字+图片+视频
    login_url = "https://weibo.com/login.php"
    domains = ("weibo.com",)
    login_cookies = ("SUB",)
    supports_video = True

    BODY = ["div[contenteditable='true']", "textarea[placeholder*='分享']",
            "textarea[placeholder*='新鲜事']"]
    PUB = ["button:has-text('发布')", "a[node-type='submit']", "a:has-text('发布')"]

    def publish(self, f):
        c = f.content
        html = c.get("html")
        images = c.get("images") or []
        video = c.get("video")

        f.open("https://weibo.com/")
        f.page.wait_for_timeout(4000)

        # 微博无独立标题栏：默认把标题作为正文第一行；
        # 富文本模式不支持样式（平台限制），自动降级为纯文字 + 图片按原顺序上传
        title = (c.get("title") or "").strip()
        body = (c.get("body") or "").strip()
        if html and not body:
            body = richtext.html_to_plaintext(html)
            if not images:
                import tempfile, os
                images = richtext.html_images_to_files(
                    html, os.path.join(tempfile.gettempdir(), "mediahub_imgs"),
                    log=f.log)
                if images:
                    f.log(f"  ℹ 微博不支持富文本样式，已自动提取 {len(images)} 张图片（按原文顺序）")
        if c.get("weibo_with_title", True) and title:
            text = f"{title}\n{body}".strip()
        else:
            text = body
        if len(text) > 2000:
            f.log("  ⚠ 微博正文限 2000 字，已自动截断")
            text = text[:2000]

        editor = f.focus_editor(self.BODY, 15000)
        if editor is None:
            return Result(False, "微博发布框未找到（登录可能过期），请在浏览器中检查")
        f.type_paragraphs(text, editor)

        if video:
            f.click(["li[title='视频']", "[aria-label='视频']", "text=视频"],
                    "视频上传", 8000, need_log=False)
            ok = f.set_files(["input[type=file][accept*='video']", "input[type=file]"],
                             [video], "视频上传框", 12000)
            if ok:
                f.log("  视频上传中，请等待上传完成再发布")
                f.page.wait_for_timeout(6000)
                if c.get("video_cover"):
                    _set_video_cover(f, c["video_cover"])
        elif images:
            f.click(["li[title='图片']", "[aria-label='图片']", "a[title='图片']",
                     "text=图片"], "图片上传", 8000, need_log=False)
            f.set_files(["input[type=file][accept*='image']", "input[type=file][multiple]"],
                        images, "图片上传框", 12000)

        if f.mode == "auto":
            f.page.wait_for_timeout(2500)
            f.publish_click(self.PUB, "发布")
            return Result(True, "发布内容已自动填写并尝试点击「发布」", need_manual=True)
        return Result(True, "发布内容已自动填写；请在微博页面检查后点「发布」", need_manual=True)


# ============================================================
# 共享流程助手（v1.4 新平台通用，减少重复代码；原五平台保留原实现不动）
# ============================================================

def _fill_article_common(f, c, title_sels, body_sels, pub_sels,
                         login_mark=None, pname="", cover_note=""):
    """新平台通用的图文填写流程（publish() 已打开发布页后调用）：
    标题 → 富文本粘贴（失败回退纯文本+逐张贴图）→ 全自动时尝试点发布。
    login_mark：页面 URL 含此串 = 被踢回登录页（各平台登录跳转标志）。"""
    if login_mark and login_mark in f.page.url:
        return Result(False, f"{pname}登录已过期，请先在左侧「登录」重新扫码")
    f.fill_field(title_sels, c.get("title", ""), "标题", 12000)
    html = c.get("html")
    pasted = False
    if html:
        pasted = f.paste_rich(body_sels, html, 14000)
    if not pasted:
        editor = f.focus_editor(body_sels, 12000)
        if editor is None:
            return Result(False, f"{pname}编辑器打开失败（未登录或页面改版），"
                          f"请在打开的浏览器中检查")
        f.type_paragraphs(c.get("body", ""), editor)
        images = c.get("images") or []
        if images:
            try:
                editor.click()
                f.page.keyboard.press("Control+End")
            except Exception:
                pass
            n = 0
            for img in images:
                if copy_image_to_clipboard(img):
                    f.page.keyboard.press("Control+v")
                    f.page.wait_for_timeout(2600)
                    n += 1
            if n:
                f.log(f"  ✓ 已粘贴 {n}/{len(images)} 张图片")
    if f.mode == "auto":
        f.publish_click(pub_sels, "发布")
        return Result(True, "内容已自动填写并尝试点击「发布」" + cover_note,
                      need_manual=True)
    return Result(True, "内容已自动填写" + cover_note + "；请检查后点「发布」",
                  need_manual=True)


def _set_video_cover(f, cover_path, extra_sels=()):
    """视频封面自动设置（尽力兼容版）：返回是否成功。
    策略两步：
      ① 直接找页面上 accept 图片的 input（视频发布页里通常只有封面用图片）
      ② 点击「选择封面/更改封面」入口后再找 input
    各平台封面控件差异大，失败只提示手动设置，不中断发布。"""
    if not cover_path:
        return False
    sels = list(extra_sels) + [
        "input[type=file][accept*='image']",
        "input[type=file][accept*='cover']",
        ".cover-upload input[type=file]",
        "input[type=file]",
    ]
    # 第一层：直接塞文件（set_files 不要求可见，可命中隐藏 input）
    if f.set_files(sels, [cover_path], "封面上传框", 5000):
        f.page.wait_for_timeout(2500)          # 等封面预览生成
        f.log("  ✓ 视频封面已自动设置")
        return True
    # 第二层：先点封面入口按钮，再找 input
    clicked = f.click(["text=选择封面", "text=更改封面", "text=上传封面",
                       "text=设置封面", "[aria-label*='封面']"],
                      "封面入口按钮", 5000, need_log=False)
    if clicked:
        if f.set_files(sels, [cover_path], "封面上传框", 5000):
            f.page.wait_for_timeout(2500)
            f.log("  ✓ 视频封面已自动设置")
            return True
    f.log("  ⚠ 封面未能自动设置（该平台控件特殊），请在页面手动选择")
    return False


def _set_video_collection(f, name):
    """视频合集自动归类（尽力兼容版）：返回是否成功。
    策略：
      ① 找"加入合集/添加到专辑"入口并点开（多为下拉/弹层）
      ② 在弹层里找同名合集 → 点选
      ③ 没有同名 → 找"新建合集/创建"按钮 → 输入合集名 → 确认
    各平台合集控件差异大（弹层/下拉/跳页都有），全部失败只提示手动，
    不中断发布（视频本体已传上，合集可在列表页手动归档）。"""
    if not name:
        return False
    ENTRY = ["text=加入合集", "text=添加到合集", "text=选择合集",
             "text=添加到专辑", "text=加入专辑", "text=所属合集",
             "[aria-label*='合集']", "[class*='collection']",
             "text=合集", "text=专辑"]
    CREATE_BTN = ["text=新建合集", "text=创建合集", "text=新建专辑",
                  "text=创建专辑", "button:has-text('新建')", "button:has-text('创建')"]
    NAME_INPUT = ["input[placeholder*='合集名']", "input[placeholder*='专辑']",
                  "input[placeholder*='名称']", "input[placeholder*='输入']",
                  "input.collection-name", "input[type='text']"]

    # ① 打开合集选择入口
    if not f.click(ENTRY, "合集入口", 6000, need_log=False):
        f.log(f"  ⚠ 未找到合集控件（该平台可能改版），合集「{name}」请发布后手动归档")
        return False
    f.page.wait_for_timeout(1500)

    # ② 优先选择已有同名合集（下拉里出现即点）
    try:
        same = f.page.locator(f"text={name}").first
        if same.count() > 0 and same.is_visible():
            same.click(timeout=4000)
            f.page.wait_for_timeout(1200)
            f.log(f"  ✓ 已加入已有合集「{name}」")
            return True
    except Exception:
        pass

    # ③ 没有同名合集 → 新建
    if not f.click(CREATE_BTN, "新建合集按钮", 4000, need_log=False):
        f.log(f"  ⚠ 合集列表里没有「{name}」且无新建入口，请手动归档")
        return False
    f.page.wait_for_timeout(1000)
    if not f.fill_field(NAME_INPUT, name, "合集名称", 5000):
        f.log("  ⚠ 合集名称输入框未找到，请手动归档")
        return False
    f.page.wait_for_timeout(600)
    # 确认按钮（多候选：确定/创建/保存）
    f.click(["button:has-text('确定')", "button:has-text('创建')",
             "button:has-text('保存')", "text=确定"], "合集确认", 4000,
            need_log=False)
    f.page.wait_for_timeout(1200)
    f.log(f"  ✓ 已新建并加入合集「{name}」")
    return True


def _upload_video_common(f, c, url, title_sels, desc_sels, pub_sels,
                         login_mark="login", wait_s=8000, desc_max=2000,
                         cover_sels=()):
    """新平台通用的视频发布流程：打开发布页 → 传文件 → 等上传 → 标题/简介
    → 封面（用户填了就自动设置）→（全自动时尝试点发布）。
    视频转码完成前请保持半自动确认。"""
    f.open(url)
    f.page.wait_for_timeout(3000)
    if login_mark and login_mark in f.page.url:
        return Result(False, "登录已过期或未登录，请先在左侧「登录」")
    ok = f.set_files(["input[type=file][accept*='video']", "input[type=file]"],
                     [c["video"]], "视频上传框", 12000)
    if not ok:
        return Result(False, "视频上传框未找到（页面改版？），请在打开的浏览器手动上传")
    f.log("  视频上传中…（等待上传与信息面板加载）")
    f.page.wait_for_timeout(wait_s)
    if title_sels:
        f.fill_field(title_sels, c.get("title", "") or "未命名", "标题", 12000)
    if desc_sels:
        f.fill_field(desc_sels, (c.get("body") or "")[:desc_max], "视频简介", 8000)
    cover_set = False
    if c.get("video_cover"):
        cover_set = _set_video_cover(f, c["video_cover"], cover_sels)
    # 合集归类（多段视频发布时，各段归入同一合集）
    coll_set = False
    if c.get("collection"):
        coll_set = _set_video_collection(f, c["collection"])
    if f.mode == "auto" and pub_sels:
        f.publish_click(pub_sels, "发布")
    notes = ""
    if cover_set:
        notes += "，封面已设"
    if coll_set:
        notes += "，已归入合集"
    if c.get("episodes_total", 0) > 1:
        notes += f"（第{c.get('episode', 1)}/{c['episodes_total']}集）"
    return Result(True, "视频+标题+简介已填写" + notes
                  + "；请等转码完成后确认发布", need_manual=True)


# --------------------------------------------------------------------------
# 6. 哔哩哔哩（B站）：视频为主，无视频时自动转投专栏文章
# --------------------------------------------------------------------------
class Bilibili(Platform):
    TITLE_LIMIT = 80             # B 站视频/专栏标题上限 80 字
    key = "bilibili"
    name = "哔哩哔哩"
    emoji = "📺"
    kind = "video"                # 视频为主（无视频时走专栏文章流程）
    default_on = False            # 视频类平台默认不勾选，需要时勾上
    login_url = "https://member.bilibili.com/platform/home"
    domains = ("bilibili.com", "member.bilibili.com")
    login_cookies = ("SESSDATA",)             # B站登录态主Cookie（可靠）
    supports_video = True
    supports_collection = True          # B站合集（多段视频归档）
    RICH = True                                # 专栏编辑器支持富文本粘贴

    TITLE = ["input[placeholder*='标题']", "textarea[placeholder*='标题']",
             "input[placeholder*='题目']", "input[title*='标题']"]
    BODY = [".ql-editor[contenteditable='true']", "div[contenteditable='true']",
            ".ProseMirror[contenteditable='true']", "textarea"]
    DESC = ["textarea[placeholder*='简介']", "textarea[placeholder*='介绍']",
            "div[contenteditable='true']", "textarea"]
    PUB = ["button:has-text('发布')", "button:has-text('投稿')",
           ".submit-btn button"]

    def publish(self, f):
        c = f.content
        if c.get("video"):
            return self._publish_video(f, c)
        return self._publish_article(f, c)

    def _publish_video(self, f, c):
        f.open("https://member.bilibili.com/platform/upload/video/frame")
        f.page.wait_for_timeout(3000)
        if "passport.bilibili.com" in f.page.url:
            return Result(False, "B站登录已过期，请先在左侧「登录」")
        ok = f.set_files(["input[type=file][accept*='video']", "input[type=file]"],
                         [c["video"]], "视频上传框", 12000)
        if not ok:
            return Result(False, "B站视频上传框未找到（页面改版？请手动上传）")
        f.log("  视频上传中（B站需等上传+转码，信息面板才会出现）…")
        f.page.wait_for_timeout(9000)
        f.fill_field(self.TITLE, c.get("title", "") or "未命名", "标题", 12000)
        f.fill_field(self.DESC, (c.get("body") or "")[:2000], "简介", 8000)
        cover_set = False
        if c.get("video_cover"):
            cover_set = _set_video_cover(
                f, c["video_cover"],
                (".cover-clipper-upload input[type=file]",
                 "input[type=file][accept*='image']"))
        # 合集归类（B站投稿页有专门的合集选择控件）
        coll_set = False
        if c.get("collection"):
            coll_set = _set_video_collection(f, c["collection"])
        if f.mode == "auto":
            f.publish_click(self.PUB, "发布")
        notes = ("，封面已设" if cover_set else "，请手动选封面")
        if coll_set:
            notes += "，已归入合集"
        if c.get("episodes_total", 0) > 1:
            notes += f"（第{c.get('episode', 1)}/{c['episodes_total']}集）"
        return Result(True, "视频+标题+简介已填写" + notes
                      + "；B站需选分区，确认后点「发布」", need_manual=True)

    def _publish_article(self, f, c):
        f.open("https://member.bilibili.com/platform/upload/text/editor")
        f.page.wait_for_timeout(3000)
        return _fill_article_common(f, c, self.TITLE, self.BODY, self.PUB,
                                    login_mark="passport.bilibili.com",
                                    pname="B站专栏",
                                    cover_note="（专栏封面可按需补选）")
# ============================================================
# 平台注册表（界面/引擎/看门狗/自测全部由此驱动，加平台=在这里注册）
# ============================================================
PLATFORMS = {p.key: p for p in (
    Wechat(), Toutiao(), Zhihu(), Xiaohongshu(), Weibo(), Bilibili(),
)}
ORDER = ["wechat", "toutiao", "zhihu", "xiaohongshu", "weibo", "bilibili"]


# ─────────── 平台字数红线（纯函数，社区版自测覆盖） ───────────

def title_limits_report(title, keys):
    """按给定平台集合算标题字数红线报告（标题框实时预警/一键截取都用它）。
    入参：title=当前标题文本；keys=本次要检查的平台 key 列表（通常=已勾选平台）。
    返回 dict：
      checked   参与统计的平台数（含未设限的，悬浮提示里能看到全量）
      limit     最严上限（没有平台设限时为 0）
      strictest 最严平台名（""）
      over      超限平台 [(平台名, 上限), ...] 按上限升序（最严在前）
      over_all  当前标题是否超最严上限（True=界面变红+出截取按钮）
      detail    逐平台明细文本列表（悬浮提示用，未设限的也列出）
    判断规则：每个设了上限的平台，若 len(title) > 上限 → 记入 over。"""
    title = title or ""
    n = len(title)
    over = []
    detail = []
    limit = 0
    strictest = ""
    for k in keys:
        plat = PLATFORMS.get(k)
        if plat is None:
            continue                        # 未知 key（脏数据）直接忽略
        lim = int(getattr(plat, "TITLE_LIMIT", 0) or 0)
        if lim > 0:
            detail.append(f"{plat.name}：上限 {lim} 字"
                          + (" ←超了" if n > lim else ""))
            if n > lim:
                over.append((plat.name, lim))
            if limit == 0 or lim < limit:   # 取最严
                limit = lim
                strictest = plat.name
        else:
            detail.append(f"{plat.name}：未设硬限")
    over.sort(key=lambda x: x[1])
    return {"checked": len(detail), "limit": limit,
            "strictest": strictest, "over": over,
            "over_all": bool(over), "detail": detail}
