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
  config.py —— 全局配置（改路径/常量只动这一个文件）【社区版】
════════════════════════════════════════════════════════════
【职责】
  集中定义：程序名/版本、所有文件保存路径、超时常量

【社区版说明】
  本仓库是「蜘蛛丝社区版」（开源免费）：支持 6 个主流平台，
  不含多账号矩阵/定时队列/水印生成器/在线选择器更新等 Pro 功能。
  完整版（14 平台 + 全功能 + 授权运营）为闭源付费产品。

【你可能会改的地方】
  · APP_NAME / APP_VERSION   → 程序显示名和版本号
  · DEFAULT_INTERVAL         → 平台间等待秒数（默认8秒，怕风控可加大）
  · LOGIN_TIMEOUT            → 登录扫码等待时间（秒）
  · PROBE_DOG_TIMEOUT        → 探测看门狗超时（秒）；浏览器僵死解僵用

【数据目录说明】
  所有用户数据都存在 C:\\Users\用户名\\AppData\\Local\\SpiderSilk\
  （v1.7 由 MediaHubApp 更名而来，启动时自动迁移旧数据，登录态不丢）
  ├── browser-profile/  浏览器登录状态（删掉=全部平台需重新扫码）
  ├── draft.json        草稿
  ├── history.jsonl     发布历史（每行一条JSON）
  ├── mail_settings.json 预警邮箱配置
  ├── platform_state.json 看门狗的登录状态记录
  └── selftest.log      自检日志
"""
import os
import sys

APP_NAME = "蜘蛛丝社区版"       # 品牌名：蜘蛛一根丝，织网达全网（开源免费版）
APP_TAGLINE = "自媒体多平台一键分发"
APP_VERSION = "1.2.2"            # 社区版 v1.2.2：①修自动更新 UA 编码错误（此前更新检查线上从未成功）②体检/登录探测加看门狗（浏览器僵死不再堵死队列）；v1.2.1 引擎自愈修复见历史（与闭源完整版版本线独立）

# ── 版权与溯源（防套作三件套之一：作者/许可/指纹都在这里集中定义）──
# 署名与仓库地址已替换为真实 GitHub ID（指纹串勿动：那是版权溯源证据）
APP_AUTHOR = "EnoTZ-2009"            # 版权主体（启动日志/界面悬停展示）
APP_LICENSE = "GPL-3.0"                              # 开源许可证
APP_HOMEPAGE = "https://github.com/EnoTZ-2009/spidersilk-community"
SPIDERSILK_FP = "SSCM-9F3A-C4E8-7B21"              # 版权溯源指纹（诊断包/自测会校验）


def is_frozen() -> bool:
    """判断当前是否运行在 PyInstaller 打包后的 EXE 里"""
    return getattr(sys, "frozen", False)


def app_data_dir() -> str:
    """计算用户数据目录（%LOCALAPPDATA%\\SpiderSilk），不存在则创建。
    兼容：若检测到旧版 MediaHubApp 目录，自动整体迁移（老登录态/草稿无损）。"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    d = os.path.join(base, "SpiderSilk")
    legacy = os.path.join(base, "MediaHubApp")     # v1.6及之前的旧目录
    try:
        if os.path.isdir(legacy) and not os.path.isdir(d):
            os.rename(legacy, d)                   # 整体改名迁移，数据无损
        os.makedirs(d, exist_ok=True)
    except Exception:
        # 迁移失败（占用/权限）：优先用新目录，用不了再回退旧目录
        if not os.path.isdir(d):
            try:
                os.makedirs(d, exist_ok=True)
            except Exception:
                d = legacy
                os.makedirs(d, exist_ok=True)
    if not os.path.isdir(d):                       # 极端环境双重保险
        d = os.path.expanduser("~/.spidersilk")
        os.makedirs(d, exist_ok=True)
    return d


DATA_DIR = app_data_dir()                                       # 数据根目录
PROFILE_DIR = os.path.join(DATA_DIR, "browser-profile")          # 浏览器登录状态保存位置
DRAFT_PATH = os.path.join(DATA_DIR, "draft.json")                # 草稿文件
HISTORY_PATH = os.path.join(DATA_DIR, "history.jsonl")           # 发布历史（JSONL：一行一条）

# 平台发布间隔默认秒数（降低风控风险；全自动模式生效）
DEFAULT_INTERVAL = 8

# 登录轮询超时（秒）——用户扫码最多等多久
LOGIN_TIMEOUT = 180
PROBE_DOG_TIMEOUT = 25           # 体检/登录探测看门狗（秒）：探测调用卡死超过该时长→杀该 profile 浏览器解僵，防单线程队列被僵死浏览器挂死（v1.2.2）

# ── 内核切换（Playwright → Patchright 反检测内核）──
# "playwright" = 默认内核（稳定）；"patchright" = 反检测分支（降低自动化特征）
# 【免改源码切换】在本程序数据目录（%LOCALAPPDATA%\SpiderSilk）新建
# engine_backend.txt，内容写一行 patchright 即可覆盖此默认值；
# patchright 未安装时引擎自动回退 playwright，不影响使用。
def _load_backend_override() -> str:
    """读数据目录 engine_backend.txt 的内核覆盖配置（内容不对则忽略）"""
    try:
        p = os.path.join(DATA_DIR, "engine_backend.txt")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fp:
                v = (fp.read() or "").strip().lower()
            if v in ("playwright", "patchright"):
                return v
    except Exception:
        pass
    return "playwright"


ENGINE_BACKEND = _load_backend_override()


def resource_path(rel: str) -> str:
    """把相对路径转成运行时可用的绝对路径。
    兼容 PyInstaller：打包后资源在临时解包目录(_MEIPASS)里，源码时在脚本目录。"""
    if is_frozen():
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, rel)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), rel)






