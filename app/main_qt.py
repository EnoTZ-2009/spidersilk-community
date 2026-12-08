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
  main_qt.py —— PySide6 桌面主界面（蜘蛛丝社区版）
════════════════════════════════════════════════════════════
【职责】
  平台选择卡 / 内容编辑（纯文本+富文本）/ 预警横幅 / 预警设置弹窗 /
  发布方式（半自动/全自动/失败重试）/ 日志与诊断导出。

【为什么迁 Qt（相对 tkinter 版的变化）】
  · 圆角/悬停/按下态：QSS 声明式（tkinter 要手写 bind）
  · 切主题即时生效：repolish 重载 QSS（tkinter 版要重启界面）
  · 滚动条/气泡原生吃样式（tkinter 经典控件不吃）

【引擎复用（零改动）】
  engine.py / platforms.py / richtext.py / watchdog.py / mailer.py /
  snippet.py / sensitive.py / hotspot.py / uistate.py / diagnostics.py
  全部原样使用——UI 层迁移不碰业务核心。

【线程安全铁律（Qt 版）】
  Qt 控件只能在主线程碰！engine 线程消息进 queue，
  由 _poll_queues() 每 200ms 取走渲染（QTimer 驱动，同 tkinter after）。

【结构】（_build_xxx 按布局顺序）
  _build_header  顶栏（品牌标题 + 预警/热点/日历/主题按钮）
  _build_banner  预警横幅（绿=全部正常 黄=有失效 蓝=体检中）
  _build_body    左侧平台卡（可滚动）+ 右内容区
  _build_bottom  发布方式 + 一键发布按钮
  _build_log     运行日志 + 复制日志 + 导出诊断包
"""
import datetime
import json
import os
import queue
import sys
import threading
import time

from PySide6 import QtCore, QtGui, QtWidgets

import config
import mailer
import watchdog
import snippet
import sensitive
from platforms import PLATFORMS, ORDER, title_limits_report
import uistate
import updater
import qtheme as qth
import qwin_extra

APP = None            # 全局 QApplication（主题切换时用）


class _UpdateBridge(QtCore.QObject):
    """后台线程 → 主线程的桥：Qt 控件只能在主线程碰（见文件头线程安全铁律）"""

    found = QtCore.Signal(object)

    def __init__(self, win):
        super().__init__(win)
        self.found.connect(win._on_update_found)


# ══════════════════════════════════════════════════════════
# 主窗口
# ══════════════════════════════════════════════════════════

class MainWindow(QtWidgets.QMainWindow):

    def __init__(self):
        super().__init__()
        uist = uistate.load()
        qth.set_theme(uist.get("theme", "light"), APP)   # 记忆的主题

        self.setWindowTitle(f"{config.APP_NAME} v{config.APP_VERSION}")
        self.resize(1180, 920)
        self.setMinimumSize(980, 780)

        # ── 引擎消息队列（与 tkinter 版同名同义，复用 engine.py 回调签名）──
        self.engine_log_q = queue.Queue()
        self.engine_status_q = queue.Queue()
        self.engine_alert_q = queue.Queue()
        self.engine_pub_done_q = queue.Queue()
        self.engine_pub_prog_q = queue.Queue()
        self.engine_hotspots_q = queue.Queue()
        self.status_vars = {}            # key -> str 状态文字
        self.check_vars = {}             # key -> QCheckBox 引用（取勾选）
        self.status_dot_labels = {}      # key -> QLabel（按状态染色）
        self.last_states = {}
        self.last_alert = {"failed": [], "email_sent": False,
                           "email_enabled": False}
        self.publishing = False
        self._publish_done_cb = None
        self.rich_html = ""
        self.rich_source = ""
        self._retry_plan = None
        self._retry_timer = None         # QTimer id（自动重试）
        self._check_timer = None         # QTimer id（周期巡检）
        self.hotspot_win = None
        self._draft_dirty = False
        self._closing = False
        # ── v2.5 UI 精修：动效与统计的就位变量（详见各使用点注释） ──
        self._pub_anim_frame = 0          # 发布按钮动画帧位（·/··/···循环）
        self._pub_anim_base = "发布中"    # 动画基础文案（发布中/自动重试中）
        self._pub_anim_prog = ""          # 动画尾部进度（"{cur}/{total} 平台"）
        self._banner_last_text = None     # 横幅去重：文案没变不重播淡入
        self._banner_last_style = None    # 横幅去重：底色/字色没变不重刷 QSS
        self._dot_blink_on = True         # 失效红点呼吸相位（每900ms翻转）
        self._banner_fade = None          # 横幅透明度效果（_build_banner 里建）
        self._banner_anim = None          # 横幅淡入动画（同上）

        # 中央滚动容器：整体内容可随窗口缩小滚动（tkinter 版固定尺寸）
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root_layout = QtWidgets.QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 10)   # v2.5：底部留白给日志卡投影
        root_layout.setSpacing(0)

        self._build_header(root_layout)
        self._build_banner(root_layout)
        # v1.1：主体 / 发布栏 / 日志三段用可拖拽分隔条（尺寸自动记忆），
        # 窗口矮时拖一下就能把编辑区让出来，不再靠压扁输入框
        self.main_split = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        self.main_split.setChildrenCollapsible(False)
        self.main_split.setHandleWidth(10)
        root_layout.addWidget(self.main_split, 1)
        self._build_body(self.main_split)
        self._build_bottom(self.main_split)
        self._build_log(self.main_split)
        self.main_split.setStretchFactor(0, 1)
        self.main_split.setStretchFactor(1, 0)
        self.main_split.setStretchFactor(2, 0)
        self.main_split.setSizes([900, 170, 120])   # 首次启动：编辑区优先

        self._restore_ui_state()
        self._start_engine()
        self._bind_shortcuts()
        self._load_draft_on_start()
        self._schedule_periodic_check()
        # v1.2：每天首次启动静默查一次新版（冒烟模式下不联网：自动化管线不能被弹窗卡住）
        if not os.environ.get("MEDIAHUB_SMOKE"):
            QtCore.QTimer.singleShot(2000, self._maybe_check_update)

        # 轮询引擎消息（QTimer 版 after）
        self._poll_timer = QtCore.QTimer(self)
        self._poll_timer.timeout.connect(self._poll_queues)
        self._poll_timer.start(200)
        # 草稿自动保存（每分钟）
        self._autosave_timer = QtCore.QTimer(self)
        self._autosave_timer.timeout.connect(self._autosave_draft)
        self._autosave_timer.start(60_000)
        # v2.5 动效①：发布中按钮三点动画（仅 publishing 期间启动）
        self._pub_anim = QtCore.QTimer(self)
        self._pub_anim.setInterval(400)
        self._pub_anim.timeout.connect(self._pub_anim_tick)
        # v2.5 动效②：失效红点呼吸（常驻；只触碰"未登录"状态的点，开销≈0）
        self._dot_blink = QtCore.QTimer(self)
        self._dot_blink.setInterval(900)
        self._dot_blink.timeout.connect(self._dot_blink_tick)
        self._dot_blink.start()

    # ──────────────────── v1.8/v1.9 能力：快捷键 / 记忆 / 自动保存 ────────────────────

    def _bind_shortcuts(self):
        """全局键盘快捷键（与 tkinter 版一致）。
        注意：PySide6 的 QShortcut 在 QtGui（不在 QtWidgets）"""
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+S"), self,
                        self.on_save_draft)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Return"), self,
                        self.on_publish)
        QtGui.QShortcut(QtGui.QKeySequence("F5"), self,
                        self.on_check_all)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+D"), self,
                        self.on_export_diag)

    def _restore_ui_state(self):
        """启动恢复：窗口 geometry + 平台勾选（uistate.py 存取）"""
        st = uistate.load()
        g = st.get("geometry") or ""
        try:
            if g:
                self.restoreGeometry(QtGui.QByteArray(
                    bytes.fromhex(g)))
        except Exception:
            pass
        plats = st.get("platforms") or {}
        for k, v in plats.items():
            if k in self.check_vars:
                self.check_vars[k].setChecked(bool(v))
        # v1.1：分隔条尺寸 + 日志折叠状态（ui_state.json 被改坏也不能拖垮启动）
        try:
            sv = st.get("split_v") or []
            if len(sv) == 3 and sum(int(x) for x in sv) > 0:
                self.main_split.setSizes([int(x) for x in sv])
            sh = st.get("split_h") or []
            if len(sh) == 2 and sum(int(x) for x in sh) > 0:
                self.h_split.setSizes([int(x) for x in sh])
            self._log_pane_h = int(st.get("log_pane_h") or self._log_pane_h)
            self._apply_log_collapsed(bool(st.get("log_collapsed")))
        except Exception:
            self._apply_log_collapsed(False)
        self._refresh_summary()      # v2.5：恢复勾选后立即刷新统计行

    def _save_ui_state(self):
        """保存窗口几何、平台勾选、当前主题"""
        try:
            uistate.save({
                "geometry": bytes(self.saveGeometry()).hex(),
                "platforms": {k: cb.isChecked()
                              for k, cb in self.check_vars.items()},
                "theme": qth.current(),
                "split_v": [int(x) for x in self.main_split.sizes()],
                "split_h": [int(x) for x in self.h_split.sizes()],
                "log_collapsed": bool(self._log_collapsed),
                "log_pane_h": int(self._log_pane_h),
            })
        except Exception:
            pass

    def _touch(self):
        """草稿脏标记（自动保存只处理脏状态）"""
        self._draft_dirty = True

    def _autosave_draft(self):
        if self._draft_dirty:
            self._save_draft_silent()

    def _save_draft_silent(self):
        try:
            data = self._collect_draft_data()
            with open(config.DRAFT_PATH, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False, indent=2)
            self._draft_dirty = False
            return True
        except Exception:
            return False

    def _collect_draft_data(self):
        """收集草稿字段（保存/自动保存共用）"""
        data = {
            "title": self.title_edit.text(),
            "body": self.body_edit.toPlainText(),
            "images": [self.img_list.item(i).text()
                       for i in range(self.img_list.count())],
            "videos": [self.video_list.item(i).text()
                       for i in range(self.video_list.count())],
            "collection": self.collection_edit.text(),
            "video_cover": self.cover_edit.text(),
            "auto_numbering": bool(self.auto_numbering.isChecked()),
            "content_mode": "rich" if self.rich_radio.isChecked() else "plain",
            "rich_html": self.rich_html,
            "rich_source": self.rich_source,
        }
        if len(self.rich_html or "") > 8 * 1024 * 1024:
            data["rich_html"] = ""
        return data

    # ──────────────────── v2.0 主题切换（即时生效，无重启） ────────────────────

    def on_toggle_theme(self):
        """顶栏「🌙/☀️」：QSS 重载即全界面即时变色（无重启）"""
        if self.publishing:
            QtWidgets.QMessageBox.warning(self, "提示",
                                          "发布进行中，请等发布完成后再切换主题")
            return
        new = qth.toggle(APP)
        st = uistate.load()
        st["theme"] = new
        uistate.save(st)
        self.theme_btn.setText("☀️" if new == "dark" else "🌙")
        name = "暗色模式" if new == "dark" else "亮色模式"
        self.log(f"🎨 已切换到{name}（即时生效）")

    # ──────────────────── 界面构建 ────────────────────

    def _build_header(self, parent_layout):
        """顶栏：品牌标题 + 标语 + 右侧功能按钮（深色浮起风格）"""
        bar = QtWidgets.QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(56)
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(18, 0, 18, 0)
        lay.setSpacing(10)

        title = QtWidgets.QLabel("🕸️ " + config.APP_NAME)
        title.setToolTip(f"© {config.APP_AUTHOR}\n开源协议：{config.APP_LICENSE}\n源码：{config.APP_HOMEPAGE}")
        lay.addWidget(title)
        sub = QtWidgets.QLabel(
            f"{config.APP_TAGLINE} · {config.APP_LICENSE} 开源 · 一次填写织达{len(ORDER)}大平台")
        sub.setObjectName("TopBarSub")
        lay.addWidget(sub)
        lay.addStretch(1)

        def _hb(text, hint, cmd):
            b = qth.topbar_button(bar, text, tip=hint, onclick=cmd)
            lay.addWidget(b)
            return b

        _hb("🔔 预警设置", "绑定邮箱：平台掉登录自动邮件提醒\n（同一平台24小时内最多提醒一次）",
            self.open_alert_settings)
        _hb("📡 热点雷达", "聚合微博/百度/头条/B站热榜\n订阅关键词命中自动提醒",
            self.open_hotspot)
        _hb("📅 发布日历", "月历视图：哪天发了几篇、各平台成功率",
            self.open_calendar)
        _hb("⚙ 设置", "自动检查更新开关（关闭后完全不联网）",
            self.open_settings)
        self.theme_btn = _hb("☀️" if qth.current() == "dark" else "🌙",
                             "切换亮色/暗色主题（即时生效，自动记住偏好）",
                             self.on_toggle_theme)
        parent_layout.addWidget(bar)

    def _build_banner(self, parent_layout):
        """预警横幅：体检结果状态行 + 重新体检按钮
        v1.1：外层套一个带左右留白的容器，横幅变圆角卡片条（不再顶天立地）"""
        self.banner = QtWidgets.QFrame()
        self.banner.setObjectName("Banner")
        self.banner.setFixedHeight(40)
        lay = QtWidgets.QHBoxLayout(self.banner)
        lay.setContentsMargins(14, 0, 14, 0)
        self.banner_label = QtWidgets.QLabel(
            f"🔎 正在进行启动体检：检测 {len(ORDER)} 个平台登录状态…")
        lay.addWidget(self.banner_label)
        lay.addStretch(1)
        btn = qth.button(self.banner, "🔄 重新体检", kind="soft",
                         tip="静默检查全部平台登录状态（不开浏览器窗口）",
                         onclick=self.on_check_all)
        lay.addWidget(btn)
        wrap = QtWidgets.QWidget()
        wl = QtWidgets.QVBoxLayout(wrap)
        wl.setContentsMargins(16, 12, 16, 0)
        wl.addWidget(self.banner)
        parent_layout.addWidget(wrap)
        # v2.5：横幅淡入动效（文案变化时 0.35→1.0 溶入；同一个 widget 只能
        # 挂一个 QGraphicsEffect，所以横幅不挂投影、只挂这一处透明度）
        self._banner_fade = QtWidgets.QGraphicsOpacityEffect(self.banner)
        self._banner_fade.setOpacity(1.0)
        self.banner.setGraphicsEffect(self._banner_fade)
        self._banner_anim = QtCore.QPropertyAnimation(
            self._banner_fade, b"opacity", self.banner)
        self._banner_anim.setDuration(280)
        self._banner_anim.setStartValue(0.35)
        self._banner_anim.setEndValue(1.0)
        self._banner_anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)

    def _update_banner(self):
        """根据体检结果刷新横幅（颜色 + 文案，逻辑照搬 tkinter 版）"""
        p = qth.palette()
        if not self.last_states and not self.last_alert.get("checked"):
            self._banner_style(p["INFO_BG"], p["INFO"],
                               f"🔎 正在进行启动体检：检测 {len(ORDER)} 个平台登录状态…")
            return
        if self.last_alert.get("error"):
            self._banner_style(
                p["WARN_BG"], p["WARN"],
                "✗ 体检失败：无法启动浏览器。请确认本机已安装 Microsoft Edge（Win10/11 自带）后点「重新体检」")
            return
        fails = [PLATFORMS[k].name for k in ORDER if self.last_states.get(k) is False]
        if not fails:
            extra = "，邮件预警已开启 ☛ 失效自动发邮件" \
                if self.last_alert.get("email_enabled") else "（未绑定预警邮箱）"
            self._banner_style(p["OK_BG"], p["OK"],
                               f"✓ {len(ORDER)}个平台登录正常，预警监控运行中" + extra)
            return
        try:
            ever_ok = any(watchdog.current_status().values())
        except Exception:
            ever_ok = True
        if not ever_ok:
            self._banner_style(
                p["INFO_BG"], p["INFO"],
                f"👋 首次使用：请点左侧「登录」逐个扫码（待登录 {len(fails)} 个平台），"
                "登录状态将长期保留，失效会自动预警")
            return
        suffix = ""
        if self.last_alert.get("email_sent"):
            suffix = "（已发送邮件预警）"
        elif self.last_alert.get("email_enabled"):
            suffix = "（新失效已邮件提醒）"
        self._banner_style(
            p["WARN_BG"], p["WARN"],
            f"⚠️ 登录失效/未登录：{'、'.join(fails)} —— 请点左侧「登录」重新扫码 {suffix}")

    def _banner_style(self, bg, fg, text):
        """设置横幅底色/文字/文案；v2.5：文案真正变化时才播 280ms 淡入
        （_poll_queues 每 200ms 都会调本函数——去重避免动画闪个不停）"""
        changed = self._banner_last_text != text
        self._banner_last_text = text
        if changed:
            self.banner_label.setText(text)
        style = (bg, fg)
        if self._banner_last_style != style:      # 颜色没变就不重刷样式
            self._banner_last_style = style
            self.banner.setStyleSheet(
                f"#Banner {{ background: {bg}; }}"
                f"#Banner QLabel {{ color: {fg}; }}")
        if changed and self._banner_anim is not None:
            try:
                self._banner_anim.stop()
                self._banner_anim.start()
            except Exception:
                pass

    # ─────────── v2.5 UI 精修：统计行 / 发布按钮动画 / 红点呼吸 ───────────

    def _refresh_summary(self):
        """左侧顶部统计行：勾选/在线/失效一眼看清。
        触发点：复选框变化、体检状态回写、勾选记忆恢复（纯 UI 层）。"""
        sel = sum(1 for k in ORDER if self.check_vars.get(k)
                  and self.check_vars[k].isChecked())
        ok = sum(1 for k in ORDER if self.last_states.get(k) is True)
        bad = sum(1 for k in ORDER if self.last_states.get(k) is False)
        p = qth.palette()
        txt = f"☑ 已选 {sel}/{len(ORDER)}　● 在线 {ok}"
        if bad:
            txt += f'　<span style="color:{p["DANGER"]};">✗ 失效 {bad}</span>'
        self.summary_label.setText(txt)

    def _pub_anim_start(self, base):
        """发布按钮进入动效态（_execute_publish 时调用）"""
        self._pub_anim_base = base
        self._pub_anim_frame = 0
        self._pub_anim_prog = ""
        self._pub_anim.start()

    def _pub_anim_tick(self):
        """发布中动画帧：⏳ 发布中· / ·· / ···（+实时进度）"""
        self._pub_anim_frame = (self._pub_anim_frame + 1) % 3
        dots = "·" * (self._pub_anim_frame + 1)
        extra = f" {self._pub_anim_prog}" if self._pub_anim_prog else ""
        self.pub_btn.setText(f"⏳ {self._pub_anim_base}{dots}{extra}")

    def _dot_blink_tick(self):
        """未登录红点呼吸：每 900ms 在 全亮/半透明 间翻转。
        只触碰 last_states 为 False 的点（在线/未知的不动）；
        半透明用 Qt 的 #AARRGGBB 色（AA=59 约 35% 不透明度）。"""
        self._dot_blink_on = not self._dot_blink_on
        p = qth.palette()
        col = p["DANGER"] if self._dot_blink_on \
            else "#59" + p["DANGER"].lstrip("#")
        for key, dot in self.status_dot_labels.items():
            if self.last_states.get(key) is False:
                dot.setStyleSheet(
                    f"color: {col}; background: transparent; "
                    "font-weight: bold;")

    def _build_body(self, parent_layout):
        """主体：左平台滚动区 + 右内容编辑区（横向分隔条，宽度可拖拽并记忆）"""
        body = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(body)
        lay.setContentsMargins(16, 12, 16, 10)
        lay.setSpacing(0)
        parent_layout.addWidget(body)
        self.h_split = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.h_split.setChildrenCollapsible(False)
        self.h_split.setHandleWidth(10)
        lay.addWidget(self.h_split)

        # ── 左：平台卡片（每卡 2 行紧凑布局，可滚动）──
        left_wrap = QtWidgets.QScrollArea()
        left_wrap.setWidgetResizable(True)
        left_wrap.setMinimumWidth(210)
        left_wrap.setMaximumWidth(460)
        left_wrap.setFrameShape(QtWidgets.QFrame.NoFrame)
        left_inner = QtWidgets.QWidget()
        left_wrap.setWidget(left_inner)
        v = QtWidgets.QVBoxLayout(left_inner)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(6)

        head = QtWidgets.QLabel(f"① 选择要发布的平台（共{len(ORDER)}个）")
        head.setObjectName("SectionTitle")
        v.addWidget(head)

        # v2.5 统计行：勾选/在线/失效一眼看清（勾选与体检实时刷新）
        self.summary_label = QtWidgets.QLabel("")
        self.summary_label.setObjectName("SummaryBar")
        self.summary_label.setToolTip(
            "勾选数：点「一键发布」会发到的平台数量\n"
            "在线数：登录体检正常的平台数量\n失效数：需要重新扫码登录的平台数量")
        v.addWidget(self.summary_label)

        KIND_TXT = {"article": "图文", "video": "视频", "both": "通用"}
        for key in ORDER:
            plat = PLATFORMS[key]
            card = QtWidgets.QFrame()
            card.setObjectName("Card")
            cl = QtWidgets.QGridLayout(card)
            cl.setContentsMargins(9, 6, 9, 6)
            cl.setHorizontalSpacing(6)
            cl.setVerticalSpacing(5)
            cl.setColumnStretch(1, 1)      # 平台名列吃弹性宽度

            # 行1：勾选框 + 平台名 + 类别小字 ←弹性→ 在线状态点
            cb = QtWidgets.QCheckBox()
            self.check_vars[key] = cb
            cb.setChecked(bool(plat.default_on))
            cb.setToolTip("勾选后，点「一键发布」会发布到此平台")
            # v2.6：勾选变化除统计行外，还要重算标题红线最严上限（各平台上限不同）
            cb.stateChanged.connect(
                lambda _s: (self._refresh_summary(), self._update_counts()))
            cl.addWidget(cb, 0, 0)
            name_lbl = QtWidgets.QLabel(f"{plat.emoji} {plat.name}")
            name_lbl.setStyleSheet(
                "font-weight: bold; background: transparent;")
            cl.addWidget(name_lbl, 0, 1)
            kind_lbl = QtWidgets.QLabel(KIND_TXT.get(plat.kind, ""))
            kind_lbl.setObjectName("Hint")
            cl.addWidget(kind_lbl, 0, 2)
            dot = QtWidgets.QLabel("○ 未知")
            dot.setObjectName("Hint")
            dot.setToolTip("登录体检结果（点上方「全部重新体检」可刷新）")
            self.status_dot_labels[key] = dot
            self.status_vars[key] = dot          # 直接用 QLabel 当状态载体
            cl.addWidget(dot, 0, 3, QtCore.Qt.AlignRight)

            # 行2：登录按钮（社区版：每平台单账号，登录态长期保留）
            acc_row = QtWidgets.QHBoxLayout()
            login_btn = qth.button(card, "登录", kind="soft",
                                   tip=f"打开 {plat.name} 登录页（扫码），登录一次长期保留",
                                   onclick=lambda k=key: self.on_login(k))
            acc_row.addWidget(login_btn)
            acc_row.addStretch(1)
            cl.addLayout(acc_row, 1, 0, 1, 4)
            v.addWidget(card)

        check_all_btn = qth.button(
            left_inner, "🔄 全部重新体检", kind="ghost",
            tip="静默检查全部平台的登录状态",
            onclick=self.on_check_all)
        v.addWidget(check_all_btn)
        hint = QtWidgets.QLabel(
            "💡 登录一次长期保留；失效自动预警\n　 视频类平台发视频时再勾选")
        hint.setObjectName("Hint")
        v.addWidget(hint)
        v.addStretch(1)
        self.h_split.addWidget(left_wrap)

        # ── 右：内容编辑区（v1.1：外层套滚动区，窗口矮时不再压扁分组框） ──
        right = QtWidgets.QFrame()
        right.setObjectName("Card")
        rl = QtWidgets.QVBoxLayout(right)
        rl.setContentsMargins(14, 8, 14, 8)
        rl.setSpacing(6)
        right_scroll = QtWidgets.QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        right_scroll.setWidget(right)
        self.h_split.addWidget(right_scroll)
        self.h_split.setStretchFactor(0, 0)
        self.h_split.setStretchFactor(1, 1)
        self.h_split.setSizes([262, 900])

        sec = QtWidgets.QLabel("② 填写内容（所有平台共用）")
        sec.setObjectName("SectionTitle")
        rl.addWidget(sec)

        # 标题行（v2.6：末尾带「✂ 截取」按钮，超最严红线时才现身）
        trow = QtWidgets.QHBoxLayout()
        trow.addWidget(QtWidgets.QLabel("标题"))
        trow.addStretch(1)
        self.title_count = QtWidgets.QLabel("0 字")
        self.title_count.setObjectName("TitleCount")
        trow.addWidget(self.title_count)
        self.title_cut_btn = qth.button(
            None, "✂ 截取", "danger",
            "把标题一键截到当前勾选平台的最严上限\n（想要长标题就去掉超限平台的勾选）",
            qth.F_S, None, self._on_title_cut)
        self.title_cut_btn.setVisible(False)
        trow.addWidget(self.title_cut_btn)
        rl.addLayout(trow)
        self.title_edit = QtWidgets.QLineEdit()
        self.title_edit.setFont(QtGui.QFont(qth.FAMILY, 12))
        self.title_edit.textChanged.connect(self._update_counts)
        rl.addWidget(self.title_edit)

        # 正文行
        brow = QtWidgets.QHBoxLayout()
        brow.addWidget(QtWidgets.QLabel("正文"))
        self.body_count = QtWidgets.QLabel("0 字")
        self.body_count.setObjectName("BodyCount")
        brow.addStretch(1)
        brow.addWidget(self.body_count)
        rl.addLayout(brow)
        self.body_edit = QtWidgets.QPlainTextEdit()
        self.body_edit.setFont(QtGui.QFont(qth.FAMILY, 11))
        self.body_edit.setMinimumHeight(220)
        self.body_edit.textChanged.connect(self._update_counts)
        rl.addWidget(self.body_edit, 1)

        # 图片 / 视频两个分组
        media = QtWidgets.QHBoxLayout()
        media.setSpacing(8)

        img_grp = QtWidgets.QGroupBox(" 📷 图片（按顺序，可多选） ")
        ig = QtWidgets.QVBoxLayout(img_grp)
        self.img_list = QtWidgets.QListWidget()
        self.img_list.setMinimumHeight(150)
        ig.addWidget(self.img_list, 1)
        ibtns = QtWidgets.QHBoxLayout()
        add_img = qth.button(img_grp, "＋ 添加图片", kind="soft",
                              tip="选择图片（自动按此顺序发布）；\n超过8MB会自动压缩",
                              onclick=self.on_add_images)
        del_img = qth.button(img_grp, "－ 删除所选", kind="ghost",
                              tip="删除列表中选中的图片",
                              onclick=self.on_del_image)
        ibtns.addWidget(add_img)
        ibtns.addWidget(del_img)
        ig.addLayout(ibtns)
        media.addWidget(img_grp, 1)

        vid_grp = QtWidgets.QGroupBox(" 🎬 视频（可多选：多段=合集连载） ")
        vg = QtWidgets.QVBoxLayout(vid_grp)
        self.video_list = QtWidgets.QListWidget()
        self.video_list.setMinimumHeight(150)
        vg.addWidget(self.video_list, 1)
        vbtns = QtWidgets.QHBoxLayout()
        add_vid = qth.button(vid_grp, "＋ 添加视频", kind="soft",
                             tip="选择视频文件，可多选：多个视频将作为合集分段，\n逐段发布并自动归入同名合集",
                             onclick=self.on_add_videos)
        del_vid = qth.button(vid_grp, "－ 删除所选", kind="ghost",
                             onclick=self.on_del_video)
        up_btn = qth.button(vid_grp, "↑", kind="ghost",
                            tip="选中项上移（调整分段顺序）",
                            onclick=lambda: self._move_video(-1))
        dn_btn = qth.button(vid_grp, "↓", kind="ghost",
                            tip="选中项下移（调整分段顺序）",
                            onclick=lambda: self._move_video(1))
        for b in (add_vid, del_vid, up_btn, dn_btn):
            vbtns.addWidget(b)
        vg.addLayout(vbtns)
        # 合集名 + 自动编号
        crow = QtWidgets.QHBoxLayout()
        crow.addWidget(QtWidgets.QLabel("🏷️ 合集名:"))
        self.collection_edit = QtWidgets.QLineEdit()
        self.collection_edit.setFixedWidth(140)
        crow.addWidget(self.collection_edit)
        self.auto_numbering = QtWidgets.QCheckBox("多段时标题自动加「第N集」")
        self.auto_numbering.setChecked(True)
        crow.addWidget(self.auto_numbering)
        crow.addStretch(1)
        vg.addLayout(crow)
        # 封面
        cvrow = QtWidgets.QHBoxLayout()
        cvrow.addWidget(QtWidgets.QLabel("🖼️ 封面:"))
        self.cover_edit = QtWidgets.QLineEdit()
        cvrow.addWidget(self.cover_edit, 1)
        pick = qth.button(vid_grp, "选择", kind="soft",
                          tip="选一张封面图，各视频平台统一使用",
                          onclick=self.on_pick_cover)
        cvrow.addWidget(pick)
        cvrow.addWidget(QtWidgets.QLabel("(各平台统一)"))
        vg.addLayout(cvrow)
        media.addWidget(vid_grp, 1)
        rl.addLayout(media, 1)

        # ── 正文格式（纯文本/富文本）──
        fmt_grp = QtWidgets.QGroupBox(" 正文格式（跨平台排版保留） ")
        fg = QtWidgets.QVBoxLayout(fmt_grp)
        frow = QtWidgets.QHBoxLayout()
        self.plain_radio = QtWidgets.QRadioButton(
            "纯文本（用上方正文框，图片追加在文末）")
        self.rich_radio = QtWidgets.QRadioButton(
            "富文本（保留颜色/字号/加粗/图片位置）")
        self.plain_radio.setChecked(True)
        self.plain_radio.toggled.connect(self._on_content_mode_change)
        frow.addWidget(self.plain_radio)
        frow.addWidget(self.rich_radio)
        frow.addStretch(1)
        fg.addLayout(frow)
        frow2 = QtWidgets.QHBoxLayout()
        qth.button(fmt_grp, "① 从剪贴板导入", kind="soft",
                    tip="先在A平台编辑器/135/Word里排版好并复制，\n再回来点此导入",
                    onclick=self.on_import_clipboard)
        qth.button(fmt_grp, "② 导入Word", kind="soft",
                    tip="选择 .docx 文件（图片自动内嵌）",
                    onclick=self.on_import_docx)
        qth.button(fmt_grp, "③ 导入Markdown", kind="soft",
                    tip="选择 .md 文件（本地图片自动内嵌）",
                    onclick=self.on_import_md)
        clear_btn = qth.button(fmt_grp, "清空", kind="ghost",
                               tip="清空已导入的富文本",
                               onclick=self.on_clear_rich)
        for b in fmt_grp.findChildren(QtWidgets.QPushButton)[1:]:
            pass
        # 手动加进 frow2（qth.button 挂 parent 上了 layout 不自动进）
        for b in fmt_grp.findChildren(QtWidgets.QPushButton):
            b.setParent(fmt_grp)
        # 简单处理：重新挂进 frow2
        for b in (fmt_grp.findChildren(QtWidgets.QPushButton)):
            b.hide()
        btns = [
            qth.button(None, "① 从剪贴板导入", "soft", "先在A平台编辑器/135/Word里排版好并复制，\n再回来点此导入", None, None, self.on_import_clipboard),
            qth.button(None, "② 导入Word", "soft", "选择 .docx 文件（图片自动内嵌）", None, None, self.on_import_docx),
            qth.button(None, "③ 导入Markdown", "soft", "选择 .md 文件（本地图片自动内嵌）", None, None, self.on_import_md),
            qth.button(None, "清空", "ghost", "清空已导入的富文本", None, None, self.on_clear_rich),
        ]
        for b in btns:
            frow2.addWidget(b)
        fg.addLayout(frow2)
        self.rich_status = QtWidgets.QLabel(
            "富文本未导入（支持：从A平台/Word复制后点「①从剪贴板导入」）")
        self.rich_status.setObjectName("Hint")
        fg.addWidget(self.rich_status)
        rl.addWidget(fmt_grp)

        # ── 工具行 ──
        toolrow = QtWidgets.QHBoxLayout()
        qth.button(None, "🏷️ 标签素材库", "soft",
                   "保存常用标签组/结尾模板，一键插入正文尾部",
                   None, None, self.open_snippets) and None
        lib_btn = qth.button(None, "🏷️ 标签素材库", "soft",
                             "保存常用标签组/结尾模板，一键插入正文尾部",
                             None, None, self.open_snippets)
        toolrow.addWidget(lib_btn)
        toolrow.addWidget(QtWidgets.QLabel("（标签组/结尾模板，插入到正文尾部）"))
        toolrow.addStretch(1)
        sens_btn = qth.button(None, "🔍 敏感词体检", "soft",
                              "本地扫描广告法极限词/导流词并给替换建议\n（发布前也会自动体检）",
                              None, None, self.on_sensitive_check)
        toolrow.addWidget(sens_btn)
        rl.addLayout(toolrow)

    def _build_bottom(self, parent_layout):
        """发布方式区：半自动/全自动 + 间隔 + 重试 + 主按钮"""
        bar = QtWidgets.QFrame()
        bar.setObjectName("Card")
        qth.shadow(bar)                     # v2.5：轻投影立体感
        bl = QtWidgets.QHBoxLayout(bar)
        bl.setContentsMargins(12, 6, 12, 6)
        bl.setSpacing(16)

        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        sec = QtWidgets.QLabel("③ 发布方式")
        sec.setObjectName("SectionTitle")
        ll.addWidget(sec)
        self.semi_radio = QtWidgets.QRadioButton(
            "半自动（推荐）：自动填好全部内容，各平台由我确认点「发布」")
        self.auto_radio = QtWidgets.QRadioButton(
            "全自动：程序代替点击「发布」（注意：公众号/知乎仍可能有确认弹窗）")
        self.semi_radio.setChecked(True)
        ll.addWidget(self.semi_radio)
        ll.addWidget(self.auto_radio)

        srow = QtWidgets.QHBoxLayout()
        srow.addWidget(QtWidgets.QLabel("平台间等待秒数"))
        self.interval_spin = QtWidgets.QSpinBox()
        self.interval_spin.setRange(0, 120)
        self.interval_spin.setValue(config.DEFAULT_INTERVAL)
        srow.addWidget(self.interval_spin)
        srow.addWidget(QtWidgets.QLabel("｜失败后 5 分钟自动重试一次"))
        self.retry_check = QtWidgets.QCheckBox("自动重试")
        self.retry_check.setChecked(True)
        srow.addWidget(self.retry_check)
        srow.addStretch(1)
        ll.addLayout(srow)

        bl.addWidget(left, 1)

        right = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        self.pub_btn = qth.button(None, "🚀 一键发布", "primary_lg",
                                  "把内容发布到左侧勾选的平台\n· 半自动：自动填好后由你点发布（推荐）\n· 全自动：连发布按钮也自动点",
                                  qth.F_BIG, None, self.on_publish)
        self.pub_btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                   QtWidgets.QSizePolicy.Fixed)
        rl.addWidget(self.pub_btn)
        small = QtWidgets.QHBoxLayout()
        for txt, cmd, hlp in (
                ("保存草稿", self.on_save_draft, "保存当前内容，下次打开自动恢复"),
                ("载入草稿", self.on_load_draft, "把上次保存的内容填回来"),
                ("发布历史", self.on_show_history, "查看历史发布记录（各平台成功/失败）")):
            small.addWidget(qth.button(None, txt, "ghost", hlp, qth.F_S,
                                       None, cmd))
        rl.addLayout(small)
        bl.addWidget(right)
        parent_layout.addWidget(bar)

    def _build_log(self, parent_layout):
        """日志区：复制日志 / 一键导出诊断包 / 收起展开 + 等宽日志框"""
        wrap = QtWidgets.QFrame()
        wrap.setObjectName("Card")
        qth.shadow(wrap)                    # v2.5：轻投影立体感
        wl = QtWidgets.QVBoxLayout(wrap)
        wl.setContentsMargins(10, 4, 10, 6)
        head = QtWidgets.QHBoxLayout()
        head.addWidget(QtWidgets.QLabel(
            "运行日志（如遇某平台页面打不开或改版，可复制此处反馈）"))
        head.addStretch(1)
        self._log_collapsed = False
        self._log_pane_h = 160          # 折叠前日志区高度（展开时还原）
        self.log_toggle_btn = qth.button(
            None, "▾ 收起", "ghost",
            "收起/展开日志区（折叠状态与分隔条尺寸都会自动记住）",
            None, None, self._toggle_log)
        copy_btn = qth.button(None, "📋 复制日志", "ghost",
                               "把日志全部复制到剪贴板，方便直接粘贴给别人",
                               None, None, self.on_copy_log)
        diag_btn = qth.button(None, "📦 一键导出诊断包", "soft",
                              "打包 运行日志+环境信息+自检结果 → zip\n（自动脱敏：授权码/邮箱/用户名已隐藏）\n发给开发者即可远程排查",
                              None, None, self.on_export_diag)
        head.addWidget(self.log_toggle_btn)
        head.addWidget(copy_btn)
        head.addWidget(diag_btn)
        wl.addLayout(head)
        self.log_box = QtWidgets.QPlainTextEdit()
        self.log_box.setObjectName("LogBox")
        self.log_box.setReadOnly(True)
        self.log_box.setMinimumHeight(90)       # 随分隔条可拉高
        self.log_box.setMaximumBlockCount(2000)   # 防无限增长
        wl.addWidget(self.log_box, 1)
        self.log_wrap = wrap
        parent_layout.addWidget(wrap)

    _LOG_COLLAPSED_H = 46          # 折叠后日志卡只剩标题行的高度

    def _apply_log_collapsed(self, collapsed: bool):
        """折叠/展开日志框（只改界面，不写盘）。
        折叠时把腾出来的高度直接让给编辑区，展开时按折叠前的高度还回去。"""
        collapsed = bool(collapsed)
        prev = self._log_collapsed
        self._log_collapsed = collapsed
        self.log_box.setVisible(not collapsed)
        self.log_wrap.setMaximumHeight(
            self._LOG_COLLAPSED_H if collapsed else 16777215)
        self.log_toggle_btn.setText("▴ 展开" if collapsed else "▾ 收起")
        if collapsed == prev:
            return
        sizes = self.main_split.sizes()
        if len(sizes) != 3:
            return
        if collapsed:
            if sizes[2] > self._LOG_COLLAPSED_H:
                self._log_pane_h = sizes[2]
            freed = max(0, sizes[2] - self._LOG_COLLAPSED_H)
            self.main_split.setSizes([sizes[0] + freed, sizes[1],
                                      self._LOG_COLLAPSED_H])
        else:
            want = max(self._LOG_COLLAPSED_H + 60, self._log_pane_h)
            take = max(0, want - sizes[2])
            self.main_split.setSizes([max(0, sizes[0] - take), sizes[1], want])

    def _toggle_log(self):
        self._apply_log_collapsed(not self._log_collapsed)
        self._save_ui_state()

    # ──────────────────── 富文本导入 ────────────────────

    def _on_content_mode_change(self):
        rich = self.rich_radio.isChecked()
        if rich:
            self.body_edit.setPlaceholderText(
                "富文本模式：内容以导入为准，此处正文框仅作备份")
            if not self.rich_html:
                self.rich_status.setText(
                    "请导入内容：在A平台/Word里排版好→全选复制→点「①从剪贴板导入」")
        else:
            self.body_edit.setPlaceholderText("")

    def _set_rich(self, html, source):
        self.rich_html = html
        self.rich_source = source
        self._touch()
        import richtext as _rt
        n_text, n_img = _rt.rich_html_stats(html)
        has_style = ("style=" in html.lower()) or ("<b>" in html.lower()) \
            or ("<strong>" in html.lower())
        style_note = "，含样式" if has_style else "，未检测到样式标记"
        self.rich_status.setText(
            f"已导入（{source}）：约{n_text}字 · {n_img}张图{style_note}")
        self.log(f"✓ 富文本已导入（{source}，约{n_text}字 · {n_img}张图）")
        if not self.rich_radio.isChecked():
            self.rich_radio.setChecked(True)

    def on_import_clipboard(self):
        import richtext as _rt
        html = _rt.get_clipboard_html()
        if not html:
            QtWidgets.QMessageBox.warning(
                self, "提示",
                "剪贴板里没有富文本内容。\n\n"
                "请先在A平台编辑器/Word/135编辑器里：全选内容 → 复制，\n"
                "然后回来点这个按钮。")
            return
        self._set_rich(html, "剪贴板")

    def on_import_docx(self):
        fp, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "选择 Word 文档", "", "Word文档 (*.docx);;所有文件 (*.*)")
        if not fp:
            return
        import richtext as _rt
        html, err = _rt.html_from_docx(fp)
        if not html:
            QtWidgets.QMessageBox.critical(self, "失败", f"Word 转换失败：{err}")
            return
        self._set_rich(html, f"Word：{os.path.basename(fp)}")

    def on_import_md(self):
        fp, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "选择 Markdown 文件", "",
            "Markdown (*.md *.markdown *.txt);;所有文件 (*.*)")
        if not fp:
            return
        try:
            with open(fp, encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "失败", f"文件读取失败：{e}")
            return
        import richtext as _rt
        html, err = _rt.html_from_markdown(text, os.path.dirname(fp))
        if not html:
            QtWidgets.QMessageBox.critical(self, "失败", f"Markdown 转换失败：{err}")
            return
        self._set_rich(html, f"Markdown：{os.path.basename(fp)}")

    def on_clear_rich(self):
        self.rich_html = ""
        self.rich_source = ""
        self.rich_status.setText("富文本未导入")
        self._touch()
        self.log("已清空富文本内容")

    def on_sensitive_check(self):
        """手动体检当前 标题+正文（发布时也会自动体检一次）"""
        title = self.title_edit.text().strip()
        if self.rich_radio.isChecked():
            import richtext as _rt
            text = title + "\n" + _rt.html_to_plaintext(self.rich_html or "")
        else:
            text = title + "\n" + self.body_edit.toPlainText()
        if not text.strip():
            QtWidgets.QMessageBox.information(self, "提示", "先填写标题或正文再体检")
            return
        findings = sensitive.check(text)
        qwin_extra.SensitiveWindow(self, findings, len(text)).show()
        self.log(f"🔍 敏感词体检完成：{sensitive.summarize(findings)}")

    # ──────────────────── 内容操作 ────────────────────

    def _update_counts(self):
        """字数实时统计 + v2.6 平台字数红线（按已勾选平台算最严上限）。
        红/绿/普通三态：超最严上限 → 红字+截取按钮现身；未超 → 普通灰字。"""
        self._touch()
        t = len(self.title_edit.text())
        b = len(self.body_edit.toPlainText())
        p = qth.palette()
        keys = [k for k in ORDER if self.check_vars.get(k)
                and self.check_vars[k].isChecked()]
        rep = title_limits_report(self.title_edit.text(), keys)
        if rep["limit"] > 0:
            ttxt = f"{t}/{rep['limit']} 字（最严：{rep['strictest']}）"
            if rep["over_all"]:
                ttxt += " ⚠超限"
                self.title_count.setStyleSheet(
                    f"color: {p['DANGER']}; font-weight: bold; "
                    "font-size: 9pt; background: transparent;")
                self.title_cut_btn.setVisible(True)
            else:
                self.title_count.setStyleSheet(
                    f"color: {p['TEXT_3']}; font-size: 9pt; "
                    "background: transparent;")
                self.title_cut_btn.setVisible(False)
            # 悬浮看逐平台明细（改版/规则变了去 platforms.py 的 TITLE_LIMIT）
            self.title_count.setToolTip(
                "当前勾选平台标题限制：\n" + "\n".join(rep["detail"]))
        else:
            ttxt = f"{t} 字"
            self.title_count.setStyleSheet(
                f"color: {p['TEXT_3']}; font-size: 9pt; "
                "background: transparent;")
            self.title_cut_btn.setVisible(False)
            self.title_count.setToolTip(
                "勾选平台后，这里会按各平台标题上限实时预警")
        self.title_count.setText(ttxt)
        btxt = f"{b} 字"
        if b > 2000:
            btxt += " ⚠超微博2000字上限"
        elif b > 1000:
            btxt += " （小红书将截断至1000字）"
        self.body_count.setText(btxt)

    def _on_title_cut(self):
        """✂ 一键把标题截到已勾选平台的最严上限（截完红线自动清零）"""
        keys = [k for k in ORDER if self.check_vars.get(k)
                and self.check_vars[k].isChecked()]
        rep = title_limits_report(self.title_edit.text(), keys)
        if rep["limit"] > 0 and rep["over_all"]:
            self.title_edit.setText(
                self.title_edit.text()[:rep["limit"]])
            self.log(f"✂ 标题已截取到 {rep['limit']} 字（{rep['strictest']}上限）；"
                     "想要长标题可取消勾选超限平台后再截取前的原文")
        else:
            QtWidgets.QMessageBox.information(self, "提示", "当前没有超限，无需截取")

    def on_add_images(self):
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "选择图片（可多选）", "",
            "图片 (*.jpg *.jpeg *.png *.gif *.webp *.bmp);;所有文件 (*.*)")
        for fp in files:
            fp2 = self._ensure_image_ok(fp)
            self.img_list.addItem(fp2)
        if files:
            self._touch()
            self.log(f"已添加 {len(files)} 张图片")

    def _ensure_image_ok(self, path: str) -> str:
        """图片体检：>8MB 自动等比压缩（逻辑照搬 tkinter 版）"""
        try:
            if os.path.isfile(path) and os.path.getsize(path) <= 8 * 1024 * 1024:
                return path
            from PIL import Image
            comp_dir = os.path.join(config.DATA_DIR, "compressed")
            os.makedirs(comp_dir, exist_ok=True)
            img = Image.open(path)
            w, h = img.size
            if max(w, h) > 2560:
                ratio = 2560 / max(w, h)
                img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            if img.mode == "RGBA":
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img, mask=img.split()[3])
                img = bg
            out = os.path.join(
                comp_dir, f"c_{int(time.time() * 1000) % 100000000}_"
                + os.path.splitext(os.path.basename(path))[0] + ".jpg")
            quality = 88
            while quality >= 55:
                img.save(out, "JPEG", quality=quality)
                if os.path.getsize(out) <= 8 * 1024 * 1024:
                    break
                quality -= 10
            self.log(f"⚠ 图片超过 8MB 已自动压缩：{os.path.basename(path)} → "
                     f"{round(os.path.getsize(out) / 1024 / 1024, 1)}MB")
            return out
        except Exception as e:
            self.log(f"⚠ 图片体检失败（{type(e).__name__}），仍用原文件")
            return path

    def on_del_image(self):
        for i in sorted(
                set(i.row() for i in self.img_list.selectedIndexes()),
                reverse=True):
            self.img_list.takeItem(i)
        self._touch()

    def on_add_videos(self):
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "选择视频文件（可多选作为合集分段）", "",
            "视频 (*.mp4 *.mov *.avi *.wmv *.flv *.ts *.webm);;所有文件 (*.*)")
        for fp in files:
            self.video_list.addItem(fp)
            try:
                size_mb = os.path.getsize(fp) / 1024 / 1024
                if size_mb > 1024:
                    self.log(f"⚠ 视频高达 {round(size_mb/1024, 1)}GB："
                             f"{os.path.basename(fp)}，部分平台可能拒收")
            except Exception:
                pass
        if files:
            self._touch()
            n = self.video_list.count()
            self.log(f"已添加 {len(files)} 个视频（共{n}个）"
                     + ("，发布时将逐段发布并自动归入合集" if n > 1 else ""))

    def on_del_video(self):
        for i in sorted(
                set(i.row() for i in self.video_list.selectedIndexes()),
                reverse=True):
            self.video_list.takeItem(i)
        self._touch()

    def _move_video(self, d):
        """调整分段顺序（选中项上移/下移）"""
        rows = [i.row() for i in self.video_list.selectedIndexes()]
        if not rows:
            return
        i = rows[0]
        j = i + d
        if 0 <= j < self.video_list.count():
            item = self.video_list.takeItem(i)
            self.video_list.insertItem(j, item)
            self.video_list.setCurrentRow(j)
            self._touch()

    def on_pick_cover(self):
        fp, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "选择视频封面图", "",
            "图片 (*.jpg *.jpeg *.png *.webp *.bmp);;所有文件 (*.*)")
        if fp:
            self.cover_edit.setText(fp)
            self._touch()
            self.log(f"已选视频封面：{os.path.basename(fp)}（各平台统一使用）")

    # ──────────────────── 平台操作 ────────────────────

    def on_login(self, key):
        """打开登录页（扫码登录，登录态长期保留）"""
        plat = PLATFORMS[key]
        self.status_vars[key].setText("等待登录…")
        self.log(f"准备打开 {plat.name} 登录页…")
        self.engine.request_login(key)

    def on_check_all(self, silent=False):
        if not silent:
            self.log("开始检查全部平台登录状态…")
        self.engine.request_check_all()

    def open_hotspot(self):
        if self.hotspot_win is not None:
            try:
                if self.hotspot_win.isVisible():
                    self.hotspot_win.raise_()
                    self.hotspot_win.on_refresh()
                    return
            except Exception:
                pass
        self.hotspot_win = qwin_extra.HotspotWindow(
            self, self.log, self.engine.request_hotspots,
            lambda t: self.title_edit.setText(t))
        self.hotspot_win.show()

    def open_calendar(self):
        qwin_extra.CalendarWindow(self, self.log).show()

    def open_snippets(self):
        qwin_extra.SnippetWindow(self, self.log, self._insert_snippet).show()

    def _insert_snippet(self, it: dict):
        """把素材插入正文尾部：纯文本模式追加文本框；富文本模式追加 <p>。"""
        content = (it.get("content") or "").strip()
        if not content:
            return
        if self.rich_radio.isChecked():
            import html as _html
            paras = "".join(
                f"<p>{_html.escape(line)}</p>"
                for line in content.split("\n") if line.strip())
            self.rich_html = (self.rich_html or "") + paras
            self._set_rich(self.rich_html, self.rich_source or "素材追加")
            self.log("✓ 已追加到富文本尾部（发布时随样式粘贴）")
        else:
            cur = self.body_edit.toPlainText().rstrip("\n")
            sep = "\n\n" if cur else ""
            self.body_edit.setPlainText(cur + sep + content)

    # ──────────────────── 发布 ────────────────────

    def _collect_publish(self):
        """校验+收集发布内容（定时/立即/重试共用）。校验不过返回 None。"""
        keys = [k for k in ORDER if self.check_vars[k].isChecked()]
        if not keys:
            QtWidgets.QMessageBox.warning(self, "提示", "请至少勾选一个发布平台")
            return None
        title = self.title_edit.text().strip()
        body = self.body_edit.toPlainText().strip()
        images = [self.img_list.item(i).text()
                  for i in range(self.img_list.count())]
        videos = [self.video_list.item(i).text()
                  for i in range(self.video_list.count())]
        collection = self.collection_edit.text().strip()
        cover = self.cover_edit.text().strip()
        rich_mode = self.rich_radio.isChecked()
        rich_html = self.rich_html if rich_mode else ""
        if rich_mode and not rich_html:
            QtWidgets.QMessageBox.warning(
                self, "提示",
                "当前是富文本模式，但还没有导入内容。\n\n"
                "请先点「①从剪贴板导入」/「②导入Word」/「③导入Markdown」，\n"
                "或切回纯文本模式使用下方正文框。")
            return None
        if not rich_mode and not title and not body:
            QtWidgets.QMessageBox.warning(self, "提示", "标题和正文不能都为空")
            return None
        if rich_mode:
            import richtext as _rt
            n_text, n_img = _rt.rich_html_stats(rich_html)
            self.log(f"本次发布为富文本模式（约{n_text}字 · {n_img}张图，"
                     "样式将随各平台兼容性保留）")
        if not all(os.path.isfile(p) for p in images):
            QtWidgets.QMessageBox.critical(
                self, "提示",
                "部分图片文件不存在，请重新选择（注意：换电脑或移动过文件夹会导致路径失效）")
            return None
        if not all(os.path.isfile(p) for p in videos):
            QtWidgets.QMessageBox.critical(self, "提示", "部分视频文件不存在，请重新选择")
            return None
        if cover and not os.path.isfile(cover):
            QtWidgets.QMessageBox.critical(self, "提示", "视频封面文件不存在，请重新选择")
            return None
        if len(videos) > 1 and not collection:
            ret = QtWidgets.QMessageBox.question(
                self, "提示",
                f"共 {len(videos)} 段视频但未填合集名。\n\n"
                "建议填写（各平台会自动归入同名合集，标题自动加「第N集」）\n"
                "仍要不加合集直接发布吗？")
            if ret != QtWidgets.QMessageBox.Yes:
                return None

        # 发布前敏感词体检
        check_text = title + "\n" + body
        if rich_mode:
            import richtext as _rt
            check_text = title + "\n" + _rt.html_to_plaintext(rich_html)
        findings = sensitive.check(check_text)
        if findings:
            high = [f for f in findings if f["level"] == "high"]
            self.log(f"🔍 敏感词体检：{sensitive.summarize(findings)}")
            qwin_extra.SensitiveWindow(self, findings, len(check_text)).show()
            if high:
                ret = QtWidgets.QMessageBox.question(
                    self, "敏感词提醒",
                    f"发现 {len(high)} 处高风险词（已打开体检结果窗口）。\n"
                    "建议先修改再发布。仍要继续发布吗？")
                if ret != QtWidgets.QMessageBox.Yes:
                    return None

        # 小红书图数校验
        xhs_ok = bool(images or videos)
        if not xhs_ok and "xiaohongshu" in keys and rich_mode and rich_html:
            import richtext as _rt
            xhs_ok = len(_rt.extract_image_srcs(rich_html)) > 0
        if "xiaohongshu" in keys and not xhs_ok:
            ret = QtWidgets.QMessageBox.question(
                self, "提示",
                "小红书必须至少有 1 张图片或 1 个视频才能发布。\n是否取消勾选小红书并继续？")
            if ret != QtWidgets.QMessageBox.Yes:
                return None
            keys.remove("xiaohongshu")
            self.check_vars["xiaohongshu"].setChecked(False)
            if not keys:
                return None

        content = {"title": title, "body": body, "images": images,
                   "videos": videos,
                   "video": videos[0] if videos else "",
                   "video_cover": cover,
                   "collection": collection,
                   "auto_numbering": bool(self.auto_numbering.isChecked()),
                   "weibo_with_title": True,
                   "html": rich_html}
        mode = "semi" if self.semi_radio.isChecked() else "auto"
        return keys, content, mode, int(self.interval_spin.value())

    def on_publish(self):
        """「🚀 一键发布」：把内容发布到左侧勾选的平台"""
        if self.publishing:
            QtWidgets.QMessageBox.warning(self, "提示",
                                          "当前有发布任务进行中，请等待完成")
            return
        got = self._collect_publish()
        if got is None:
            return
        keys, content, mode, interval = got
        self._execute_publish(keys, content, mode, interval)

    def _execute_publish(self, keys, content, mode, interval, retry=False):
        """实际投递发布任务给引擎（立即发布/失败自动重试共用）"""
        self.publishing = True
        self._pub_anim_start("自动重试中" if retry else "发布中")
        self.pub_btn.setEnabled(False)

        def _done():
            self.publishing = False
            self._pub_anim.stop()            # v2.5：动画停 + 文案/可用性复位
            self.pub_btn.setText("🚀 一键发布")
            self.pub_btn.setEnabled(True)
            self.pub_btn.setStyleSheet("")          # 回到 QSS 默认 primary 样式
            self._save_ui_state()

        self._publish_done_cb = _done
        self.engine.request_publish(keys, content, mode, interval)
        self.log("发布任务已提交，浏览器窗口将自动打开各平台发布页…")

    # ──────────── v2.6 批量登录向导 ────────────












    def _plan_auto_retry(self, pub_results):
        """发布结束且有失败平台时，安排 5 分钟后自动重试（仅一次）"""
        if self._retry_plan is not None:
            return
        failed = [r for r in (pub_results or []) if not r[2]]
        if not failed:
            return
        if not self.retry_check.isChecked():
            names = "、".join(r[1] for r in failed)
            self.log(f"⚠️ 本次失败平台：{names}（自动重试已关闭）")
            return
        last_job = getattr(self.engine, "_last_pub_job", None)
        if last_job is None:
            names = "、".join(r[1] for r in failed)
            self.log(f"⚠️ 本次失败平台：{names}（无法自动重试：原始内容不可用）")
            return
        keys = [r[0] for r in failed if r[3] != "未登录"]
        if not keys:
            self.log("失败平台均为未登录，请先扫码登录（重试无意义，已跳过）")
            return
        names = "、".join(next((r[1] for r in failed if r[0] == k), k)
                         for k in keys)
        self._retry_plan = (keys, last_job["content"],
                            last_job.get("mode", "semi"),
                            last_job.get("interval", 8))
        self._retry_timer = QtCore.QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._retry_fire)
        self._retry_timer.start(5 * 60 * 1000)
        self.log(f"🔁 将于 5 分钟后自动重试失败平台：{names}（关闭软件可取消）")

    def _retry_fire(self):
        plan = self._retry_plan
        self._retry_plan = None
        if plan is None:
            return
        keys, content, mode, interval = plan
        if self.publishing:
            self._retry_plan = plan
            self._retry_timer.start(2 * 60 * 1000)
            return
        self.log(f"🔁 开始自动重试 {len(keys)} 个失败平台…")
        self._execute_publish(keys, content, mode, interval, retry=True)

    def _start_engine(self):
        from engine import Engine
        self.engine = Engine()
        self.engine.log_cb = lambda msg: self.engine_log_q.put(msg)
        self.engine.status_cb = lambda key, val: self.engine_status_q.put((key, val))
        self.engine.alert_cb = lambda p: self.engine_alert_q.put(p)
        self.engine.publish_done_cb = lambda results: self.engine_pub_done_q.put(results or [])
        self.engine.hotspots_cb = lambda data: self.engine_hotspots_q.put(data)
        self.engine.progress_cb = lambda cur, total: self.engine_pub_prog_q.put((cur, total))
        self.engine.start()
        self.log("欢迎使用" + config.APP_NAME + "！")
        # 版权与许可声明（GPL 建议交互程序展示许可证；也让套作版每次启动都替你署名）
        self.log(f"© {config.APP_NAME} v{config.APP_VERSION} · {config.APP_AUTHOR} · "
                 f"开源协议 {config.APP_LICENSE}（分发/衍生须同样开源并保留版权声明）")
        self.log(f"   源码与许可：{config.APP_HOMEPAGE}")
        self.log(f"已支持 {len(ORDER)} 个平台："
                 + "、".join(PLATFORMS[k].name for k in ORDER))
        self.log("步骤：① 首次先点左侧「登录」逐个扫码（一次即可长期保留）")
        self.log("　　　② 填内容 → 勾平台 → 「一键发布」；失效预警见顶部横幅")
        self.log("快捷键：Ctrl+S 存草稿 · Ctrl+Enter 一键发布 · F5 全部体检 · Ctrl+D 导出诊断包")
        self.on_check_all(silent=True)          # 启动静默体检
        self._copyright_gate()                  # 版权区校验（失败反向宣示，不锁死）

    def _copyright_gate(self):
        """版权区校验（防套作·反向宣示）：
        校验失败不禁用程序，而是弹窗+日志大声宣示原作者与官方仓库——
        套作者删版权 = 每次启动替原作者打广告；GPL 合规（只多说一段话）。
        冒烟/自动化模式下只打日志不弹窗（模态窗会卡住自动化退出）。"""
        import integrity
        ok, issues = integrity.verify()
        if ok:
            return
        self.log("⚠️ 版权区校验 FAIL：检测到版权信息被移除或篡改：")
        for it in issues[:10]:
            self.log(f"   · {it}")
        self.log(f"   本软件原作者：{config.APP_AUTHOR} · "
                 f"官方仓库：{config.APP_HOMEPAGE}")
        if os.environ.get("MEDIAHUB_SMOKE"):         # 自动化冒烟：不弹模态窗
            return
        QtWidgets.QMessageBox.warning(
            self, "版权信息不完整",
            "检测到本副本的版权信息被移除或篡改（GPL-3.0 要求保留）。\n\n"
            f"本软件原作者：{config.APP_AUTHOR}\n"
            f"官方仓库：{config.APP_HOMEPAGE}\n\n"
            "如果你是从第三方渠道获得的，建议到官方仓库下载原版；\n"
            "程序仍可继续使用——GPL 赋予每个人修改与运行的自由，\n"
            "但分发衍生版本时必须以 GPL-3.0 同样开源并保留版权声明。")

    def log(self, msg):
        stamp = time.strftime("%H:%M:%S")
        self.log_box.appendPlainText(f"[{stamp}] {msg}")

    def _poll_queues(self):
        """QTimer 版轮询：取 engine 各队列 → 渲染（线程安全铁律）"""
        try:
            while True:
                msg = self.engine_log_q.get_nowait()
                self.log(msg)
        except queue.Empty:
            pass
        try:
            while True:
                key, val = self.engine_status_q.get_nowait()
                self.last_states[key] = val
                dot = self.status_dot_labels.get(key)
                if dot is None:
                    continue
                p = qth.palette()
                if val is True:
                    dot.setText("● 在线")
                    dot.setToolTip("登录状态正常，可直接发布")
                    dot.setStyleSheet(
                        f"color: {p['OK']}; background: transparent; "
                        "font-weight: bold;")
                elif val is False:
                    dot.setText("● 失效")
                    dot.setToolTip(
                        "未登录或登录失效：点卡片下方「登录」重新扫码\n"
                        "（红点会呼吸闪烁提醒）")
                    dot.setStyleSheet(
                        f"color: {p['DANGER']}; background: transparent; "
                        "font-weight: bold;")
                else:
                    dot.setText("○ 未知")
                    dot.setToolTip("尚未体检（点上方「全部重新体检」）")
                    dot.setStyleSheet(
                        f"color: {p['TEXT_3']}; background: transparent;")
        except queue.Empty:
            pass
        self._refresh_summary()              # v2.5：体检状态回写后同步统计行
        try:
            while True:
                payload = self.engine_alert_q.get_nowait()
                self.last_alert = payload
                self.last_alert["checked"] = True    # 体检已结束（失败也要出横幅）
                if payload.get("recovered"):
                    self.log(f"✅ 检测到恢复登录：{'、'.join(payload['recovered'])}")
        except queue.Empty:
            pass
        pub_results = None
        try:
            while True:
                pub_results = self.engine_pub_done_q.get_nowait()
        except queue.Empty:
            pass
        if pub_results is not None and callable(self._publish_done_cb):
            self._publish_done_cb()
            self._publish_done_cb = None
            self.log("✓ 发布流程结束")
            self._plan_auto_retry(pub_results)
        try:
            while True:
                cur, total = self.engine_pub_prog_q.get_nowait()
                if self.publishing:
                    # v2.5：进度交给按钮动画线程渲染（tick 每400ms拼到尾部）
                    self._pub_anim_prog = f"{cur}/{total} 平台"
        except queue.Empty:
            pass
        try:
            while True:
                hot_data = self.engine_hotspots_q.get_nowait()
                if self.hotspot_win is not None:
                    try:
                        hits = self.hotspot_win.refresh_data(hot_data)
                        if hits and mailer.is_ready():
                            self._hot_alert_mail(hits)
                    except Exception:
                        pass
        except queue.Empty:
            pass
        self._update_banner()

    # ──────────────────── 热点关键词邮件提醒 ────────────────────

    _HOT_SENT_PATH_TAIL = "hot_alert_sent.json"

    def _hot_alert_mail(self, hits: dict):
        """热点命中发邮件提醒；同一标题只提醒一次（本地去重）"""
        try:
            import json as _json
            sent_path = os.path.join(config.DATA_DIR, self._HOT_SENT_PATH_TAIL)
            sent = []
            if os.path.isfile(sent_path):
                try:
                    with open(sent_path, encoding="utf-8") as fp:
                        sent = _json.load(fp) or []
                except Exception:
                    sent = []
            fresh = {}
            for kw, titles in hits.items():
                new_t = [t for t in titles if t not in sent]
                if new_t:
                    fresh[kw] = new_t
            if not fresh:
                return
            lines = ["您的订阅关键词命中今日热点：", ""]
            for kw, titles in fresh.items():
                lines.append(f"🎯 {kw}（{len(titles)}条）")
                for t in titles[:10]:
                    lines.append(f"    · {t}")
                lines.append("")
            lines.append("（同一热点标题只会提醒一次；本邮件由本机工具发送）")
            s = mailer.load_settings()
            subject = "【热点雷达】订阅关键词命中：" + "、".join(fresh.keys())[:40]
            body = "\n".join(lines)
            sent_now = [t for titles in fresh.values() for t in titles]

            def _send_bg():
                # SMTP 超时 20s，绝不能占着主线程（界面会卡死）
                try:
                    mailer._send(s, subject, body)
                    self.engine_log_q.put(
                        "📧 热点命中提醒邮件已发送：" + "、".join(fresh.keys()))
                    with open(sent_path, "w", encoding="utf-8") as fp:
                        _json.dump((sent + sent_now)[-500:], fp,
                                   ensure_ascii=False)
                except Exception as e:
                    self.engine_log_q.put(
                        f"✗ 热点提醒邮件发送失败：{type(e).__name__}")

            threading.Thread(target=_send_bg, daemon=True).start()
        except Exception:
            pass

    # ──────────────────── 定时巡检 ────────────────────

    def _schedule_periodic_check(self):
        try:
            self._check_timer.stop()
        except Exception:
            pass
        try:
            minutes = int(mailer.load_settings().get("check_interval_min", 30))
        except Exception:
            minutes = 30
        if minutes > 0:
            self._check_timer = QtCore.QTimer(self)
            self._check_timer.setSingleShot(True)
            self._check_timer.timeout.connect(self._periodic_fire)
            self._check_timer.start(minutes * 60 * 1000)

    def _periodic_fire(self):
        m = mailer.load_settings().get("check_interval_min", 30)
        if not m:
            return
        self.log("⏰ 定时巡检：静默检查各平台登录状态…")
        self.engine.request_check_all()
        self._schedule_periodic_check()

    # ──────────────────── 预警设置弹窗 ────────────────────

    def open_alert_settings(self):
        qwin_extra.AlertSettingsDialog(self, self).exec()

    # ──────────────────── 设置 / 自动检查更新（v1.2） ────────────────────

    def open_settings(self):
        qwin_extra.SettingsDialog(self, self).exec()

    def _maybe_check_update(self):
        """每天首次启动静默查一次新版；开关关闭或今天已查过 → 不发起任何请求"""
        st = uistate.load()
        today = datetime.date.today().isoformat()
        if not updater.should_check(st, today):
            return
        st["update_checked_on"] = today
        uistate.save(st)
        self._upd_bridge = _UpdateBridge(self)
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self):
        info = updater.check()
        if info:
            self._upd_bridge.found.emit(info)

    def _on_update_found(self, info):
        self.log(f"🎉 发现新版本 {info['latest']}（当前 v{info['current']}）")
        qwin_extra.UpdateDialog(self, info).exec()

    # ──────────────────── 日志/诊断 ────────────────────

    def on_copy_log(self):
        try:
            text = self.log_box.toPlainText()
            QtWidgets.QApplication.clipboard().setText(text)
            self.log("✓ 日志已复制到剪贴板，可直接粘贴发送")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "错误", f"复制失败：{e}")

    def on_export_diag(self):
        """导出诊断包：运行日志+环境信息+配置摘要(已脱敏)+自检结果 → zip"""
        try:
            import diagnostics
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "错误", f"诊断模块加载失败：{e}")
            return
        run_check = QtWidgets.QMessageBox.question(
            self, "导出诊断包",
            "是否在导出前先运行一次自动诊断（约10~30秒）？\n\n"
            "选「是」：报告更完整（推荐，故障现场更清晰）\n"
            "选「否」：直接导出当前日志与配置")
        if run_check == QtWidgets.QMessageBox.Yes:
            self.log("正在运行自检以生成最新诊断信息…")
            try:
                import selftest as _st

                def _bg():
                    try:
                        code = _st.run_selftest()
                        self.log(f"自检完成（退出码 {code}），继续导出诊断包…")
                    except Exception as e2:
                        self.log(f"自检异常：{type(e2).__name__}: {e2}")
                    QtCore.QMetaObject.invokeMethod(
                        self, "_do_export_diag_qt",
                        QtCore.Qt.QueuedConnection)
                threading.Thread(target=_bg, daemon=True).start()
                return
            except Exception as e:
                self.log(f"自检启动失败：{e}，改为直接导出")
        self._do_export_diag()

    @QtCore.Slot()
    def _do_export_diag_qt(self):
        """后台自检完成后回到主线程弹保存框（线程安全）"""
        self._do_export_diag()

    def _do_export_diag(self):
        import diagnostics
        now = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"诊断包_{config.APP_NAME}_{now}.zip"
        dest, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "保存诊断包", default_name,
            "ZIP压缩包 (*.zip);;所有文件 (*.*)")
        if not dest:
            self.log("已取消导出")
            return
        gui_log = self.log_box.toPlainText()
        ok, result = diagnostics.export_bundle(gui_log, dest)
        if ok:
            self.log(f"✓ 诊断包已导出：{result}")
            self.log("  （内容已自动脱敏，可放心发送；发给开发者即可协助排查）")
            QtWidgets.QMessageBox.information(
                self, "导出成功",
                f"诊断包已保存：\n{result}\n\n"
                "包含：运行日志、环境信息、配置摘要（已脱敏）、"
                "自检结果、平台状态。\n直接把这个 zip 文件发给开发者即可。")
        else:
            self.log(f"✗ 诊断包导出失败：{result}")
            QtWidgets.QMessageBox.critical(self, "导出失败", f"导出失败：{result}")

    # ──────────────────── 草稿与历史 ────────────────────

    def on_save_draft(self):
        data = self._collect_draft_data()
        try:
            with open(config.DRAFT_PATH, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False, indent=2)
            self.log("✓ 草稿已保存")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def on_load_draft(self):
        if not os.path.isfile(config.DRAFT_PATH):
            QtWidgets.QMessageBox.information(self, "提示", "暂无草稿")
            return
        try:
            with open(config.DRAFT_PATH, encoding="utf-8") as fp:
                data = json.load(fp)
            self._fill_from_draft(data)
            self.log("✓ 草稿已载入")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "错误", f"载入失败：{e}")

    def _fill_from_draft(self, data):
        """把草稿 dict 填回界面（载入/启动恢复共用）"""
        self.title_edit.setText(data.get("title", ""))
        self.body_edit.setPlainText(data.get("body", ""))
        self.img_list.clear()
        for p in data.get("images", []):
            self.img_list.addItem(p)
        self.video_list.clear()
        for p in (data.get("videos") or
                  ([data["video"]] if data.get("video") else [])):
            self.video_list.addItem(p)
        self.collection_edit.setText(data.get("collection", ""))
        self.cover_edit.setText(data.get("video_cover", ""))
        self.auto_numbering.setChecked(bool(data.get("auto_numbering", True)))
        self.rich_html = data.get("rich_html", "") or ""
        self.rich_source = data.get("rich_source", "") or ""
        if data.get("content_mode") == "rich" or self.rich_html:
            if self.rich_html:
                self._set_rich(self.rich_html, self.rich_source or "草稿")
            self.rich_radio.setChecked(True)
        self._update_counts()

    def _load_draft_on_start(self):
        try:
            if os.path.isfile(config.DRAFT_PATH):
                with open(config.DRAFT_PATH, encoding="utf-8") as fp:
                    data = json.load(fp)
                if data.get("title") or data.get("body") or data.get("rich_html"):
                    self._fill_from_draft(data)
                    self.log("已自动恢复上次未发布的草稿内容")
        except Exception:
            pass

    def on_show_history(self):
        qwin_extra.HistoryWindow(self).show()

    # ──────────────────── 退出 ────────────────────

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return
        if self.publishing:
            ret = QtWidgets.QMessageBox.question(
                self, "提示",
                "发布任务仍在进行，强制退出可能漏发平台。确定退出吗？")
            if ret != QtWidgets.QMessageBox.Yes:
                event.ignore()
                return
        if self._draft_dirty:
            self._save_draft_silent()
        self._save_ui_state()
        if self._retry_timer is not None:
            try:
                self._retry_timer.stop()
            except Exception:
                pass
            self._retry_plan = None
            self._retry_timer = None
        try:
            self.engine.stop_now()
        except Exception:
            pass
        self._closing = True
        # 引擎收尾交给后台线程兜底，主界面先关（浏览器由哨兵队列关闭）
        threading.Thread(target=self._wait_engine_quit, daemon=True).start()
        event.accept()

    def _wait_engine_quit(self):
        """后台等引擎线程退出（最多3秒），再清理残留浏览器并硬退出"""
        t = getattr(self.engine, "_thread", None)
        waited = 0.0
        while t is not None and t.is_alive() and waited < 3.0:
            time.sleep(0.2)
            waited += 0.2
        try:
            from engine import kill_stale_browsers
            kill_stale_browsers()
        except Exception:
            pass
        os._exit(0)


# ══════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════

def run():
    global APP
    APP = QtWidgets.QApplication(sys.argv)
    qth.set_theme(uistate.load().get("theme", "light"), APP)
    win = MainWindow()
    win.show()
    smoke = os.environ.get("MEDIAHUB_SMOKE")
    if smoke:
        # 冒烟模式：到时打印标记并正常退出（退出码 0 = 界面构建成功）
        def _smoke_quit():
            print("GUI_SMOKE_OK")
            APP.exit(0)
        QtCore.QTimer.singleShot(
            int(smoke) * 1000 if smoke.isdigit() else 25, _smoke_quit)
    sys.exit(APP.exec())


if __name__ == "__main__":
    run()
