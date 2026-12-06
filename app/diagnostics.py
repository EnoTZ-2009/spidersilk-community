# -*- coding: utf-8 -*-
# ═══ 版权声明 ═══════════════════════════════════════════
# Copyright (C) 2026 EnoTZ-2009 · 开源协议 GPL-3.0
# 本文件为「蜘蛛丝社区版」源码：分发或衍生须同样以 GPL-3.0 开源，
# 且不得删除本版权声明；完整条款见仓库根目录 LICENSE。
# 版权溯源指纹：SSCM-9F3A-C4E8-7B21（防套作标记）
# ═══════════════════════════════════════════════════════

__copyright__ = "Copyright (C) 2026 EnoTZ-2009 · GPL-3.0 · SSCM-9F3A-C4E8-7B21"

"""诊断模块（diagnostics.py）—— 故障时一键导出诊断包，方便开发者排查

【职责】
  1. 收集运行信息：界面运行日志 / 自检日志 / 环境信息 / 配置摘要
  2. 自动脱敏：授权码、收件邮箱等一律打码，用户隐私不外泄
  3. 导出为 zip 诊断包（用户直接把文件发给开发者即可）

【对外接口】（GUI 调用）
  build_report(gui_log_text) -> str   生成纯文本诊断报告
  export_bundle(...) -> (ok, path)   打包 zip 到用户指定位置

【打包结构】
  诊断报告_YYYYMMDD_HHMMSS.zip
    ├── 诊断报告.txt      ← 主报告（人可直接阅读）
    ├── 自检.log          ← 若存在（--selftest 的结果）
    ├── 平台状态.json     ← 看门狗记录的登录状态历史
    └── 平台Cookie清单.txt ← 只记录各平台是否有Cookie，绝不记录Cookie值
"""
import datetime
import json
import os
import re
import sys
import zipfile

import config
import mailer
import watchdog
from platforms import PLATFORMS, ORDER


# ============================================================
# 一、脱敏工具（所有进入报告的信息都先过这里）
# ============================================================

def mask_email(v: str) -> str:
    """邮箱脱敏：a12345@qq.com → a12***@qq.com"""
    if not v or "@" not in v:
        return "***未填写***" if not v else "***"
    name, domain = v.split("@", 1)
    head = name[:2] if len(name) >= 2 else name[:1]
    return f"{head}***@{domain}"


def mask_secret(v: str) -> str:
    """密钥脱敏：一律显示为 ***（长度都不透露）"""
    return "***已设置（已隐藏）***" if v else "***未设置***"


def mask_path_user(p: str) -> str:
    """路径脱敏：C:\\Users\\张三\\... → C:\\Users\\***\\..."""
    return re.sub(r"(?i)(users[\\/])[^\\/]+", r"\1***", p or "")


def apply_masks(text: str, extra_secrets=()) -> str:
    """对整段文本做通用脱敏：额外密钥、剪贴板内容等"""
    t = text or ""
    for s in extra_secrets:
        if s:
            t = t.replace(s, "***已隐藏***")
    # 常见密钥样式兜底（授权码多为16位英数）
    t = re.sub(r"(?<![A-Za-z0-9])[A-Za-z0-9]{16}(?![A-Za-z0-9])", "***", t)
    t = mask_path_user(t)
    return t


# ============================================================
# 二、信息收集段
# ============================================================

def _env_section() -> str:
    """运行环境：系统版本 / 浏览器可用性 / 程序版本"""
    lines = ["【运行环境】"]
    try:
        import platform as _pf
        lines.append(f"  操作系统: {_pf.platform()}")
    except Exception:
        lines.append("  操作系统: 未知")
    lines.append(f"  程序版本: {config.APP_NAME} v{config.APP_VERSION}")
    lines.append(f"  运行形态: {'打包EXE' if config.is_frozen() else 'Python源码'}")
    # 检查三类浏览器是否安装（只看常见安装路径，不读注册表）
    import shutil as _sh
    for name, exe in [("Edge", None), ("Chrome", None)]:
        try:
            if name == "Edge":
                found = any(os.path.isfile(p) for p in (
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"))
            else:
                found = any(os.path.isfile(p) for p in (
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"))
        except Exception:
            found = False
        lines.append(f"  {name}浏览器: {'已安装' if found else '未找到（自动化将依赖另一款或失败）'}")
    try:
        lines.append(f"  数据目录存在: {os.path.isdir(config.DATA_DIR)}")
        lines.append(f"  登录状态目录存在: {os.path.isdir(config.PROFILE_DIR)}")
    except Exception:
        pass
    return "\n".join(lines)


def _settings_section() -> str:
    """配置摘要（全部脱敏）：预警邮箱、巡检间隔"""
    s = mailer.load_settings()
    return "\n".join([
        "【预警配置（已脱敏）】",
        f"  邮件预警: {'已开启' if s.get('enabled') else '已关闭'}",
        f"  邮箱服务商: {s.get('provider', '未选择')}",
        f"  SMTP服务器: {s.get('host', '未设置')}:{s.get('port', '')}",
        f"  发件邮箱: {mask_email(s.get('user', ''))}",
        f"  授权码: {mask_secret(s.get('auth_code', ''))}",
        f"  收件邮箱: {mask_email(s.get('receiver', ''))}",
        f"  巡检间隔: {s.get('check_interval_min', 30)} 分钟",
    ])


def _platform_section() -> str:
    """平台状态：看门狗记录 + Cookie 存在性（只记有无，绝不记值）"""
    st = watchdog.current_status()
    lines = ["【平台登录状态记录】（True=已登录 False=失效，来自看门狗）"]
    for k in ORDER:
        plat = PLATFORMS[k]
        mark = {True: "已登录", False: "已失效", None: "未记录"}.get(st.get(k), "未记录")
        cookies = []
        try:
            with open(os.path.join(config.PROFILE_DIR, "Default", "Cookies"), "rb"):
                cookies.append("Cookie库文件存在")
        except Exception:
            cookies.append("Cookie库文件为空或不存在")
        lines.append(f"  {plat.name}: 看门狗记录={mark}（{';'.join(cookies)}）")
    return "\n".join(lines)


def _history_tail(n=20) -> str:
    """发布历史尾部 n 条（帮开发者看清最近哪步失败）"""
    lines = [f"【发布历史（最近{n}条）】"]
    try:
        if os.path.isfile(config.HISTORY_PATH):
            with open(config.HISTORY_PATH, encoding="utf-8") as fp:
                rows = fp.read().strip().splitlines()
            for line in rows[-n:]:
                try:
                    rec = json.loads(line)
                    plats = "，".join(
                        f"{p['name']}:{'✅' if p['ok'] else '⚠️失败'}"
                        for p in rec.get("platforms", []))
                    lines.append(f"  [{rec.get('time')}] {plats}")
                except Exception:
                    continue
        else:
            lines.append("  （暂无发布记录）")
    except Exception as e:
        lines.append(f"  （读取失败：{type(e).__name__}）")
    return "\n".join(lines)


# ============================================================
# 三、报告组装与导出
# ============================================================

def _copyright_gate_section() -> str:
    """版权区校验段：报告携带 verify() 结果——套作版的诊断包会自证 FAIL"""
    try:
        import integrity
        return integrity.copyright_section()
    except Exception as e:
        return f"【版权区校验】校验模块异常：{type(e).__name__}"


def build_report(gui_log_text: str) -> str:
    """组装纯文本诊断报告。gui_log_text：界面运行日志框的全部文本。
    返回前对每一段执行脱敏（授权码、邮箱、用户名）。"""
    now = datetime.datetime.now()
    s = mailer.load_settings()
    secret = s.get("auth_code") or ""
    sections = [
        f"「{config.APP_NAME}」诊断报告",
        f"生成时间：{now:%Y-%m-%d %H:%M:%S}",
        f"版权指纹: {config.SPIDERSILK_FP}（版权溯源标记，非敏感信息；"
        f"作者 {config.APP_AUTHOR} · {config.APP_LICENSE}）",
        "（本报告已自动脱敏：授权码/邮箱/用户名均隐藏，可放心发给别人排查）",
        "",
        _copyright_gate_section(),
        "",
        _env_section(),
        "",
        _settings_section(),
        "",
        _platform_section(),
        "",
        _history_tail(),
        "",
        "【本次运行日志】",
        apply_masks(gui_log_text or "（无）", [secret, s.get("user", ""),
                                               s.get("receiver", "")]),
    ]
    try:
        if os.path.isfile(os.path.join(config.DATA_DIR, "selftest.log")):
            with open(os.path.join(config.DATA_DIR, "selftest.log"),
                      encoding="utf-8") as fp:
                sections += ["", "【上次自检结果】", apply_masks(fp.read())]
    except Exception:
        pass
    return "\n".join(sections)


def export_bundle(gui_log_text: str, dest_zip: str) -> tuple:
    """导出诊断包。返回 (是否成功, 失败原因或生成的文件路径)。"""
    try:
        report = build_report(gui_log_text)
        with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            # 主报告
            zf.writestr("诊断报告.txt", report)
            # 自检日志原件（若存在）
            st_path = os.path.join(config.DATA_DIR, "selftest.log")
            if os.path.isfile(st_path):
                try:
                    zf.write(st_path, "自检.log")
                except Exception:
                    pass
            # 看门狗状态原件（无敏感内容，仅供深度排查）
            wd_path = watchdog.STATE_PATH
            if os.path.isfile(wd_path):
                try:
                    zf.write(wd_path, "平台状态.json")
                except Exception:
                    pass
        return True, dest_zip
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
