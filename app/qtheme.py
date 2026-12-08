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
  qtheme.py —— Qt 版 UI 主题模块（社区版 v1.1 黑白极简改版）
════════════════════════════════════════════════════════════
【职责】
  社区版统一的 Qt 设计系统（tkinter 后备版已随社区版移除）：
  · 两套调色板（LIGHT / DARK），亮/暗即时切换（视觉延续）
  · set_theme(name)：重写模块变量 + 对全局 QApplication 重载 QSS
    —— Qt 的样式表是运行时属性，改完即时生效，无需重启界面
  · qss(app)：生成整套 QSS（圆角按钮/卡片/输入框/列表/表格/滚动条/菜单）

【为什么切主题不需要重启】
  Qt 的 styleSheet 是「运行时可变属性」：重新 app.setStyleSheet(...) 后
  所有控件立即重新求值（repolish），圆角/颜色/悬停全部刷新。
  这就是当初 tkinter 做不到、迁到 Qt 的核心收益之一。

【v1.1 视觉改版：黑白极简（本次）】
  参照管理后台 + iOS 风格的参考图，把原来的「靛蓝紫渐变」整体换成
  「黑白灰阶 + 发丝描边 + 大圆角」：
  · 主色 = 墨黑（亮色）/ 纸白（暗色），不再用彩色渐变
  · 彩色只留给语义：在线绿 / 警告橙 / 失效红 / 体检蓝
  · 卡片：白底 + 1px 发丝边 + 14px 圆角，投影降到几乎不可见
  · 控件：10px 圆角；聚焦不用光圈，改成描边变墨色（不抖布局）
  · 复选/单选/下拉箭头/微调箭头：改用 _icons() 现场画的小图标，
    风格统一（原生控件的箭头是灰蓝色，和黑白主题不搭）
  · 选中态统一「墨底白字」（列表项/下拉项/页签），与参考图侧栏一致
  · 新增调色板键 ON_PRIMARY（主色上的文字色，亮色=白/暗色=黑），
    社区版只此一套调色板，LIGHT/DARK 键集合必须一致（自测会断言）

【想改整体风格？】
  改对应调色板（LIGHT / DARK dict）里的键值即可；
  想加第三套主题（比如护眼绿）：再写一个 dict + 注册进 THEMES。
"""
import os

from PySide6 import QtCore, QtGui, QtWidgets

# ──────────────────────────── 双主题调色板 ────────────────────────────
# 灰阶命名约定（方便换肤时对照）：
#   BG=页面底  CARD=卡片/控件面  BORDER=发丝线  HOVER_BORDER=悬停描边
#   TEXT=正文  TEXT_2=次要  TEXT_3=弱化（说明/占位）
#   PRIMARY=主色（亮色=墨黑 / 暗色=纸白） ON_PRIMARY=主色上的字

LIGHT = dict(
    PRIMARY="#0B0C0E", PRIMARY_DARK="#000000", PRIMARY_HOVER="#2B2E33",
    PRIMARY_SOFT="#F2F3F5", ON_PRIMARY="#FFFFFF",
    BG="#F6F7F9", CARD="#FFFFFF", BORDER="#E7E9EC", HOVER_BORDER="#CFD3D9",
    TEXT="#0B0C0E", TEXT_2="#5B6068", TEXT_3="#9AA0A8",
    OK="#12B76A", OK_BG="#ECFDF3",
    WARN="#F79009", WARN_BG="#FFFAEB",
    DANGER="#F04438", DANGER_BG="#FEF3F2",
    INFO="#2E90FA", INFO_BG="#EFF8FF",
    LOG_BG="#0F1115", LOG_FG="#D5D8DC",
    TAB_BG="#F2F3F5", HEAD_BG="#FAFAFB", SCROLL="#D5D8DC",
    SCROLL_TROUGH="#F6F7F9", SCROLL_ACTIVE="#B4B9C1",
    ENTRY_BG="#FFFFFF", TOPBAR_FG2="#9AA0A8",
    TOPBAR="#F2F3F5",              # 顶栏底：浅灰（比页面底略深，比白卡片低一档）
    TOPBAR2="#F2F3F5",             # 历史遗留键（已无渐变，留着备用）
    CARD_HOVER="#FAFAFB",          # 卡片悬停底色（几乎不变，只提亮一丝）
)

DARK = dict(
    PRIMARY="#F5F6F7", PRIMARY_DARK="#FFFFFF", PRIMARY_HOVER="#D7DADF",
    PRIMARY_SOFT="#1F2227", ON_PRIMARY="#0B0C0E",
    BG="#0B0C0E", CARD="#15171A", BORDER="#25282D", HOVER_BORDER="#3A3E45",
    TEXT="#F5F6F7", TEXT_2="#B2B7BE", TEXT_3="#7B818A",
    OK="#32D583", OK_BG="#0C2A1D",
    WARN="#FDB022", WARN_BG="#2B2108",
    DANGER="#F97066", DANGER_BG="#2D1515",
    INFO="#53B1FD", INFO_BG="#0C1F2F",
    LOG_BG="#0A0B0D", LOG_FG="#C9CDD3",
    TAB_BG="#1F2227", HEAD_BG="#1A1D21", SCROLL="#3A3E45",
    SCROLL_TROUGH="#0B0C0E", SCROLL_ACTIVE="#585E67",
    ENTRY_BG="#1A1D21", TOPBAR_FG2="#7B818A",
    TOPBAR="#111316",              # 暗色顶栏：介于页面底和卡片之间（对应亮色的浅灰）
    TOPBAR2="#111316",
    CARD_HOVER="#1A1D21",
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
    g["UI_ON_PRIMARY"] = p["ON_PRIMARY"]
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


# ──────────────────────────── v1.1 图标（现场绘制） ────────────────────────────
# 为什么不用系统自带箭头：原生 QComboBox/QSpinBox 的箭头是灰蓝色、
# 复选框打勾是系统样式，和黑白主题放一起很脏。
# 这里用 Pillow 画 4 张 32px 透明小图写进临时目录，QSS 用 url() 引用；
# 颜色跟着调色板走，切主题时重画。Pillow 缺失就优雅降级（只填色不画图标）。

_ICON_DIR = os.path.join(os.environ.get("TEMP", "."), "spider-silk-ui")


def _icons(p: dict) -> dict:
    """按当前调色板生成图标文件，返回 {名字: 路径}；失败返回 {}"""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return {}
    try:
        os.makedirs(_ICON_DIR, exist_ok=True)
    except Exception:
        return {}
    out = {}

    def _mk(name, rgba, lines, w_ratio=0.13):
        """画一张 32px 透明底折线图标（lines = 折线点列表的列表）"""
        size = 32
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for pts in lines:
            d.line(pts, fill=rgba, width=max(2, int(size * w_ratio)),
                   joint="curve")
        path = os.path.join(_ICON_DIR, name)
        im.save(path)
        out[name] = path.replace("\\", "/")

    def _rgb(hexstr):
        h = hexstr.lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)

    s = 32
    # 复选框对勾（画在主色底上 → 用 ON_PRIMARY）
    _mk("check.png", _rgb(p["ON_PRIMARY"]),
        [[(s * .24, s * .53), (s * .43, s * .71), (s * .77, s * .31)]])
    # 下拉/微调箭头（次要文字色）
    _mk("chev_down.png", _rgb(p["TEXT_2"]),
        [[(s * .22, s * .38), (s * .5, s * .66), (s * .78, s * .38)]],
        w_ratio=0.11)
    _mk("chev_up.png", _rgb(p["TEXT_2"]),
        [[(s * .22, s * .62), (s * .5, s * .34), (s * .78, s * .62)]],
        w_ratio=0.11)
    return out


# ──────────────────────────── QSS 生成（核心） ────────────────────────────

def qss(app: QtWidgets.QApplication):
    """生成整套 QSS 并应用到 app（主题切换时重跑即全界面即时变色）。

    QSS 相比经典控件样式多拿三样：
      · border-radius 圆角（经典控件无真圆角——迁 Qt 的主因）
      · :hover / :pressed 声明式悬停反馈（不用手写事件绑定）
      · QToolTip/QScrollBar/QMenu 等原生吃样式（经典控件不吃）"""
    p = palette()
    ic = _icons(p)
    # 图标规则：有图就引用，没图（没装 Pillow）就只填色不画图案
    check_img = f'image: url("{ic["check.png"]}");' if "check.png" in ic else ""
    chev_down = (f'image: url("{ic["chev_down.png"]}");'
                 if "chev_down.png" in ic else "")
    chev_up = (f'image: url("{ic["chev_up.png"]}");'
               if "chev_up.png" in ic else "")
    app.setStyleSheet(f"""
    /* ── 全局基底 ── */
    /* 注意：这里故意不给 QWidget 设背景色——只让窗口（QMainWindow/QDialog）
       刷页面底色，其余控件一律透明。否则卡片里的普通容器（QWidget）会
       拿页面底色把白色卡片盖脏。控件自己的底色由各自的规则给。 */
    QWidget {{ color: {p['TEXT']};
               font-family: "{FAMILY}"; font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {p['BG']}; }}
    /* 标签默认透明底：否则会拿页面底色盖住所在卡片的白色 */
    QLabel {{ background: transparent; }}

    /* ── 顶栏（白底 + 底部发丝线；按钮=描边胶囊） ── */
    #TopBar {{ background: {p['TOPBAR']}; border: none;
               border-bottom: 1px solid {p['BORDER']}; }}
    #TopBar QLabel {{ background: transparent; color: {p['TEXT']};
                      font-size: 14pt; font-weight: bold; }}
    #TopBar QLabel#TopBarSub {{ color: {p['TOPBAR_FG2']}; font-size: 9pt;
                                font-weight: normal; }}
    QPushButton#TopBarBtn {{
        background: {p['CARD']}; color: {p['TEXT_2']};
        border: 1px solid {p['BORDER']}; border-radius: 14px;
        padding: 5px 14px; font-size: 9pt; }}
    QPushButton#TopBarBtn:hover {{
        background: {p['PRIMARY_SOFT']}; color: {p['TEXT']};
        border-color: {p['HOVER_BORDER']}; }}
    QPushButton#TopBarBtn:pressed {{ background: {p['HEAD_BG']}; }}

    /* ── 预警横幅（底色由 _banner_style 动态给，这里只管形状） ── */
    #Banner {{ border: none; border-radius: 12px; }}
    #Banner QLabel {{ background: transparent; font-size: 9pt; }}

    /* ── 卡片（白底 + 发丝边 + 14px 圆角；悬停只提亮一丝） ── */
    #Card {{ background: {p['CARD']}; border: 1px solid {p['BORDER']};
             border-radius: 14px; }}
    #Card:hover {{ background: {p['CARD_HOVER']};
                   border-color: {p['HOVER_BORDER']}; }}

    /* ── 平台统计行（胶囊：勾选/在线/失效一眼看清） ── */
    QLabel#SummaryBar {{
        background: {p['PRIMARY_SOFT']}; color: {p['TEXT_2']};
        border-radius: 12px; padding: 5px 12px; font-size: 9pt;
        font-weight: bold; }}

    /* ── 按钮体系（五种 kind，objectName 区分） ── */
    QPushButton {{
        background: {p['CARD']}; color: {p['TEXT_2']};
        border: 1px solid {p['BORDER']}; border-radius: 10px;
        padding: 6px 14px; font-size: 9pt; }}
    QPushButton:hover {{ background: {p['PRIMARY_SOFT']}; color: {p['TEXT']};
                         border-color: {p['HOVER_BORDER']}; }}
    QPushButton:pressed {{ background: {p['HEAD_BG']}; color: {p['TEXT']}; }}
    QPushButton:disabled {{ color: {p['TEXT_3']}; background: {p['BG']};
                            border-color: {p['BORDER']}; }}

    /* 主按钮：纯墨色实心（暗色主题自动翻成纸白底黑字），按压加深。
       两种尺寸：#BtnPrimary 中号（弹窗/常规操作）/ #BtnPrimaryLg 大号（一键发布） */
    QPushButton#BtnPrimary, QPushButton#BtnPrimaryLg {{
        background: {p['PRIMARY']}; color: {p['ON_PRIMARY']}; border: none;
        font-weight: bold; }}
    QPushButton#BtnPrimary {{ border-radius: 12px; font-size: 10pt;
                              padding: 8px 22px; }}
    QPushButton#BtnPrimaryLg {{ border-radius: 14px; font-size: 13pt;
                                padding: 12px 34px; }}
    QPushButton#BtnPrimary:hover, QPushButton#BtnPrimaryLg:hover {{
        background: {p['PRIMARY_HOVER']}; }}
    QPushButton#BtnPrimary:pressed, QPushButton#BtnPrimaryLg:pressed {{
        background: {p['PRIMARY_DARK']}; }}
    QPushButton#BtnPrimary:disabled, QPushButton#BtnPrimaryLg:disabled {{
        background: {p['BORDER']}; color: {p['TEXT_3']}; }}

    /* soft：浅灰实心；悬停翻成墨底白字（与参考图「选中态」一致） */
    QPushButton#BtnSoft {{
        background: {p['PRIMARY_SOFT']}; color: {p['TEXT']};
        border: 1px solid transparent; border-radius: 10px; }}
    QPushButton#BtnSoft:hover {{ background: {p['PRIMARY']};
                                 color: {p['ON_PRIMARY']}; }}
    QPushButton#BtnSoft:pressed {{ background: {p['PRIMARY_DARK']};
                                   color: {p['ON_PRIMARY']}; }}

    QPushButton#BtnWarn {{
        background: {p['WARN']}; color: {p['ON_PRIMARY']}; border: none;
        border-radius: 10px; }}
    QPushButton#BtnWarn:hover {{ background: {p['WARN_BG']};
                                 color: {p['WARN']};
                                 border: 1px solid {p['WARN']}; }}

    /* danger：平时白底红字，悬停才染红（不抢视线） */
    QPushButton#BtnDanger {{
        background: {p['CARD']}; color: {p['DANGER']};
        border: 1px solid {p['BORDER']}; border-radius: 10px;
        padding: 6px 14px; }}
    QPushButton#BtnDanger:hover {{ background: {p['DANGER_BG']};
                                  border-color: {p['DANGER']}; }}
    QPushButton#BtnDanger:pressed {{ background: {p['DANGER_BG']}; }}

    /* ── 输入区（白底 + 发丝边；聚焦=描边变墨色，2px 与 padding 对冲不抖） ── */
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox, QDateEdit {{
        background: {p['ENTRY_BG']}; color: {p['TEXT']};
        border: 1px solid {p['BORDER']}; border-radius: 10px;
        padding: 6px 10px; selection-background-color: {p['PRIMARY']};
        selection-color: {p['ON_PRIMARY']}; }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
    QSpinBox:focus, QComboBox:focus, QDateEdit:focus {{
        border: 2px solid {p['TEXT']}; padding: 5px 9px; }}
    QLineEdit:disabled, QPlainTextEdit:disabled, QTextEdit:disabled {{
        background: {p['BG']}; color: {p['TEXT_3']}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ {chev_down} width: 12px; height: 12px; }}
    QSpinBox::up-button, QSpinBox::down-button {{
        border: none; width: 20px; background: transparent; }}
    QSpinBox::up-arrow {{ {chev_up} width: 10px; height: 10px; }}
    QSpinBox::down-arrow {{ {chev_down} width: 10px; height: 10px; }}
    /* 下拉面板：白底 + 圆角 + 选中墨底白字 */
    QComboBox QAbstractItemView {{
        background: {p['CARD']}; color: {p['TEXT']};
        border: 1px solid {p['BORDER']}; border-radius: 10px;
        padding: 4px; outline: none;
        selection-background-color: {p['PRIMARY']};
        selection-color: {p['ON_PRIMARY']}; }}

    /* ── 列表/表格（图片/视频/平台清单/发布历史） ── */
    QListWidget, QTreeWidget, QTreeView, QTableWidget, QTableView {{
        background: {p['CARD']}; color: {p['TEXT']};
        border: 1px solid {p['BORDER']}; border-radius: 10px;
        padding: 4px; outline: none; }}
    QListWidget::item {{ padding: 6px 8px; border-radius: 8px; }}
    QListWidget::item:hover {{ background: {p['PRIMARY_SOFT']}; }}
    QListWidget::item:selected {{ background: {p['PRIMARY']};
                                  color: {p['ON_PRIMARY']}; }}
    QListWidget::item:selected:hover {{ background: {p['PRIMARY_HOVER']};
                                        color: {p['ON_PRIMARY']}; }}
    QTreeWidget::item, QTreeView::item, QTableView::item {{
        padding: 4px 6px; border-radius: 6px; }}
    QTreeWidget::item:selected, QTreeView::item:selected,
    QTableView::item:selected {{ background: {p['PRIMARY']};
                                 color: {p['ON_PRIMARY']}; }}

    QHeaderView::section {{
        background: {p['HEAD_BG']}; color: {p['TEXT_3']};
        border: none; border-bottom: 1px solid {p['BORDER']};
        padding: 8px 6px; font-size: 9pt; }}
    QTableWidget {{ gridline-color: {p['BORDER']}; }}
    /* 列表/表格聚焦时不要 Qt 默认的白色焦点框，改成略深的描边 */
    QListWidget:focus, QTreeWidget:focus, QTreeView:focus,
    QTableWidget:focus, QTableView:focus {{
        border: 1px solid {p['HOVER_BORDER']}; }}

    /* ── 分组框（图片/视频/正文格式区） ── */
    QGroupBox {{
        background: {p['CARD']}; color: {p['TEXT_2']};
        border: 1px solid {p['BORDER']}; border-radius: 12px;
        margin-top: 14px; padding: 8px; font-size: 9pt; }}
    QGroupBox::title {{
        subcontrol-origin: margin; left: 12px; padding: 0 6px;
        color: {p['TEXT_2']}; }}

    /* ── 复选/单选（方=5px 圆角，勾上=墨底白勾；圆=正圆点） ── */
    QCheckBox, QRadioButton {{ background: transparent;
                               color: {p['TEXT_2']}; padding: 3px;
                               spacing: 6px; }}
    QCheckBox:hover, QRadioButton:hover {{ color: {p['TEXT']}; }}
    QCheckBox::indicator {{ width: 16px; height: 16px;
                            border: 1px solid {p['HOVER_BORDER']};
                            border-radius: 5px; background: {p['CARD']}; }}
    QCheckBox::indicator:hover {{ border-color: {p['TEXT']}; }}
    QCheckBox::indicator:checked {{ background: {p['PRIMARY']};
                                    border-color: {p['PRIMARY']};
                                    {check_img} }}
    QRadioButton::indicator {{ width: 16px; height: 16px;
                               border: 1px solid {p['HOVER_BORDER']};
                               border-radius: 8px; background: {p['CARD']}; }}
    QRadioButton::indicator:hover {{ border-color: {p['TEXT']}; }}
    QRadioButton::indicator:checked {{ background: {p['PRIMARY']};
                                       border-color: {p['PRIMARY']}; }}

    /* ── 滑块（水印工坊的透明度/字号） ── */
    QSlider::groove:horizontal {{ height: 4px; border-radius: 2px;
                                  background: {p['BORDER']}; }}
    QSlider::sub-page:horizontal {{ background: {p['PRIMARY']};
                                    border-radius: 2px; }}
    QSlider::handle:horizontal {{ width: 14px; height: 14px;
                                  margin: -6px 0; border-radius: 7px;
                                  background: {p['CARD']};
                                  border: 2px solid {p['PRIMARY']}; }}

    /* ── 页签（授权/历史等弹窗） ── */
    QTabWidget::pane {{ border: 1px solid {p['BORDER']};
                       border-radius: 12px; top: -1px; }}
    QTabBar::tab {{ background: transparent; color: {p['TEXT_2']};
                    border: none; border-radius: 8px;
                    padding: 6px 14px; margin-right: 4px; }}
    QTabBar::tab:hover {{ background: {p['PRIMARY_SOFT']};
                          color: {p['TEXT']}; }}
    QTabBar::tab:selected {{ background: {p['PRIMARY']};
                             color: {p['ON_PRIMARY']}; }}

    /* ── 右键菜单 ── */
    QMenu {{ background: {p['CARD']}; border: 1px solid {p['BORDER']};
             border-radius: 10px; padding: 6px; }}
    QMenu::item {{ padding: 6px 18px; border-radius: 6px;
                   color: {p['TEXT_2']}; }}
    QMenu::item:selected {{ background: {p['PRIMARY']};
                            color: {p['ON_PRIMARY']}; }}
    QMenu::separator {{ height: 1px; background: {p['BORDER']};
                        margin: 4px 8px; }}

    /* ── 滚动区（平台列表/内容区外层）：本身不画底色和边框 ── */
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}

    /* ── 滚动条（窄 + 圆角 + 无槽底） ── */
    QScrollBar:vertical {{
        background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{
        background: {p['SCROLL']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['SCROLL_ACTIVE']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QScrollBar:horizontal {{
        background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{
        background: {p['SCROLL']}; border-radius: 5px; min-width: 30px; }}
    QScrollBar::handle:horizontal:hover {{ background: {p['SCROLL_ACTIVE']}; }}

    /* ── 可拖拽分隔条（主体/发布栏/日志、平台列/编辑区）：平时隐形，悬停显形 ── */
    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {p['SCROLL']}; }}
    QSplitter::handle:vertical {{ height: 10px; }}
    QSplitter::handle:horizontal {{ width: 10px; }}

    /* ── 标签细化 ── */
    QLabel#TitleCount, QLabel#BodyCount {{ color: {p['TEXT_3']};
                                           font-size: 9pt; }}
    QLabel#SectionTitle {{ color: {p['TEXT']}; font-size: 10pt;
                           font-weight: bold; }}
    QLabel#Hint {{ color: {p['TEXT_3']}; font-size: 9pt; }}

    /* ── 悬停气泡（墨底白字，和主按钮同一套语言） ── */
    QToolTip {{
        background: {p['TEXT']}; color: {p['CARD']};
        border: none; border-radius: 8px; padding: 6px 10px;
        font-size: 9pt; }}

    /* ── 日志区（#property；聚焦时不吃输入框描边，维持暗底原样） ── */
    QPlainTextEdit#LogBox {{
        background: {p['LOG_BG']}; color: {p['LOG_FG']};
        border: none; border-radius: 10px; font-family: Consolas;
        padding: 8px 10px; }}
    QPlainTextEdit#LogBox:focus {{ border: none; padding: 8px 10px; }}
    """)
    for f in list(_FADES):        # 主题换了，悬停渐变的两端颜色也得跟着换
        try:
            f.set_colors(*_fade_colors())
        except RuntimeError:      # 控件已经销毁
            _FADES.remove(f)


# ──────────────────────────── 轻投影（容器立体感） ────────────────────────────

def shadow(widget, radius=24, alpha=18, dy=2):
    """给容器挂一处极淡的投影（QGraphicsDropShadowEffect 封装）。
    【使用规矩】
      · 一个 widget 只能挂一个 QGraphicsEffect——挂过的别再挂（会顶掉）
      · v1.1 起卡片靠发丝边分层，投影只给少数大容器用，且必须淡
      · 投影会画出控件边界之外，需相邻布局留有几px间距才不被兄弟控件盖住
      · 放进 QScrollArea 的容器别挂投影（会被视口裁掉）"""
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
    kind ∈ primary / primary_lg / soft / ghost / danger / warn
    v1.1：danger 也改成走 QSS（原来写死内联样式 → 切主题时不变色）；
          primary 拆成中号（弹窗用）和 primary_lg 大号（一键发布用）"""
    b = QtWidgets.QPushButton(text, parent)
    if kind == "primary":
        b.setObjectName("BtnPrimary")
    elif kind == "primary_lg":
        b.setObjectName("BtnPrimaryLg")
    elif kind == "soft":
        b.setObjectName("BtnSoft")
    elif kind == "warn":
        b.setObjectName("BtnWarn")
    elif kind == "danger":
        b.setObjectName("BtnDanger")
    # ghost：无 objectName，走全局 QPushButton 默认样式
    if font is not None:
        b.setFont(font)
    if width:
        b.setFixedWidth(width)
    if tip:
        b.setToolTip(tip)
    if onclick:
        # clicked 带 checked 参数：直接连会让 lambda k=key 的默认参数被 checked 顶掉
        b.clicked.connect(lambda *_a: onclick())
    b.setCursor(QtCore.Qt.PointingHandCursor)
    for k, v in kw.items():        # 保留扩展位（如 setProperty 用法）
        try:
            getattr(b, k)(v)
        except Exception:
            pass
    return b


# ──────────────────────────── 悬停 / 按下颜色渐变 ────────────────────────────
# QSS 没有 transition，:hover / :pressed 只能瞬间变色。这里用两段
# QVariantAnimation 逐帧改写按钮的内联样式：鼠标进出播 hover 段，
# 按下/松开播 press 段。控件自己的内联样式优先级高于全局 QSS，所以全局的
# :hover 会被盖掉，颜色完全由这里决定；切主题时 qss() 会回来重算一遍。

_FADES = []


def _mix_hex(c1: str, c2: str, t: float) -> str:
    """两个 #RRGGBB 按 t（0~1）线性插值"""
    a, b = c1.lstrip("#"), c2.lstrip("#")
    return "#%02X%02X%02X" % tuple(
        round(int(a[i:i + 2], 16) + (int(b[i:i + 2], 16) - int(a[i:i + 2], 16)) * t)
        for i in (0, 2, 4))


def _fade_colors():
    """顶栏胶囊按钮的四个状态色（base / hover / press / disabled）
    press 用 PRIMARY_HOVER 而不是 PRIMARY_DARK：悬停已经是墨色，
    再往黑里压肉眼看不出来，按下改压成深灰才看得出「按下去了」。"""
    p = palette()
    return (dict(bg=p["CARD"], fg=p["TEXT_2"], bd=p["BORDER"]),
            dict(bg=p["PRIMARY"], fg=p["ON_PRIMARY"], bd=p["PRIMARY"]),
            dict(bg=p["PRIMARY_HOVER"], fg=p["ON_PRIMARY"], bd=p["PRIMARY_HOVER"]),
            dict(bg=p["BG"], fg=p["TEXT_3"], bd=p["BORDER"]))


class HoverFade(QtCore.QObject):
    """给按钮挂「悬停 + 按下」两段颜色过渡。

    t = 悬停进度（base → hover），p = 按下进度（当前色 → press）。
    最终色 = mix(mix(base, hover, t), press, p)。
    """

    def __init__(self, widget, base, hover, press, dis, dur=160):
        super().__init__(widget)
        self.w = widget
        self.t = 0.0
        self.p = 0.0
        self.hover_anim = self._mk_anim(dur, "t")
        self.press_anim = self._mk_anim(90, "p")
        self.set_colors(base, hover, press, dis)
        widget.installEventFilter(self)

    def _mk_anim(self, dur, attr):
        a = QtCore.QVariantAnimation(self)
        a.setDuration(dur)
        a.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        a.valueChanged.connect(lambda v, k=attr: self._step(k, v))
        return a

    def eventFilter(self, obj, ev):
        if obj is self.w:
            et = ev.type()
            if et == QtCore.QEvent.Enter:
                self._run(self.hover_anim, "t", 1.0)
            elif et == QtCore.QEvent.MouseButtonPress:
                self._run(self.press_anim, "p", 1.0)
            elif et == QtCore.QEvent.MouseButtonRelease:
                self._run(self.press_anim, "p", 0.0, dur=140)
            elif et in (QtCore.QEvent.Leave, QtCore.QEvent.Hide):
                self._run(self.hover_anim, "t", 0.0)
                self._run(self.press_anim, "p", 0.0)
        return False

    def _run(self, anim, attr, to: float, dur=None):
        anim.stop()
        if dur:
            anim.setDuration(dur)
        anim.setStartValue(float(getattr(self, attr)))
        anim.setEndValue(to)
        anim.start()

    def _step(self, attr, v):
        setattr(self, attr, float(v))
        self._render()

    def set_colors(self, base, hover, press, dis):
        self.base, self.hover, self.press, self.dis = base, hover, press, dis
        self._render()

    def _render(self):
        c = {k: _mix_hex(_mix_hex(self.base[k], self.hover[k], self.t),
                         self.press[k], self.p) for k in self.base}
        self.w.setStyleSheet(
            f"QPushButton {{ background: {c['bg']}; color: {c['fg']};"
            f" border: 1px solid {c['bd']}; }}"
            f"QPushButton:disabled {{ background: {self.dis['bg']};"
            f" color: {self.dis['fg']}; border-color: {self.dis['bd']}; }}")


def hover_fade(widget, dur=160):
    """给按钮挂悬停 + 按下渐变；返回 HoverFade（主题切换时由 qss() 自动重算颜色）"""
    f = HoverFade(widget, *_fade_colors(), dur=dur)
    _FADES.append(f)
    return f


def topbar_button(parent, text, tip=None, onclick=None, **kw):
    """顶栏里的描边胶囊按钮：白底 + 发丝边；悬停 160ms 渐变成「墨底白字」，
    按下再压深一档、松开弹回"""
    b = QtWidgets.QPushButton(text, parent)
    b.setObjectName("TopBarBtn")
    b.setCursor(QtCore.Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    if onclick:
        b.clicked.connect(lambda *_a: onclick())
    for k, v in kw.items():
        try:
            getattr(b, k)(v)
        except Exception:
            pass
    hover_fade(b)
    return b
