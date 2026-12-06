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
 mailer.py —— 邮件预警（SMTP 配置存取 + 发送）
════════════════════════════════════════════════════════════
【职责】
  · 预警邮箱配置的 保存/读取/校验（mail_settings.json，仅存本机）
  · 发送 测试邮件 / 失效预警邮件 / 恢复通知邮件

【发送会经 SMTP_PRESETS 预设】
  QQ邮箱/163/126/Outlook 一键选择；"自定义"可手填任意服务器。

【GUI 交互】
  send_test()   → 预警设置弹窗的「发送测试邮件」按钮
  send_alert()  → engine 检测到状态翻转时调用（内部已做去重）

【你可能会改的地方】
  · 想加新邮箱服务商 → 在 SMTP_PRESETS 字典加一行 {"host":..., port":465, "ssl_mode":"ssl"}
  · 邮件文案 → send_alert() 里的 lines 列表
"""
import datetime
import json
import os
import smtplib
import ssl
from email.header import Header
from email.mime.text import MIMEText

import config

SETTINGS_PATH = os.path.join(config.DATA_DIR, "mail_settings.json")

# 常见邮箱服务商预设（中国用户最常用的一键选择）
# ssl_mode: "ssl"=SSL加密(465端口) / "starttls"=STARTTLS(587端口)
SMTP_PRESETS = {
    "QQ邮箱":   {"host": "smtp.qq.com",            "port": 465, "ssl_mode": "ssl"},
    "163邮箱":  {"host": "smtp.163.com",           "port": 465, "ssl_mode": "ssl"},
    "126邮箱":  {"host": "smtp.126.com",           "port": 465, "ssl_mode": "ssl"},
    "Outlook":  {"host": "smtp-mail.outlook.com",  "port": 587, "ssl_mode": "starttls"},
    "自定义（手动填写）": {"host": "",              "port": 465, "ssl_mode": "ssl"},
}

# 配置默认值（第一次使用/配置文件损坏时兜底）
DEFAULT_SETTINGS = {
    "enabled": False,            # 是否启用邮件预警
    "provider": "QQ邮箱",         # 预设名
    "host": "smtp.qq.com",       # SMTP 服务器
    "port": 465,                 # 端口
    "ssl_mode": "ssl",           # ssl | starttls
    "user": "",                  # 发件邮箱
    "auth_code": "",             # SMTP 授权码（不是邮箱登录密码！）
    "receiver": "",              # 收件邮箱（可以填自己）
    "check_interval_min": 30,    # 巡检间隔（分钟），0 = 仅启动时检查一次
}

# 授权码获取指引（显示在设置弹窗里）
QQ_HELP = ("QQ邮箱授权码获取方式：网页版 QQ邮箱 → 设置 → 账号 → "
           "「POP3/IMAP/SMTP服务」开启 → 生成授权码。网易邮箱同理。")


def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    try:
        if os.path.isfile(SETTINGS_PATH):
            with open(SETTINGS_PATH, encoding="utf-8") as fp:
                loaded = json.load(fp)
            if isinstance(loaded, dict):
                data.update(loaded)
    except Exception:
        pass
    return data


def save_settings(s: dict):
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as fp:
        json.dump(s, fp, ensure_ascii=False, indent=2)


def is_ready(s: dict = None) -> bool:
    s = s or load_settings()
    return bool(s.get("enabled") and s.get("host") and s.get("user")
                and s.get("auth_code") and s.get("receiver"))


def _send(s: dict, subject: str, body: str):
    """底层发送，抛异常即失败"""
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = s["user"]
    msg["To"] = s["receiver"]
    if s.get("ssl_mode") == "ssl":
        server = smtplib.SMTP_SSL(s["host"], int(s["port"]), timeout=20,
                                  context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(s["host"], int(s["port"]), timeout=20)
        server.ehlo()
        server.starttls(context=ssl.create_default_context())
    try:
        server.login(s["user"], s["auth_code"])
        server.sendmail(s["user"], [s["receiver"]], msg.as_string())
    finally:
        try:
            server.quit()
        except Exception:
            pass


def send_test(s: dict = None):
    """发送测试邮件，返回 (ok, err)"""
    s = s or load_settings()
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    subject = "【一键分发】预警邮箱测试成功"
    body = ("恭喜，预警邮箱绑定成功！\n\n"
            "今后当检测到平台登录失效/恢复时，会自动发送邮件到本邮箱：\n"
            "  · 同一平台 24 小时内最多提醒一次，不做邮件轰炸\n"
            "  · 平台恢复登录时也会发一封恢复通知\n\n"
            f"发件邮箱：{s.get('user')}\n"
            f"绑定时间：{now}\n\n（本邮件由您电脑上的工具自动发送，请勿回复）")
    try:
        _send(s, subject, body)
        return True, ""
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def send_alert(failed_names, recovered_names, s: dict = None):
    """预警邮件：failed_names 失效平台列表；recovered_names 恢复平台列表。
    返回 (ok, err)。"""
    s = s or load_settings()
    if not is_ready(s):
        return False, "邮件预警未启用或配置不完整"
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = ["「蜘蛛丝」检测到平台登录状态变化：", ""]
    if failed_names:
        lines.append("⚠️ 登录失效（需要重新扫码登录）：")
        for n in failed_names:
            lines.append(f"    - {n}")
        subject = f"【一键分发预警】{'、'.join(failed_names)} 登录失效"
    else:
        subject = "【一键分发通知】平台登录恢复"
    if recovered_names:
        lines.append("✅ 登录恢复正常：")
        for n in recovered_names:
            lines.append(f"    - {n}")
    lines += ["",
              "恢复方式：打开工具 → 点对应平台「登录」→ 手机扫码即可，无需重新配置。",
              f"检测时间：{now}",
              "",
              "（本邮件由您电脑上的工具自动发送，请勿回复）"]
    try:
        _send(s, subject, "\n".join(lines))
        return True, ""
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"

