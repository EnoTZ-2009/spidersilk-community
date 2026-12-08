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
  qwin_extra.py —— Qt 版扩展窗口（蜘蛛丝社区版）
══════════════════════════════════════════════════════
【职责】Qt 子窗口集：
  AlertSettingsDialog  🔔 预警设置（邮箱配置/测试/保存）
  HotspotWindow        📡 热点雷达（热榜聚合 + 关键词订阅 + 命中标记）
  CalendarWindow       📅 发布日历（月历 + 各平台成功率）
  SnippetWindow        🏷️ 素材库管理（增删改 + 一键插入）
  SensitiveWindow      🔍 敏感词体检结果（分级列表 + 替换建议）
  HistoryWindow        📜 发布历史查看

【线程约定】与 tkinter 版一致：数据由主窗口（engine 线程抓取）经
refresh_data() 喂入，本窗口只渲染。
"""
import calendar as _cal
import datetime
import json
import os

from PySide6 import QtCore, QtGui, QtWidgets

import config
import hotspot
import mailer
import snippet
import sensitive
from platforms import ORDER
import uistate
import qtheme as qth


# ══════════════════════════════════════════════════════════
# 1. 预警设置弹窗
# ══════════════════════════════════════════════════════════

class AlertSettingsDialog(QtWidgets.QDialog):
    """🔔 预警设置：邮箱配置 + 测试发送 + 保存开启"""

    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.main = main_win
        self.setWindowTitle("预警设置（平台失效自动邮件提醒）")
        self.resize(560, 640)
        self._result_q = __import__("queue").Queue()

        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(8)

        title = QtWidgets.QLabel("🔔 平台登录失效预警")
        title.setStyleSheet("font-size: 13pt; font-weight: bold;")
        lay.addWidget(title)
        lay.addWidget(QtWidgets.QLabel(
            "检测到平台登录失效时自动发邮件提醒（同一平台24小时内最多一条，恢复也会通知）。"))

        s = mailer.load_settings()
        self.enabled_check = QtWidgets.QCheckBox("启用邮件预警")
        self.enabled_check.setChecked(bool(s.get("enabled")))
        lay.addWidget(self.enabled_check)

        form = QtWidgets.QFormLayout()
        self.prov_combo = QtWidgets.QComboBox()
        self.prov_combo.addItems(list(mailer.SMTP_PRESETS.keys()))
        self.prov_combo.setCurrentText(s.get("provider", "QQ邮箱"))
        self.prov_combo.currentTextChanged.connect(self._on_provider_changed)
        form.addRow("邮箱服务商", self.prov_combo)

        self.host_edit = QtWidgets.QLineEdit(s.get("host", ""))
        form.addRow("SMTP 服务器", self.host_edit)
        self.port_edit = QtWidgets.QLineEdit(str(s.get("port", 465)))
        form.addRow("端口", self.port_edit)
        self.ssl_combo = QtWidgets.QComboBox()
        self.ssl_combo.addItems(["SSL", "STARTTLS"])
        self.ssl_combo.setCurrentText(
            "SSL" if s.get("ssl_mode") == "ssl" else "STARTTLS")
        form.addRow("加密方式", self.ssl_combo)
        self.user_edit = QtWidgets.QLineEdit(s.get("user", ""))
        form.addRow("发件邮箱", self.user_edit)
        self.auth_edit = QtWidgets.QLineEdit(s.get("auth_code", ""))
        self.auth_edit.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow("授权码/密码", self.auth_edit)
        self.recv_edit = QtWidgets.QLineEdit(s.get("receiver", ""))
        form.addRow("收件邮箱（默认收自己）", self.recv_edit)
        lay.addLayout(form)

        itv_row = QtWidgets.QHBoxLayout()
        itv_row.addWidget(QtWidgets.QLabel("自动巡检间隔"))
        self.itv_spin = QtWidgets.QSpinBox()
        self.itv_spin.setRange(0, 720)
        self.itv_spin.setValue(int(s.get("check_interval_min", 30)))
        itv_row.addWidget(self.itv_spin)
        itv_row.addWidget(QtWidgets.QLabel(
            "（分钟；0 = 仅打开时体检一次；30~60 推荐）"))
        itv_row.addStretch(1)
        lay.addLayout(itv_row)

        help_lbl = QtWidgets.QLabel("💡 " + mailer.QQ_HELP)
        help_lbl.setObjectName("Hint")
        help_lbl.setWordWrap(True)
        lay.addWidget(help_lbl)

        btns = QtWidgets.QHBoxLayout()
        test_btn = qth.button(None, "发送测试邮件", "soft", None, None, None,
                              self._send_test_mail)
        save_btn = qth.button(None, "保存并开启", "primary", None, None, None,
                              self._save)
        btns.addWidget(test_btn)
        btns.addStretch(1)
        btns.addWidget(save_btn)
        lay.addLayout(btns)
        lay.addStretch(1)

        self._poll = QtCore.QTimer(self)
        self._poll.timeout.connect(self._poll_result)
        self._poll.start(300)

    def _on_provider_changed(self, prov):
        preset = mailer.SMTP_PRESETS.get(prov) or {}
        if preset:
            self.host_edit.setText(preset.get("host", ""))
            self.port_edit.setText(str(preset.get("port", 465)))
            self.ssl_combo.setCurrentText(
                "SSL" if preset.get("ssl_mode") == "ssl" else "STARTTLS")

    def _collect(self, warn=True):
        try:
            port = int(self.port_edit.text())
        except Exception:
            port = 465
        try:
            itv = int(self.itv_spin.value())
        except Exception:
            itv = 30
        s = {
            "enabled": self.enabled_check.isChecked(),
            "provider": self.prov_combo.currentText(),
            "host": self.host_edit.text().strip(),
            "port": port,
            "ssl_mode": "ssl" if self.ssl_combo.currentText() == "SSL" else "starttls",
            "user": self.user_edit.text().strip(),
            "auth_code": self.auth_edit.text().strip(),
            "receiver": self.recv_edit.text().strip() or self.user_edit.text().strip(),
            "check_interval_min": itv,
        }
        missing = []
        if not s["host"]:
            missing.append("SMTP服务器")
        if not s["user"]:
            missing.append("发件邮箱")
        if not s["auth_code"]:
            missing.append("授权码")
        if not s["receiver"]:
            missing.append("收件邮箱")
        if missing and warn:
            QtWidgets.QMessageBox.warning(
                self, "提示", "请先填写：" + "、".join(missing))
            return None
        return s

    def _send_test_mail(self):
        s = self._collect()
        if s is None:
            return
        import threading

        def work():
            try:
                ok, err = mailer.send_test(s)
            except Exception as e:
                ok, err = False, f"{type(e).__name__}: {e}"
            self._result_q.put((ok, err))
        threading.Thread(target=work, daemon=True).start()
        self.main.log("正在发送测试邮件…（约需 5~15 秒）")

    def _poll_result(self):
        try:
            while True:
                ok, err = self._result_q.get_nowait()
                if ok:
                    self.main.log("✓ 测试邮件发送成功，请到收件箱确认（垃圾箱也可能）")
                    QtWidgets.QMessageBox.information(
                        self, "成功", "测试邮件已发出，请到收件箱查收！（如没收到请查垃圾箱）")
                else:
                    self.main.log(f"✗ 测试邮件失败：{err}")
                    QtWidgets.QMessageBox.critical(
                        self, "失败",
                        "发送失败：" + err + "\n\n常见原因：\n"
                        "1. 授权码不对（QQ/163 要用「授权码」，不是邮箱密码）\n"
                        "2. SMTP服务未开启\n3. 端口/加密方式选错（QQ邮箱为 SSL 465）")
        except Exception:
            pass

    def _save(self):
        s = self._collect()
        if s is None:
            return
        try:
            mailer.save_settings(s)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "错误", f"保存失败：{e}")
            return
        self.main.log(f"✓ 预警设置已保存（邮件预警"
                      f"{'已开启' if s['enabled'] else '关闭'}，"
                      f"巡检间隔 {s['check_interval_min']} 分钟）")
        self.main._schedule_periodic_check()
        if s["enabled"]:
            self.main.on_check_all(silent=True)
        self.accept()


# ══════════════════════════════════════════════════════════
# 2. 热点雷达窗口
# ══════════════════════════════════════════════════════════

class HotspotWindow(QtWidgets.QDialog):
    """📡 热点雷达：聚合热榜 + 关键词订阅 + 命中标记。
    数据由主窗口经 refresh_data() 喂入。"""

    def __init__(self, parent, log, request_refresh, on_insert_title):
        super().__init__(parent)
        self.log = log
        self.request_refresh = request_refresh
        self.on_insert_title = on_insert_title
        self.keywords = hotspot.load_keywords()
        self.data = None
        self.setWindowTitle("📡 热点雷达 · 今日选题灵感")
        self.resize(780, 640)

        lay = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        refresh_btn = qth.button(None, "🔄 刷新热榜", "primary", None,
                                 qth.F_B, None, self.on_refresh)
        refresh_btn.setToolTip("重新抓取各平台热榜（约5~20秒）")
        top.addWidget(refresh_btn)
        self.status_lbl = QtWidgets.QLabel("准备抓取…")
        top.addWidget(self.status_lbl)
        top.addStretch(1)
        kw_btn = qth.button(None, "✏️ 订阅关键词", "soft", None, None, None,
                            self._edit_keywords)
        kw_btn.setToolTip("订阅关键词：命中时日志提示 + 邮件提醒（若已绑定）")
        top.addWidget(kw_btn)
        lay.addLayout(top)

        # 多源页签（每来源一个 TreeWidget）
        self.tabs = QtWidgets.QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._trees = {}

        bottom = QtWidgets.QLabel("💡 双击标题=设为本篇标题；红色=命中订阅关键词")
        bottom.setObjectName("Hint")
        lay.addWidget(bottom)

        self.set_loading()
        self.request_refresh()

    def set_loading(self):
        self.status_lbl.setText("抓取中…（各平台热榜约5~20秒）")
        self.tabs.clear()
        self._trees = {}

    def on_refresh(self):
        self.set_loading()
        self.request_refresh()

    def _edit_keywords(self):
        text, ok = QtWidgets.QInputDialog.getMultiLineText(
            self, "订阅关键词（每行一个）",
            "命中时日志提示 + 邮件提醒（若已绑定）",
            "\n".join(self.keywords))
        if ok:
            kws = [k.strip() for k in text.split("\n") if k.strip()]
            hotspot.save_keywords(kws)
            self.keywords = list(kws)
            self.log(f"📡 订阅关键词已保存：{len(kws)} 个")
            if self.data:
                self.refresh_data(self.data)

    def refresh_data(self, data):
        """主窗口喂入热榜数据 → 渲染；返回关键词命中 dict（供邮件提醒）"""
        self.data = data
        self.tabs.clear()
        self._trees = {}
        hits = {}
        for source, items in ((data or {}).get("items") or {}).items():
            tree = QtWidgets.QTreeWidget()
            tree.setHeaderLabels(["标题", "热度"])
            tree.setRootIsDecorated(False)
            self._trees[source] = tree
            self.tabs.addTab(tree, f"{source} ({len(items)})")
            for it in items or []:
                title = it.get("title", "")
                hot = str(it.get("hot", ""))
                item = QtWidgets.QTreeWidgetItem([title, hot])
                for kw in self.keywords:
                    if kw and kw.lower() in title.lower():
                        item.setForeground(0, QtGui.QColor("#C62828"))
                        hits.setdefault(kw, []).append(title)
                        break
                tree.addTopLevelItem(item)
            tree.itemDoubleClicked.connect(
                lambda _i, col: self._use_title(_i.text(0)))
        self.status_lbl.setText(
            f"已聚合 {len(data or {})} 个来源"
            + (f" · 命中 {len(hits)} 个订阅关键词" if hits else ""))
        return hits

    def _use_title(self, title):
        self.on_insert_title(title)
        self.log(f"已把热点设为文章标题：{title[:30]}")


# ══════════════════════════════════════════════════════════
# 3. 发布日历窗口
# ══════════════════════════════════════════════════════════

class CalendarWindow(QtWidgets.QDialog):
    """📅 发布日历：月历视图（哪天发了几篇）+ 成功率统计"""

    def __init__(self, parent, log):
        super().__init__(parent)
        self.log = log
        self.year = datetime.date.today().year
        self.month = datetime.date.today().month
        self.setWindowTitle("📅 发布日历")
        self.resize(760, 640)

        lay = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        prev = qth.button(None, "◀ 上月", "ghost", None, None, None,
                          lambda: self._shift(-1))
        now_btn = qth.button(None, "回到本月", "ghost", None, None, None,
                             self._to_now)
        nxt = qth.button(None, "下月 ▶", "ghost", None, None, None,
                         lambda: self._shift(1))
        self.title_lbl = QtWidgets.QLabel("")
        self.title_lbl.setStyleSheet("font-weight: bold;")
        top.addWidget(prev)
        top.addWidget(now_btn)
        top.addWidget(nxt)
        top.addStretch(1)
        top.addWidget(self.title_lbl)
        lay.addLayout(top)

        self.grid = QtWidgets.QGridLayout()
        lay.addLayout(self.grid)
        self.stat_box = QtWidgets.QPlainTextEdit()
        self.stat_box.setReadOnly(True)
        lay.addWidget(self.stat_box, 1)
        self.render()

    def _shift(self, d):
        y, m = self.year, self.month + d
        if m == 0:
            y, m = y - 1, 12
        elif m == 13:
            y, m = y + 1, 1
        self.year, self.month = y, m
        self.render()

    def _to_now(self):
        today = datetime.date.today()
        self.year, self.month = today.year, today.month
        self.render()

    def render(self):
        # 清空重画
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.title_lbl.setText(f"{self.year}年{self.month}月")

        # 按天聚合发布记录
        month_days = {}
        try:
            with open(config.HISTORY_PATH, encoding="utf-8") as fp:
                for line in fp:
                    try:
                        rec = json.loads(line)
                        t = str(rec.get("time", ""))
                        if t.startswith(f"{self.year}-{self.month:02d}"):
                            day = int(t[8:10])
                            month_days.setdefault(day, []).append(rec)
                    except Exception:
                        continue
        except Exception:
            pass

        weeks = ["一", "二", "三", "四", "五", "六", "日"]
        p = qth.palette()
        for i, w in enumerate(weeks):
            lbl = QtWidgets.QLabel(f"周{w}")
            lbl.setStyleSheet(
                f"background: {p['PRIMARY_SOFT']}; color: {p['PRIMARY']};"
                "padding: 3px; border-radius: 4px;")
            self.grid.addWidget(lbl, 0, i)
        cal_rows = _cal.Calendar(firstweekday=0).monthdayscalendar(
            self.year, self.month)
        for ri, week in enumerate(cal_rows, start=1):
            for ci, day in enumerate(week):
                if day == 0:
                    blank = QtWidgets.QLabel("")
                    self.grid.addWidget(blank, ri, ci)
                    continue
                n = len(month_days.get(day, []))
                if n:
                    txt = f"{day}\n{n}篇"
                    cell = QtWidgets.QLabel(txt)
                    cell.setAlignment(QtCore.Qt.AlignCenter)
                    cell.setStyleSheet(
                        f"background: {p['OK_BG']}; color: {p['OK']};"
                        "padding: 6px; border-radius: 4px;")
                else:
                    cell = QtWidgets.QLabel(str(day))
                    cell.setAlignment(QtCore.Qt.AlignCenter)
                    cell.setStyleSheet(
                        f"color: {p['TEXT_3']}; padding: 6px;")
                self.grid.addWidget(cell, ri, ci)

        # 统计文本
        out = []
        month_recs = [r for rs in month_days.values() for r in rs]
        out.append(f"【{self.year}年{self.month}月】发布 {len(month_recs)} 次\n")
        for d in sorted(month_days.keys()):
            rs = month_days[d]
            out.append(f"  {d}日（{len(rs)}次）：")
            for r in rs:
                plats = "，".join(
                    f"{'✅' if p_.get('ok') else '⚠️'}{p_.get('name', '?')}"
                    for p_ in r.get("platforms", []))
                out.append(f"    [{str(r.get('time', ''))[11:16]}] "
                           f"{(r.get('title') or '')[:18]} → {plats}")
        out.append("")
        total = ok_n = 0
        for r in month_recs:
            for p_ in r.get("platforms", []):
                total += 1
                ok_n += 1 if p_.get("ok") else 0
        if total:
            out.append(f"本月总平台成功率：{round(ok_n / total * 100)}%"
                       f"（{ok_n}/{total}）")
        else:
            out.append("本月尚无发布记录")
        self.stat_box.setPlainText("\n".join(out))


# ══════════════════════════════════════════════════════════
# 4. 素材库窗口
# ══════════════════════════════════════════════════════════

class SnippetWindow(QtWidgets.QDialog):
    """🏷️ 素材库：标签组/结尾模板 增删改 + 一键插入正文尾部"""

    def __init__(self, parent, log, insert_cb):
        super().__init__(parent)
        self.log = log
        self.insert_cb = insert_cb
        self.setWindowTitle("🏷️ 标签素材库")
        self.resize(560, 520)

        lay = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        add_btn = qth.button(None, "＋ 新建素材", "soft", None, None, None,
                             self._add)
        top.addWidget(add_btn)
        edit_btn = qth.button(None, "✏️ 编辑", "ghost", None, None, None,
                              lambda: self._edit((self._sel() or {}).get("name")))
        top.addWidget(edit_btn)
        del_btn = qth.button(None, "－ 删除", "danger", None, None, None,
                             lambda: self._delete(self._sel()))
        top.addWidget(del_btn)
        top.addWidget(QtWidgets.QLabel("双击素材可编辑；「插入」= 追加到正文尾部"))
        lay.addLayout(top)

        self.list_widget = QtWidgets.QListWidget()
        lay.addWidget(self.list_widget, 1)
        self.list_widget.itemDoubleClicked.connect(
            lambda item: self._edit(item.text()))

        bar2 = QtWidgets.QHBoxLayout()
        insert_btn = qth.button(None, "📥 插入到正文尾部", "primary", None,
                               None, None, self._insert)
        bar2.addWidget(insert_btn)
        self.preview_lbl = QtWidgets.QLabel("选择素材后这里预览内容")
        self.preview_lbl.setObjectName("Hint")
        self.preview_lbl.setWordWrap(True)
        bar2.addWidget(self.preview_lbl, 1)
        lay.addLayout(bar2)

        self.list_widget.currentRowChanged.connect(self._preview)
        self.reload()

    def reload(self):
        self.list_widget.clear()
        self._items = snippet.load()
        for it in self._items:
            self.list_widget.addItem(it.get("name", ""))

    def _sel(self):
        row = self.list_widget.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _preview(self, row):
        if 0 <= row < len(self._items):
            self.preview_lbl.setText(
                self._items[row].get("content", "")[:120])

    def _add(self):
        self._edit(None)

    def _edit(self, name_or_none):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("素材编辑")
        v = QtWidgets.QVBoxLayout(dlg)
        it = None
        if name_or_none and isinstance(name_or_none, str):
            for x in self._items:
                if x.get("name") == name_or_none:
                    it = x
                    break
        name_edit = QtWidgets.QLineEdit(it.get("name", "") if it else "")
        note_edit = QtWidgets.QLineEdit(it.get("note", "") if it else "")
        content_edit = QtWidgets.QPlainTextEdit(
            it.get("content", "") if it else "")
        f = QtWidgets.QFormLayout()
        f.addRow("名称（必填）", name_edit)
        f.addRow("备注（可选）", note_edit)
        v.addLayout(f)
        v.addWidget(QtWidgets.QLabel("内容（可多行，插到正文尾部）"))
        v.addWidget(content_edit, 1)
        btns = QtWidgets.QHBoxLayout()
        ok_btn = qth.button(None, "保存", "primary", None, None, None,
                            dlg.accept)
        cancel_btn = qth.button(None, "取消", "ghost", None, None, None,
                                dlg.reject)
        btns.addWidget(ok_btn)
        btns.addStretch(1)
        btns.addWidget(cancel_btn)
        v.addLayout(btns)
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            name = name_edit.text().strip()
            content = content_edit.toPlainText().strip()
            if not name or not content:
                QtWidgets.QMessageBox.warning(dlg, "提示", "名称和内容都要填")
                return
            if it:
                snippet.update(it.get("id"), name, content,
                               note_edit.text().strip())
                self.log(f"✓ 素材已更新：{name}")
            else:
                snippet.add(name, content, note_edit.text().strip())
                self.log(f"✓ 新素材已保存：{name}")
            self.reload()

    def _delete(self, it):
        if not it:
            QtWidgets.QMessageBox.information(self, "提示", "先选中一个素材")
            return
        ret = QtWidgets.QMessageBox.question(
            self, "确认", f"删除素材「{it.get('name')}」？")
        if ret == QtWidgets.QMessageBox.Yes:
            snippet.remove(it.get("id"))
            self.log(f"素材已删除：{it.get('name')}")
            self.reload()

    def _insert(self):
        it = self._sel()
        if not it:
            QtWidgets.QMessageBox.information(self, "提示", "先选中一个素材")
            return
        self.insert_cb(it)
        self.log(f"✓ 已插入素材「{it.get('name')}」到正文尾部")


# ══════════════════════════════════════════════════════════
# 5. 敏感词体检结果窗口
# ══════════════════════════════════════════════════════════

class SensitiveWindow(QtWidgets.QDialog):
    """🔍 敏感词体检结果：高风险红 / 疑似橙 + 建议"""

    def __init__(self, parent, findings, text_len):
        super().__init__(parent)
        self.setWindowTitle("🔍 敏感词体检结果")
        self.resize(640, 470)
        lay = QtWidgets.QVBoxLayout(self)

        if not findings:
            ok_lbl = QtWidgets.QLabel("✅ 未发现风险词，放心发布！")
            ok_lbl.setStyleSheet(
                "color: #34D399; font-size: 13pt; font-weight: bold;"
                "padding: 16px;")
            lay.addWidget(ok_lbl)
            return

        info = QtWidgets.QLabel(sensitive.summarize(findings)
                                + f"（共检查 {text_len} 字）")
        info.setObjectName("Hint")
        lay.addWidget(info)

        table = QtWidgets.QTableWidget(len(findings), 5)
        table.setHorizontalHeaderLabels(["风险词", "级别", "类别", "建议", "次数"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setColumnWidth(0, 110)
        table.setColumnWidth(1, 60)
        table.setColumnWidth(2, 110)
        table.setColumnWidth(3, 260)
        table.setColumnWidth(4, 50)
        for r, f in enumerate(findings):
            lv = "高风险" if f["level"] == "high" else "疑似"
            vals = [f["word"], lv, f["category"], f["tip"], str(f["count"])]
            for c, v in enumerate(vals):
                cell = QtWidgets.QTableWidgetItem(v)
                if c == 1:
                    cell.setForeground(QtGui.QColor(
                        "#F87171" if f["level"] == "high" else "#FBBF24"))
                cell.setFlags(cell.flags() & ~QtCore.Qt.ItemIsEditable)
                table.setItem(r, c, cell)
        lay.addWidget(table, 1)


# ══════════════════════════════════════════════════════════
# 6. 发布历史窗口
# ══════════════════════════════════════════════════════════

class HistoryWindow(QtWidgets.QDialog):
    """📜 发布历史（最近100条，倒序）"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("发布历史")
        self.resize(680, 480)
        lay = QtWidgets.QVBoxLayout(self)
        txt = QtWidgets.QPlainTextEdit()
        txt.setReadOnly(True)
        lay.addWidget(txt)
        try:
            with open(config.HISTORY_PATH, encoding="utf-8") as fp:
                lines = fp.read().strip().splitlines()
        except Exception:
            lines = []
        self._render(txt, lines)

    def _render(self, txt, lines):
        """把历史行渲染成文本（每条：时间/方式/标题 + 各平台成功失败）"""
        out = []
        if not lines:
            out.append("暂无发布记录")
        for line in reversed(lines[-100:]):
            try:
                rec = json.loads(line)
            except Exception:
                continue
            plats = "，".join(
                f"{'✅' if p['ok'] else '⚠️'}{p['name']}"
                for p in rec.get("platforms", []))
            base = (f"[{rec.get('time')}] ({rec.get('mode')}) "
                    f"{(rec.get('title') or '')[:20]}\n  {plats}")
            out.append(base + "\n")
        txt.setPlainText("\n".join(out))


# ══════════════════════════════════════════════════════════
# 7. 设置弹窗 / 新版提示
# ══════════════════════════════════════════════════════════

class SettingsDialog(QtWidgets.QDialog):
    """⚙ 设置：自动检查更新开关（记忆在 ui_state.json）"""

    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.main = main_win
        self.setWindowTitle("设置")
        self.resize(460, 220)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(8)

        title = QtWidgets.QLabel("⚙ 设置")
        title.setStyleSheet("font-size: 13pt; font-weight: bold;")
        lay.addWidget(title)

        st = uistate.load()
        self.upd_check = QtWidgets.QCheckBox("启动时自动检查更新（每天首次启动）")
        self.upd_check.setChecked(bool(st.get("update_check", True)))
        lay.addWidget(self.upd_check)

        hint = QtWidgets.QLabel(
            "开启后每天首次启动会静默向 GitHub 查询最新正式版，有新版才提示。\n"
            "本程序不会自动下载或替换任何文件；关闭后完全不联网。")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        btns = QtWidgets.QHBoxLayout()
        save_btn = qth.button(None, "保存", "primary", None, None, None,
                              self._save)
        btns.addStretch(1)
        btns.addWidget(save_btn)
        lay.addLayout(btns)
        lay.addStretch(1)

    def _save(self):
        st = uistate.load()
        st["update_check"] = bool(self.upd_check.isChecked())
        uistate.save(st)
        self.main.log("✓ 设置已保存（自动检查更新："
                      + ("开启" if st["update_check"] else "关闭") + "）")
        self.accept()


class UpdateDialog(QtWidgets.QDialog):
    """🎉 发现新版本：只提示 + 跳发布页，绝不自动下载或替换文件"""

    def __init__(self, parent, info):
        super().__init__(parent)
        self.url = info.get("url") or ""
        self.setWindowTitle("发现新版本")
        self.resize(460, 210)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(8)

        title = QtWidgets.QLabel("🎉 发现新版本")
        title.setStyleSheet("font-size: 13pt; font-weight: bold;")
        lay.addWidget(title)
        lay.addWidget(QtWidgets.QLabel(
            f"当前版本：v{info.get('current')}\n"
            f"最新版本：{info.get('latest')}"))

        hint = QtWidgets.QLabel(
            "本程序不会自动下载或替换任何文件，请到发布页手动下载。")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        btns = QtWidgets.QHBoxLayout()
        later = qth.button(None, "稍后", "ghost", None, None, None, self.reject)
        go = qth.button(None, "去发布页", "primary", None, None, None,
                        self._open_releases)
        btns.addStretch(1)
        btns.addWidget(later)
        btns.addWidget(go)
        lay.addLayout(btns)
        lay.addStretch(1)

    def _open_releases(self):
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(self.url))
        self.accept()
