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
  qtheme.py —— Qt 版 UI 主题模块（v2.0 PySide6 界面层 / v2.5 视觉精修）
════════════════════════════════════════════════════════════
【职责】
  与 tkinter 版 theme.py 平行的 Qt 设计系统：
  · 两套调色板（LIGHT / DARK），色值与 tkinter 版一致（视觉延续）
  · set_theme(name)：重写模块变量 + 对全局 QApplication 重载 QSS
    —— Qt 的样式表是运行时属性，改完即时生效，无需重启界面
  · qss(app)：生成整套 QSS（圆角按钮/卡片边框/输入框/列表/表格/滚动条）

【为什么切主题不需要重启】
  Qt 的 styleSheet 是「运行时可变属性」：重新 app.setStyleSheet(...) 后
  所有控件立即重新求值（repolish），圆角/颜色/悬停全部刷新。
  这就是当初 tkinter 做不到、迁到 Qt 的核心收益之一。

【按钮风格】
  primary 主按钮 / soft 浅色 / ghost 灰按钮 / danger 危险 / warn 警告
  —— 悬停变色由 QSS :hover 承担（tkinter 版要手写 bind，这里声明式搞定）

【想改整体风格？】
  改对应调色板（LIGHT / DARK dict）里的键值即可；
  想加第三套主题（比如护眼绿）：再写一个 dict + 注册进 THEMES。

【v2.5 视觉精修（本次新增）】
  · TOPBAR2 / CARD_HOVER 两个调色板新键（渐变终点 / 卡片悬停底色）
  · 顶栏横向渐变 + 顶栏按钮玻璃感（rgba 白）
  · 主按钮纵向渐变 + :pressed 下沉 2px（padding 互换实现，不抖布局）
  · 输入框聚焦光圈（2px 边框 + padding 减 1px 对冲，内容区不缩）
  · #SummaryBar 统计行胶囊样式（配合 main_qt 平台统计）
  · shadow() 容器轻投影工具（main_qt 里挂三大容器）
"""
import os

from PySide6 import QtCore, QtGui, QtWidgets

# ──────────────────────────── 双主题调色板 ────────────────────────────

LIGHT = dict(
    PRIMARY="#4F46E5", PRIMARY_DARK="#3F37C9", PRIMARY_HOVER="#6366F1",
    PRIMARY_SOFT="#EEF2FF",
    BG="#F3F4F6", CARD="#FFFFFF", BORDER="#E5E7EB", HOVER_BORDER="#C7D2FE",
    TEXT="#111827", TEXT_2="#4B5563", TEXT_3="#9CA3AF",
    OK="#059669", OK_BG="#ECFDF5",
    WARN="#D97706", WARN_BG="#FFFBEB",
    DANGER="#DC2626", DANGER_BG="#FEF2F2",
    INFO="#2563EB", INFO_BG="#EFF6FF",
    LOG_BG="#1E1E2E", LOG_FG="#D6DAE8",
    TAB_BG="#E5E7EB", HEAD_BG="#F9FAFB", SCROLL="#D1D5DB",
    SCROLL_TROUGH="#F3F4F6", SCROLL_ACTIVE="#9CA3AF",
    ENTRY_BG="#FAFAFC", TOPBAR_FG2="#C7D2FE",
    TOPBAR="#4F46E5",               # 顶栏底（亮色=主色）
    TOPBAR2="#7C3AED",              # v2.5：顶栏渐变终点（鏶→紫罗兰，看得出的渐变）
    CARD_HOVER="#F5F6FE",           # v2.5：卡片悬停底色（微带紫的提亮）
)

DARK = dict(
    PRIMARY="#818CF8", PRIMARY_DARK="#6366F1", PRIMARY_HOVER="#A5B4FC",
    PRIMARY_SOFT="#312E81",
    BG="#111318", CARD="#1B1F27", BORDER="#2A3040", HOVER_BORDER="#4F46E5",
    TEXT="#E5E7EB", TEXT_2="#B3B9C4", TEXT_3="#7C8494",
    OK="#34D399", OK_BG="#06281D",
    WARN="#FBBF24", WARN_BG="#2A1D05",
    DANGER="#F87171", DANGER_BG="#2A1212",
    INFO="#60A5FA", INFO_BG="#0C1A2E",
    LOG_BG="#0B0D12", LOG_FG="#B3B9C4",
    TAB_BG="#2A3040", HEAD_BG="#161A22", SCROLL="#3A4150",
    SCROLL_TROUGH="#111318", SCROLL_ACTIVE="#5A6170",
    ENTRY_BG="#161A22", TOPBAR_FG2="#818CF8",
    TOPBAR="#181C27",              # 顶栏底：暗色用深板岩
    TOPBAR2="#232E58",             # v2.5：暗顶栏渐变终点（板岩→深蓶，拉出层次）
    CARD_HOVER="#212637",           # v2.5：卡片悬停底色（微亮一档）
)

THEMES = {"light": LIGHT, "dark": DARK}    # 主题注册表
_current = "light"

# ──────────────────────────── 应用调色板到模块变量 ────────────────────────────


def _apply(name: str):
    """把指定主题的调色板写入模块级 UI_* 变量（界面代码直接引用）"""
    p = THEMES.get(name, LIGHT)
    g = globals()
    g["UI_PRIMARY"] = p["PRIMARY"]
    g["UI_PRIMARY_DARK"] = p["PRIMARY_DARK"]
    g["UI_PRIMARY_HOVER"] = p["PRIMARY_HOVER"]
    g["UI_PRIMARY_SOFT"] = p["PRIMARY_SOFT"]
    g["UI_BG"] = p["BG"]
    g["UI_CARD"] = p["CARD"]
    g["UI_BORDER"] = p["BORDER"]
    g["UI_TEXT"] = p["TEXT"]
    g["UI_TEXT_2"] = p["TEXT_2"]
    g["UI_TEXT_3"] = p["TEXT_3"]
    g["UI_OK"] = p["OK"]; g["UI_OK_BG"] = p["OK_BG"]
    g["UI_WARN"] = p["WARN"]; g["UI_WARN_BG"] = p["WARN_BG"]
    g["UI_DANGER"] = p["DANGER"]; g["UI_DANGER_BG"] = p["DANGER_BG"]
    g["UI_INFO"] = p["INFO"]; g["UI_INFO_BG"] = p["INFO_BG"]
    g["UI_LOG_BG"] = p["LOG_BG"]
    g["UI_LOG_FG"] = p["LOG_FG"]
    g["UI_ENTRY_BG"] = p["ENTRY_BG"]
    g["UI_TOPBAR"] = p["TOPBAR"]
    g["UI_TOPBAR_FG2"] = p["TOPBAR_FG2"]
    g["_current"] = name


_apply("light")          # 初始快照


def current() -> str:
    """当前主题名（light / dark）"""
    return _current


def palette() -> dict:
    """当前主题的调色板 dict（生成 QSS 用）"""
    return THEMES.get(_current, LIGHT)


def set_theme(name: str, app=None):
    """切换主题：重写模块变量 + （给了 app 就）重载全局 QSS 即时生效。"""
    global _current
    if name not in THEMES:
        name = "light"
    _apply(name)
    if app is not None:
        qss(app)


def toggle(app=None) -> str:
    """亮/暗互切，返回切换后的主题名"""
    set_theme("dark" if _current == "light" else "light", app)
    return _current


# ──────────────────────────── 字体套装 ────────────────────────────
FAMILY = "Microsoft YaHei UI"          # 中文界面统一字体族
F_T = QtGui.QFont(FAMILY, 10)                     # 正文
F_S = QtGui.QFont(FAMILY, 9)                      # 辅助说明
F_B = QtGui.QFont(FAMILY, 11)                     # 卡片标题
F_B.setBold(True)
F_H1 = QtGui.QFont(FAMILY, 15)                    # 顶栏标题
F_H1.setBold(True)
F_BIG = QtGui.QFont(FAMILY, 13)                   # 主按钮（一键发布）
F_BIG.setBold(True)
F_MONO = QtGui.QFont("Consolas", 9)               # 日志/等宽


# ──────────────────────────── 悬停气泡提示 ────────────────────────────
class ToolTip(QtWidgets.QToolTip):
    """Qt 自带 QToolTip 按 QSS 染色（见 qss() 的 QToolTip 规则）。"""


def tip(widget, text: str):
    """给控件挂悬停说明（Qt 方式：设置 toolTip，样式走全局 QSS）"""
    widget.setToolTip(text)


# ──────────────────────────── QSS 生成（核心） ────────────────────────────

def qss(app: QtWidgets.QApplication):
    """生成整套 QSS 并应用到 app（主题切换时重跑即全界面即时变色）。

    结构与 tkinter 版 theme.style_ttk() 对应，但 Qt 版多拿三样：
      · border-radius 圆角（tkinter 无真圆角——迁 Qt 的主因）
      · :hover / :pressed 声明式悬停反馈（不用手写事件绑定）
      · QToolTip/QScrollBar 等原生吃样式（tkinter 经典控件不吃）"""
    p = palette()
    app.setStyleSheet(f"""
    /* ── 全局基底 ── */
    QWidget {{ background: {p['BG']}; color: {p['TEXT']};
               font-family: "{FAMILY}"; font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {p['BG']}; }}

    /* ── 顶栏（v2.5：横向渐变 + 玻璃感按钮 + 底部高光线） ── */
    #TopBar {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 {p['TOPBAR']}, stop:1 {p['TOPBAR2']});
        border: none; border-bottom: 1px solid rgba(255,255,255,0.10); }}
    #TopBar QLabel {{ background: transparent; color: white;
                      font-size: 15pt; font-weight: bold; }}
    #TopBar QLabel#TopBarSub {{ color: {p['TOPBAR_FG2']}; font-size: 9pt;
                                font-weight: normal; }}
    QPushButton#TopBarBtn {{
        background: rgba(255,255,255,0.13); color: white; border: none;
        border-radius: 6px; padding: 5px 14px; font-size: 9pt; }}
    QPushButton#TopBarBtn:hover {{ background: rgba(255,255,255,0.24); }}
    QPushButton#TopBarBtn:pressed {{
        background: rgba(255,255,255,0.17);
        padding-top: 7px; padding-bottom: 3px; }}

    /* ── 预警横幅 ── */
    #Banner {{ border: none; }}
    #Banner QLabel {{ background: transparent; font-size: 9pt; }}

    /* ── 卡片（圆角 + 细边框；v2.5 悬停描边主色 + 底色提亮一档） ── */
    #Card {{ background: {p['CARD']}; border: 1px solid {p['BORDER']};
             border-radius: 10px; }}
    #Card:hover {{ background: {p['CARD_HOVER']};
                   border-color: {p['HOVER_BORDER']}; }}

    /* ── v2.5 平台统计行（胶囊：勾选/在线/失效一眼看清） ── */
    QLabel#SummaryBar {{
        background: {p['PRIMARY_SOFT']}; color: {p['PRIMARY']};
        border-radius: 10px; padding: 4px 12px; font-size: 9pt;
        font-weight: bold; }}

    /* ── 按钮体系（五种 kind，objectName 区分） ── */
    QPushButton {{
        background: {p['CARD']}; color: {p['TEXT_2']};
        border: 1px solid {p['BORDER']}; border-radius: 6px;
        padding: 5px 12px; font-size: 9pt; }}
    QPushButton:hover {{ background: {p['ENTRY_BG']}; }}
    QPushButton:pressed {{ background: {p['HEAD_BG']}; }}
    QPushButton:disabled {{ color: {p['TEXT_3']}; }}

    /* v2.5 主按钮：纵向渐变（亮端→暗端）+ 下边黑紫暗沿（果冻立体）+
       按压下沉（文字+2px & 暗沿压扁）——三重反馈 */
    QPushButton#BtnPrimary {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 {p['PRIMARY_HOVER']}, stop:1 {p['PRIMARY_DARK']});
        color: white; border: none;
        border-bottom: 3px solid rgba(0,0,0,0.38);
        border-radius: 8px;
        font-size: 13pt; font-weight: bold; padding: 10px 34px; }}
    QPushButton#BtnPrimary:hover {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 {p['PRIMARY_HOVER']}, stop:1 {p['PRIMARY']}); }}
    /* 按下位移感：文字下沉2px + 暗沿压缩成1px = 真实的按钮按入 */
    QPushButton#BtnPrimary:pressed {{
        padding-top: 12px; padding-bottom: 8px;
        border-bottom: 1px solid rgba(0,0,0,0.38); }}
    QPushButton#BtnPrimary:disabled {{ background: {p['TEXT_3']}; color: {p['BG']}; }}

    QPushButton#BtnSoft {{
        background: {p['PRIMARY_SOFT']}; color: {p['PRIMARY']};
        border: 1px solid {p['BORDER']}; border-radius: 6px; }}
    QPushButton#BtnSoft:hover {{
        background: {p['PRIMARY']}; color: white; }}

    QPushButton#BtnWarn {{
        background: #F59E0B; color: white; border: none;
        border-radius: 6px; }}
    QPushButton#BtnWarn:hover {{ background: #FBBF24; }}

    /* ── 输入区（v2.5：聚焦光圈——边框加粗到2px同时padding减1px，
       内容区尺寸不变 → 不抖动；背景同时提亮到卡片色） ── */
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
        background: {p['ENTRY_BG']}; color: {p['TEXT']};
        border: 1px solid {p['BORDER']}; border-radius: 6px;
        padding: 5px 8px; selection-background-color: {p['PRIMARY_SOFT']};
        selection-color: {p['PRIMARY']}; }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
    QSpinBox:focus, QComboBox:focus {{
        background: {p['CARD']}; border: 2px solid {p['PRIMARY']};
        padding: 4px 7px; }}
    QLineEdit:disabled, QPlainTextEdit:disabled {{
        background: {p['BG']}; color: {p['TEXT_3']}; }}

    /* ── 列表（图片/视频/平台清单） ── */
    QListWidget, QTreeWidget, QTreeView, QTableWidget, QTableView {{
        background: {p['ENTRY_BG']}; color: {p['TEXT']};
        border: 1px solid {p['BORDER']}; border-radius: 6px; }}
    QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
    QListWidget::item:selected {{
        background: {p['PRIMARY_SOFT']}; color: {p['PRIMARY']}; }}
    QListWidget::item:hover {{ background: {p['HEAD_BG']}; }}

    QHeaderView::section {{
        background: {p['HEAD_BG']}; color: {p['TEXT_2']};
        border: none; border-bottom: 1px solid {p['BORDER']};
        padding: 6px; font-size: 9pt; font-weight: bold; }}

    /* ── 分组框（图片/视频/正文格式区） ── */
    QGroupBox {{
        background: {p['CARD']}; color: {p['TEXT_2']};
        border: 1px solid {p['BORDER']}; border-radius: 8px;
        margin-top: 12px; padding: 6px; font-size: 9pt; }}
    QGroupBox::title {{
        subcontrol-origin: margin; left: 10px; padding: 0 4px;
        color: {p['TEXT_2']}; }}

    /* ── 复选/单选 ── */
    QCheckBox, QRadioButton {{ background: transparent;
                               color: {p['TEXT_2']}; padding: 3px; }}
    QCheckBox:hover, QRadioButton:hover {{ color: {p['TEXT']}; }}

    /* ── 滚动条（窄 + 随主题；QSS 原生吃样式） ── */
    QScrollBar:vertical {{
        background: {p['SCROLL_TROUGH']}; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{
        background: {p['SCROLL']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['SCROLL_ACTIVE']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{
        background: {p['SCROLL_TROUGH']}; height: 10px; margin: 0; }}
    QScrollBar::handle:horizontal {{
        background: {p['SCROLL']}; border-radius: 5px; min-width: 30px; }}
    QScrollBar::handle:horizontal:hover {{ background: {p['SCROLL_ACTIVE']}; }}

    /* ── 标签细化 ── */
    QLabel#TitleCount, QLabel#BodyCount {{ color: {p['TEXT_3']};
                                           font-size: 9pt; }}
    QLabel#SectionTitle {{ color: {p['TEXT_2']}; font-size: 10pt;
                           font-weight: bold; }}
    QLabel#Hint {{ color: {p['TEXT_3']}; font-size: 9pt; }}

    /* ── 悬停气泡 ── */
    QToolTip {{
        background: #111827; color: #F9FAFB; border: 1px solid {p['BORDER']};
        border-radius: 6px; padding: 6px 10px; font-size: 9pt; }}

    /* ── 日志区（#property；聚焦时不吃输入框光圈，维持暗底原样） ── */
    QPlainTextEdit#LogBox {{
        background: {p['LOG_BG']}; color: {p['LOG_FG']};
        border: none; border-radius: 6px; font-family: Consolas; }}
    QPlainTextEdit#LogBox:focus {{ border: none; padding: 5px 8px; }}
    """)


# ──────────────────────────── v2.5 轻投影（容器立体感） ────────────────────────────

def shadow(widget, radius=18, alpha=48, dy=3):
    """给容器挂一处柔和投影（QGraphicsDropShadowEffect 封装）。
    【使用规矩】
      · 一个 widget 只能挂一个 QGraphicsEffect——挂过的别再挂（会顶掉）
      · 只给少数大容器用（右侧编辑卡/底部发布条/日志卡）；投影越多越费渲染
      · 投影会画出控件边界之外，需相邻布局留有几px间距才不被兄弟控件盖住
      · 挂投影后该 widget 的子控件渲染会经过离屏缓冲（静态控件无感）"""
    eff = QtWidgets.QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(radius)
    eff.setOffset(0, dy)
    eff.setColor(QtGui.QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(eff)
    return eff


# ──────────────────────────── 按钮工厂 ────────────────────────────

def button(parent, text, kind="ghost", tip=None, font=None,
           width=None, onclick=None, **kw):
    """按钮工厂：统一 objectName → QSS 自动配 kind 风格（悬停/按下原生支持）。
    kind ∈ primary / soft / ghost / danger / warn（danger 用 ghost + 红字）"""
    b = QtWidgets.QPushButton(text, parent)
    if kind == "primary":
        b.setObjectName("BtnPrimary")
    elif kind == "soft":
        b.setObjectName("BtnSoft")
    elif kind == "warn":
        b.setObjectName("BtnWarn")
    elif kind == "danger":
        b.setObjectName("BtnDanger")
        b.setStyleSheet(f"color: {palette()['DANGER']}; background: "
                        f"{palette()['CARD']}; border: 1px solid "
                        f"{palette()['BORDER']}; border-radius: 6px; "
                        "padding: 5px 12px;")
    # ghost：无 objectName，走全局 QPushButton 默认样式
    if font is not None:
        b.setFont(font)
    if width:
        b.setFixedWidth(width)
    if tip:
        b.setToolTip(tip)
    if onclick:
        b.clicked.connect(onclick)
    b.setCursor(QtCore.Qt.PointingHandCursor)
    for k, v in kw.items():        # 保留扩展位（如 setProperty 用法）
        try:
            getattr(b, k)(v)
        except Exception:
            pass
    return b
