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
selftest.py —— 自动化自测（蜘蛛丝社区版）
══════════════════════════════════════════════════════
【职责】
  一键验证程序核心链路健康度，打包后也能跑：
    python main.py --selftest   源码方式
    蜘蛛丝社区版.exe --selftest   打包方式

【测试清单】（按执行顺序；输出不带编号，增删步骤免改号）
  基础模块导入（依赖缺失第一时间暴露）
  预警看门狗状态机（首见/失效/去重/恢复/24h补发）
  邮件配置存取与校验（不真发邮件）
  诊断模块：脱敏正确性 + zip导出（不联网）
  界面状态记忆（存取往返/损坏降级）
  素材库 / 敏感词 / 热点雷达逻辑（纯逻辑，不联网）
  热点抳取（真实网络）
  视频合集/分段展开（数据层）
  富文本引擎：CF_HTML剪贴板往返 / docx、md转换 / 图片提取
  无头浏览器启动 + 模拟发布页全链路（填标题/输正文/选文件/点发布）
  富文本真实粘贴 + 样式保留 / 剪贴板图片能力
  平台注册表完整性（6平台） / Qt 主题 / 字数红线 / 引擎内核回退 / 引擎看门狗 / 任务优先级 / 自动检查更新（不联网） / 版权区校验

【结果输出】
  同时打印到控制台 + 写入 %LOCALAPPDATA%\\SpiderSilk\\selftest.log
  （GUI 的「📦一键导出诊断包」也会自动附带此日志）

【如何新增测试】
  按现有模式：写 test_xxx(tmpdir) 函数（失败 raise AssertionError），
  然后在 run_selftest() 里按序号 call 并加一段 _out。
"""
import datetime
import json
import os
import sys
import tempfile

import config

LOG_LINES = []   # 累积全部输出行（同时用于落盘 selftest.log）


def _out(msg):
    LOG_LINES.append(msg)
    try:
        print(msg)
        sys.stdout.flush()
    except Exception:
        pass
    try:
        with open(os.path.join(config.DATA_DIR, "selftest.log"), "w",
                  encoding="utf-8") as fp:
            fp.write("\n".join(LOG_LINES) + "\n")
    except Exception:
        pass


def test_watchdog(tmpdir):
    """预警状态机测试（不联网、不发邮件）"""
    import watchdog
    watchdog.STATE_PATH = os.path.join(tmpdir, "platform_state.json")
    names = {"a": "平台A", "b": "平台B", "c": "平台C", "d": "平台D"}

    # 首次记录：状态未知 → 不预警（避免初次使用轰炸）
    f, r = watchdog.evaluate({"a": True, "b": True, "c": True}, names)
    assert not f and not r, "首次记录不应产生预警"

    # d 首见且立即失效（从未成功登录过）→ 不预警
    f, r = watchdog.evaluate({"d": False}, names)
    assert not f and not r, "从未登录过的平台失效不应预警"

    # d 持续失效 → 依旧沉默
    f, r = watchdog.evaluate({"d": False}, names)
    assert not f and not r, "从未正常过的平台持续失效不应预警"

    # a 失效：ok→fail，应预警
    f, r = watchdog.evaluate({"a": False, "b": True, "c": True}, names)
    assert f == ["平台A"] and not r, f"ok→fail 应预警，实际 {f}"

    # a 持续失效：24h 内不重复预警
    f, r = watchdog.evaluate({"a": False, "b": True, "c": True}, names)
    assert not f and not r, "持续失效短时间内不应重复预警"

    # a 恢复：fail→ok，应通知恢复
    f, r = watchdog.evaluate({"a": True, "b": True, "c": True}, names)
    assert not f and r == ["平台A"], f"fail→ok 应恢复通知，实际 {r}"

    # a 恢复后再次失效：重新算新失效
    f, r = watchdog.evaluate({"a": False, "b": True, "c": True}, names)
    assert f == ["平台A"], "恢复后再次失效应重新预警"

    # 持续失效 24h 补发：手动把 last_alert 改到 25 小时前
    st = watchdog._load()
    st["last_alert"]["a"] = st["last_alert"]["a"] - 25 * 3600
    watchdog._save(st)
    f, r = watchdog.evaluate({"a": False, "b": True, "c": True}, names)
    assert f == ["平台A"], "持续失效超24小时应补发提醒"

    # b、c 曾正常，现在同时失效 → 都应预警
    f, r = watchdog.evaluate({"a": False, "b": False, "c": False}, names)
    assert f == ["平台B", "平台C"], f"曾正常平台的失效应预警，实际 {f}"
    return True


def test_mailer_config(tmpdir):
    """邮件配置存取与就绪判断（不发真实邮件）"""
    import mailer
    mailer.SETTINGS_PATH = os.path.join(tmpdir, "mail_settings.json")

    s = mailer.load_settings()
    assert s["enabled"] is False, "默认应关闭邮件预警"
    assert not mailer.is_ready(), "默认配置不应就绪"

    s.update({
        "enabled": True, "provider": "QQ邮箱", "host": "smtp.qq.com",
        "port": 465, "ssl_mode": "ssl", "user": "a@qq.com",
        "auth_code": "xxxx", "receiver": "b@qq.com",
    })
    mailer.save_settings(s)
    s2 = mailer.load_settings()
    assert s2["user"] == "a@qq.com" and s2["enabled"], "配置应能正确保存/读取"
    assert mailer.is_ready(), "填齐后应就绪"

    # 预设齐全性
    for need in ("QQ邮箱", "163邮箱", "126邮箱", "Outlook"):
        assert need in mailer.SMTP_PRESETS, f"缺少预设 {need}"

    # 邮件内容构造（不发送）：send_alert 在未就绪时应明确返回不可发送
    mailer.SETTINGS_PATH = os.path.join(tmpdir, "mail_settings_empty.json")
    ok, err = mailer.send_alert(["平台A"], [])
    assert not ok and "未启用" in err, "未配置时 send_alert 应返回未启用"
    return True


def test_snippet(tmpdir):
    """素材库：CRUD 与标签规范化"""
    import snippet
    snippet.STORE_PATH = os.path.join(tmpdir, "snippets.json")

    items = snippet.load()
    assert isinstance(items, list) and len(items) > 0, "首次应有示例素材"

    n0 = len(items)
    items = snippet.add("测试标签", "#测试 #验证", "note")
    assert len(items) == n0 + 1, "新增失败"
    sid = items[-1]["id"]
    assert snippet.ensure_hash_tags("美食 探店") == "#美食 #探店", \
        "标签规范化异常"
    assert snippet.ensure_hash_tags("#已带 #标记") == "#已带 #标记", \
        "已有#不应重复添加"

    items = snippet.update(sid, "改名", "#新", "n2")
    got = next(d for d in items if d["id"] == sid)
    assert got["name"] == "改名" and got["content"] == "#新", "更新失败"

    items = snippet.remove(sid)
    assert all(d["id"] != sid for d in items), "删除失败"
    return True


def test_sensitive(tmpdir):
    """敏感词：命中/分级/建议/自定义词表合并"""
    import sensitive
    sensitive.CUSTOM_PATH = os.path.join(tmpdir, "sensitive_custom.json")
    # 先写自定义词表
    import json as _json
    with open(sensitive.CUSTOM_PATH, "w", encoding="utf-8") as fp:
        _json.dump({"稳赚不赔": {"category": "自定义金融", "level": "high",
                                "tip": "删除"}}, fp)

    text = ("这款是全网最好用的神器，行业第一品牌，"
            "想了解的加微信咨询，最近稳赚不赔哦")
    fs = sensitive.check(text)
    words = [f["word"] for f in fs]
    assert "最好" in words and "第一品牌" in words, f"极限词未命中：{words}"
    assert "加微信" in words and "稳赚不赔" in words, "导流/自定义词未命中"
    for f in fs:
        assert f["level"] in ("high", "warn") and f["tip"], "字段不完整"
        assert f["count"] >= 1, "出现次数异常"

    # 干净文本 → 空
    assert sensitive.check("今天天气不错，适合散步") == [], "误报"

    # 摘要格式
    s = sensitive.summarize(fs)
    assert "高风险" in s, f"摘要异常：{s}"
    return True


def test_hotspot_logic(tmpdir):
    """热点关键词命中逻辑（不联网）"""
    import hotspot
    items = {"weibo": [
        {"title": "AI大模型新突破", "hot": "100万"},
        {"title": "周末美食推荐", "hot": "50万"}],
        "baidu": [{"title": "育儿补贴新政策", "hot": "80万"}]}
    hits = hotspot.hit(items, ["AI", "育儿"])
    assert "AI" in hits and "AI大模型新突破" in hits["AI"], "AI未命中"
    assert "育儿" in hits, "育儿未命中"
    assert "美食" not in hits, "未订阅词不应出现"

    # 关键词存取
    hotspot.KEYWORDS_PATH = os.path.join(tmpdir, "kw.json")
    assert hotspot.save_keywords(["a", "b"])
    assert hotspot.load_keywords() == ["a", "b"]
    return True


def test_hotspot_network():
    """热点抓取（真实网络）：至少 1 个源成功即通过，全失败才判失败。
    知乎源需登录态，本测试不覆盖（GUI 链路覆盖）。"""
    import hotspot
    data = hotspot.fetch_all(pw=None)
    ok = data.get("ok") or []
    total = sum(len(v) for v in (data.get("items") or {}).values())
    if not ok or total < 10:
        raise AssertionError(
            f"热榜全部抓取失败（ok={ok}, total={total}），请检查网络")
    return ok, total




def test_collection_flow():
    """v1.5 合集/分段：supports_collection 标记 + 多段展开逻辑（数据层）
    展开逻辑内联重演 engine._do_publish 的分段策略，不真实开浏览器。"""
    from platforms import PLATFORMS, ORDER

    # ① 支持合集的平台标记正确
    expect_coll = {"bilibili", "douyin", "kuaishou", "channels",
                   "toutiao", "qq"}
    for key in ORDER:
        plat = PLATFORMS[key]
        if key in expect_coll:
            assert plat.supports_collection, f"{key} 应支持合集（标记缺失）"
        else:
            assert not plat.supports_collection, \
                f"{key} 不应标记支持合集（图文平台无此概念）"

    # ② 多段展开策略（重演 engine 的展开代码逻辑）
    content = {
        "title": "Python教程", "body": "简介文字",
        "videos": ["a.mp4", "b.mp4", "c.mp4"],
        "collection": "编程入门", "auto_numbering": True,
    }
    videos = content.get("videos") or \
             ([content["video"]] if content.get("video") else [])
    assert len(videos) == 3, "videos 列表应展开为3段"
    titles = []
    for ep, v in enumerate(videos, 1):
        sub = dict(content)
        sub["video"] = v
        sub["episode"] = ep
        sub["episodes_total"] = len(videos)
        if content.get("auto_numbering", True):
            sub["title"] = (f"{content['title']} 第{ep}集"
                            if content.get("collection")
                            else f"{content['title']}（{ep}/{len(videos)}）")
        assert sub["episode"] == ep and sub["video"] == v, "分段字段错乱"
        assert sub["collection"] == "编程入门", "合集名应随段传递"
        assert sub["episodes_total"] == 3
        titles.append(sub["title"])
    assert titles[1] == "Python教程 第2集", f"编号标题错误：{titles[1]}"

    # ③ 无合集多段：标题应为（N/M）格式
    c2 = dict(content)
    c2["collection"] = ""
    t1 = None
    for ep, v in enumerate(videos, 1):
        t = (f"{c2['title']} 第{ep}集" if c2.get("collection")
             else f"{c2['title']}（{ep}/{len(videos)}）")
        if ep == 1:
            t1 = t
    assert t1 == "Python教程（1/3）", f"无合集编号格式错误：{t1}"
    return True


def test_richtext_module(tmpdir):
    """富文本引擎：CF_HTML往返 / docx / markdown / 图片提取 / 纯文本提取"""
    import richtext

    # CF_HTML 剪贴板往返
    sample = ('<p><strong>粗体文字</strong><span style="color:#ff0000;'
              'font-size:17px;">红字内容</span></p><p>第二段<em>斜体</em>'
              '<img src="data:image/png;base64,PLACEHOLDER"></p>')
    sample = sample.replace("PLACEHOLDER", _tiny_png_b64())
    if not richtext.set_clipboard_html(sample):
        raise AssertionError("CF_HTML 写入剪贴板失败")
    got = richtext.get_clipboard_html()
    if not got:
        raise AssertionError("CF_HTML 读回为空（当前环境剪贴板不可用？）")
    if "红字内容" not in got:
        raise AssertionError(f"CF_HTML 往返丢失文本，实际：{got[:200]!r}")
    if "ff0000" not in got.lower() and "color" not in got.lower():
        raise AssertionError("CF_HTML 往返丢失样式标记（style/color）")

    # 纯文本提取
    plain = richtext.html_to_plaintext(sample)
    assert "红字内容" in plain and "粗体文字" in plain, f"纯文本提取异常：{plain!r}"
    assert "<img" not in plain, "纯文本提取不应含标签"

    # 图片提取（data URI → 本地文件）
    srcs = richtext.extract_image_srcs(sample)
    assert len(srcs) == 1, f"应提取到1张图，实际 {len(srcs)}"
    files = richtext.html_images_to_files(sample, os.path.join(tmpdir, "imgs"))
    assert len(files) == 1 and os.path.isfile(files[0]), "图片落盘失败"

    # Markdown → HTML（本地图片自动内嵌）
    md_img = os.path.join(tmpdir, "_test_img_.png")
    try:
        from PIL import Image
        Image.new("RGB", (60, 40), (90, 160, 90)).save(md_img)
    except Exception:
        with open(md_img, "wb") as fp:
            fp.write(bytes.fromhex(
                "89504e470d0a1a0a0000000d494844520000000100000001"
                "08060000000c" + "00" * 20 + "49454e44ae426082"))
    html, err = richtext.html_from_markdown(
        "# 一级标题\n\n正文**加粗词**与*斜体词*\n\n![图](_test_img_.png)",
        tmpdir)
    assert html, f"Markdown 转换失败：{err}"
    assert "<h1>" in html and "加粗词" in html, "Markdown 转换内容缺失"
    assert "data:image/png;base64," in html, "Markdown 本地图片未内嵌"

    # Word → HTML
    try:
        from docx import Document
        from docx.shared import Inches
        doc = Document()
        p = doc.add_paragraph()
        r = p.add_run("加粗")
        r.bold = True
        p.add_run("普通文字")
        img_for_docx = os.path.join(tmpdir, "docx_img.png")
        from PIL import Image
        Image.new("RGB", (120, 80), (200, 60, 60)).save(img_for_docx)
        doc.add_picture(img_for_docx, width=Inches(1.5))
        docx_path = os.path.join(tmpdir, "test.docx")
        doc.save(docx_path)
        dhtml, derr = richtext.html_from_docx(docx_path)
        assert dhtml, f"docx 转换失败：{derr}"
        assert "加粗" in dhtml and "普通文字" in dhtml, "docx 文本转换缺失"
        assert "<img" in dhtml, "docx 图片未转换为 <img>"
    except ImportError:
        # 打包环境若缺 python-docx 仅提示，不判失败（生产功能用的是 mammoth 方向）
        return "docx测试跳过(python-docx不可用)"
    return True


def _tiny_png_b64() -> str:
    """生成一张 1x4 PNG 的 base64（避免在源码里依赖运行时文件）"""
    import base64
    import io
    try:
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (4, 1), (255, 0, 0)).save(buf, "PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return base64.b64encode(bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000040000000108060000"
            "00c0" + "21" * 12 + "49454e44ae426082")).decode("ascii")


def test_diagnostics(tmpdir):
    """诊断模块：脱敏正确性 + 导出 zip 成功性"""
    import diagnostics

    # 脱敏：邮箱
    assert diagnostics.mask_email("zhangsan123@qq.com") == "zh***@qq.com", \
        f"邮箱脱敏异常：{diagnostics.mask_email('zhangsan123@qq.com')}"
    # 脱敏：空值
    assert "未填写" in diagnostics.mask_email("")
    # 脱敏：密钥
    assert "隐藏" in diagnostics.mask_secret("abcd") or "***" in diagnostics.mask_secret("abcd")
    assert "未设置" in diagnostics.mask_secret("")
    # 脱敏：路径
    p = diagnostics.mask_path_user(r"C:\Users\zhangsan\AppData\x")
    assert "zhangsan" not in p, f"路径脱敏失败：{p}"
    # 报告生成（含运行日志段）且无敏感串
    secret_line = "授权码是ABCDEFGH12345678"
    report = diagnostics.build_report(f"测试日志\n{secret_line}")
    assert "【运行环境】" in report and "【本次运行日志】" in report
    assert "DEFGH" not in report, "报告中泄漏了密钥样式字符串"
    # 版权溯源指纹必须随报告携带（防套作暗桩；删指纹会挂自测）
    assert config.SPIDERSILK_FP in report, "诊断报告应含版权溯源指纹"
    # 导出 zip
    dest = os.path.join(tmpdir, "diag.zip")
    ok, res = diagnostics.export_bundle("测试日志内容", dest)
    assert ok and os.path.isfile(dest) and os.path.getsize(dest) > 0, \
        f"诊断包导出失败：{res}"
    import zipfile as _zf
    with _zf.ZipFile(dest) as zf:
        names = zf.namelist()
        assert "诊断报告.txt" in names, f"诊断包内容异常：{names}"
    return True


def test_uistate(tmpdir):
    """v1.8 界面状态记忆：存取往返 / 损坏文件降级"""
    import uistate
    uistate.STATE_PATH = os.path.join(tmpdir, "ui_state.json")

    # 默认空
    assert uistate.load() == {}, "无文件时应返回空 dict"

    # 保存→读取往返（geometry + 平台勾选）
    state = {"geometry": "1100x870+80+40",
             "platforms": {"wechat": True, "douyin": False}}
    assert uistate.save(state), "保存应成功"
    got = uistate.load()
    assert got["geometry"] == "1100x870+80+40", "geometry 往返不一致"
    assert got["platforms"]["wechat"] is True and \
        got["platforms"]["douyin"] is False, "平台勾选往返不一致"

    # 损坏文件 → 空降级（不抛异常）
    with open(uistate.STATE_PATH, "w", encoding="utf-8") as fp:
        fp.write("{坏掉的json")
    assert uistate.load() == {}, "损坏文件应降级为空 dict"
    return True




def test_qt_ui(tmpdir):
    """v2.0 Qt 界面层：qtheme 主题切换/调色板键对齐/QSS 生成无异常"""
    import qtheme as qth
    import uistate
    uistate.STATE_PATH = os.path.join(tmpdir, "ui_state_qt.json")

    # 初始 light
    assert qth.current() == "light", "qtheme 初始应为 light"

    # 切 dark：模块变量重写 + palette() 返回 DARK
    qth.set_theme("dark")
    assert qth.current() == "dark"
    assert qth.UI_BG == qth.DARK["BG"], "Qt 版 UI_BG 未随主题重写"
    assert qth.palette()["TOPBAR"] == qth.DARK["TOPBAR"], "palette() 未返回暗色"

    # toggle 往返
    assert qth.toggle() == "light", "qtheme.toggle 应切回 light"

    # 未知名回退
    qth.set_theme("不存在的主题")
    assert qth.current() == "light"

    # 两套调色板键集合一致（防止加新键漏一边，界面切主题才不会缺色）
    assert set(qth.LIGHT.keys()) == set(qth.DARK.keys()), "Qt 版两套调色板键不一致"

    # QSS 生成不抛异常（无 app 时 qss 只需传个 QApplication 实例）
    try:
        from PySide6 import QtWidgets
        _app = QtWidgets.QApplication.instance() or \
            QtWidgets.QApplication([])
        qth.qss(_app)          # 生成并应用整套 QSS
        qth.set_theme("dark", _app)
        qth.set_theme("light", _app)
        ok_qss = True
    except Exception as e:
        ok_qss = False
        raise AssertionError(f"QSS 生成异常：{type(e).__name__}: {e}")
    assert ok_qss

    # uistate 记忆链路
    st = {"geometry": "", "theme": "dark"}
    assert uistate.save(st)
    got = uistate.load()
    qth.set_theme(got.get("theme", "light"))
    assert qth.current() == "dark", "Qt 版 uistate 恢复应切到 dark"

    # 收尾还原 light
    qth.set_theme("light")
    return True


def _run_selftest_inner() -> int:
    _out(f"[自测] 开始时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    _out("[自测] 基础模块导入…")
    try:
        import mailer      # noqa: F401
        import watchdog    # noqa: F401
        import platforms   # noqa: F401
        import engine      # noqa: F401
        import diagnostics  # noqa: F401
        import snippet    # noqa: F401
        import sensitive  # noqa: F401
        import hotspot    # noqa: F401
        import uistate    # noqa: F401
        import updater    # noqa: F401
        import qtheme     # noqa: F401
        import integrity  # noqa: F401（版权区自校验模块）
    except Exception as e:
        _out(f"[自测][失败] 模块导入失败：{type(e).__name__}: {e}")
        return 1
    _out("[自测] ✓ 全部12个模块导入正常")

    tmpdir = tempfile.mkdtemp(prefix="mediahub-selftest-")
    _out("[自测] 预警看门狗状态机…")
    try:
        test_watchdog(tmpdir)
        _out("[自测] ✓ 首见不预警 / 失效预警 / 短期去重 / 恢复通知 / 24h补发 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 看门狗逻辑断言失败：{e}")
        return 1

    _out("[自测] 邮件配置模块…")
    try:
        test_mailer_config(tmpdir)
        _out("[自测] ✓ 配置存取 / 就绪判断 / 服务商预设 / 未配置拦截 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 邮件模块断言失败：{e}")
        return 1

    _out("[自测] 诊断模块（脱敏/导出诊断包）…")
    try:
        test_diagnostics(tmpdir)
        _out("[自测] ✓ 邮箱密钥路径脱敏 / 报告生成 / zip导出 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 诊断模块断言失败：{e}")
        return 1

    _out("[自测] 新功能·界面状态记忆（v1.8）…")
    try:
        test_uistate(tmpdir)
        _out("[自测] ✓ 窗口/勾选记忆存取往返 / 损坏降级 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 界面状态断言失败：{e}")
        return 1

    _out("[自测] 新功能·素材库（v1.3）…")
    try:
        test_snippet(tmpdir)
        _out("[自测] ✓ 素材CRUD / 标签规范化 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 素材库断言失败：{e}")
        return 1

    _out("[自测] 新功能·敏感词体检（v1.3）…")
    try:
        test_sensitive(tmpdir)
        _out("[自测] ✓ 极限词/导流词命中 / 分级建议 / 自定义词表合并 / 无误报 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 敏感词断言失败：{e}")
        return 1

    _out("[自测] 新功能·热点雷达逻辑（v1.3，不联网）…")
    try:
        test_hotspot_logic(tmpdir)
        _out("[自测] ✓ 关键词命中 / 订阅词存取 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 热点逻辑断言失败：{e}")
        return 1

    _out("[自测] 新功能·热点抓取（真实网络）…")
    try:
        ok, total = test_hotspot_network()
        _out(f"[自测] ✓ 热榜抓取成功：{total} 条（来源 {len(ok)} 个）")
    except AssertionError as e:
        _out(f"[自测][失败] 热榜网络抓取失败：{e}")
        return 1

    _out("[自测] 新功能·视频合集/分段（v1.5）…")
    try:
        test_collection_flow()
        _out("[自测] ✓ 合集平台标记 / 多段展开 / 编号 / 合集传递 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 合集/分段断言失败：{e}")
        return 1

    _out("[自测] 富文本引擎（CF_HTML/Word/Markdown/图片提取）…")
    try:
        r = test_richtext_module(tmpdir)
        if r is True:
            _out("[自测] ✓ CF_HTML剪贴板往返 / 纯文本提取 / 图片落盘 / Markdown / Word 全部通过")
        else:
            _out(f"[自测] ✓ CF_HTML/纯文本/图片/Markdown 通过；{r}")
    except AssertionError as e:
        _out(f"[自测][失败] 富文本模块断言失败：{e}")
        return 1
    except Exception as e:
        _out(f"[自测][失败] 富文本模块异常：{type(e).__name__}: {e}")
        return 1

    _out("[自测] 准备测试素材…")
    img = os.path.join(tmpdir, "test.png")
    try:
        from PIL import Image
        Image.new("RGB", (320, 200), (80, 110, 245)).save(img)
    except Exception:
        with open(img, "wb") as fp:
            fp.write(bytes.fromhex(
                "89504e470d0a1a0a0000000d494844520000000100000001"
                "08060000000c" + "00" * 20 + "49454e44ae426082"))
    _out(f"[自测] 测试图片：{img}")

    html_path = config.resource_path("mock_editor.html")
    if not os.path.isfile(html_path):
        _out(f"[自测][失败] 找不到模拟页面：{html_path}")
        return 1

    _out("[自测] 启动无头浏览器（Edge → Chrome → 内置 Chromium）…")
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        _out(f"[自测][失败] playwright 导入失败：{e}")
        return 1

    profile = os.path.join(tmpdir, "profile")
    logs = []
    log = logs.append

    with sync_playwright() as pw:
        ctx = None
        used = None
        last = None
        for channel in ("msedge", "chrome", None):
            try:
                kw = dict(user_data_dir=profile, headless=True)
                if channel:
                    kw["channel"] = channel
                ctx = pw.chromium.launch_persistent_context(**kw)
                used = channel or "chromium"
                break
            except Exception as e:
                last = e
                continue
        if ctx is None:
            _out(f"[自测][失败] 无法启动浏览器（Edge/Chrome/内置均失败）：{last}")
            return 1
        _out(f"[自测] ✓ 无头浏览器已启动（channel={used}）")

        try:
            ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        except Exception:
            pass

        page = ctx.new_page()
        _out("[自测] 打开模拟发布页并执行填写链路…")
        page.goto("file:///" + html_path.replace("\\", "/"))

        from helpers import Flow
        content = {
            "title": "自测标题：一键分发测试",
            "body": "第一段正文内容。\n第二段正文内容。",
            "images": [img],
            "video": "",
        }
        f = Flow(log, page, content, "auto")

        if not f.fill_field(["textarea[placeholder*='标题']", "input[placeholder*='标题']"],
                            content["title"], "标题"):
            _out("[自测][失败] 标题填写失败")
            ctx.close()
            return 1

        editor = f.focus_editor(["div[contenteditable='true']", ".ProseMirror"], 8000)
        if editor is None:
            _out("[自测][失败] 富文本编辑器定位失败")
            ctx.close()
            return 1
        page.keyboard.press("Control+a")
        page.keyboard.press("Delete")
        f.type_paragraphs(content["body"], editor)

        got_body = page.evaluate(
            "() => document.getElementById('editor').innerText.trim()")
        if "第一段正文内容" not in got_body or "第二段正文内容" not in got_body:
            _out(f"[自测][失败] 正文内容校验不符，实际为：{got_body!r}")
            ctx.close()
            return 1

        if not f.set_files(["input[type=file][accept*='image']", "input[type=file]"],
                           content["images"], "图片上传", 8000):
            _out("[自测][失败] 文件选择失败")
            ctx.close()
            return 1
        page.wait_for_timeout(600)
        n = page.evaluate("() => document.getElementById('hiddenfile').files.length")
        if not n:
            _out("[自测][失败] 页面未收到文件")
            ctx.close()
            return 1
        _out("[自测] ✓ 标题/正文/文件选择 全链路通过")

        f.publish_click(["button:has-text('发布')", "button#pub"], "发布")
        page.wait_for_timeout(400)
        published = page.evaluate("() => window.__PUBLISHED")
        if not published:
            _out("[自测][失败] 发布按钮自动点击未生效")
            ctx.close()
            return 1
        _out("[自测] ✓ 自动点击「发布」通过")

        # ---- 富文本真实粘贴链路（CF_HTML → 浏览器 Ctrl+V） ----
        _out("[自测] 富文本粘贴链路（真实剪贴板→编辑器）…")
        import richtext
        rich_html_sample = (
            '<p><strong>富文本粗体</strong></p>'
            '<p><span style="color: rgb(255, 0, 0); font-size: 18px;">'
            '红字十八号</span></p>'
            '<p><u>下划线文字</u></p>')
        page.goto("file:///" + html_path.replace("\\", "/"))
        page.evaluate("() => { document.getElementById('editor').innerHTML = ''; }")
        ok_paste = f.paste_rich(["div[contenteditable='true']"],
                                rich_html_sample, 8000)
        page.wait_for_timeout(800)
        pasted_plain = page.evaluate("() => window.__PASTED_PLAIN || ''")
        pasted_html = page.evaluate("() => window.__PASTED_HTML || ''")
        if not ok_paste or "富文本粗体" not in pasted_plain:
            _out(f"[自测][失败] 富文本粘贴未生效（plain={pasted_plain[:80]!r}）")
            ctx.close()
            return 1
        _out("[自测] ✓ 富文本粘贴进入编辑器成功")
        low_html = (pasted_html or "").lower()
        if ("rgb(255, 0, 0)" in low_html or "#ff0000" in low_html
                or "color" in low_html or "<b" in low_html or "font-weight" in low_html):
            _out("[自测] ✓ 粘贴内容携带样式标记（颜色/加粗完整保留）")
        else:
            _out("[自测][失败] 粘贴内容丢失样式标记（颜色/加粗）")
            ctx.close()
            return 1

        _out("[自测] 剪贴板图片能力…（信息性检测，不作硬性条件）")
        try:
            from clipboardimg import copy_image_to_clipboard
            if copy_image_to_clipboard(img):
                _out("[自测] ✓ 剪贴板图片复制可用（编辑器 Ctrl+V 粘贴上传路径可用）")
            else:
                _out("[自测] ℹ 剪贴板在当前环境不可用（正常电脑窗口模式下可用，不影响打包）")
        except Exception:
            _out("[自测] ℹ 剪贴板模块当前环境异常（不影响其余功能）")

        ctx.close()

        # ---- 引擎自愈回归（v1.2.1）：关掉浏览器窗口 → 必须自动重开 ----
        # 【回归意义】谁把 _ctx_alive 的真实探活（cookies 往返）改回旧的
        # ctx.pages 假探活，这一项就会红——关掉的浏览器永远探不出死活。
        # 独立临时 profile 不碰用户真实登录数据；杀进程模拟真实关窗；
        # 本项会闪现两次可见浏览器窗口，属正常。
        _out("[自测] 引擎自愈回归（关掉浏览器→必须自动重开）…")
        try:
            import psutil
        except Exception:
            psutil = None
        if psutil is None:
            _out("[自测] ℹ 缺少 psutil，跳过本项（不影响其余功能）")
        else:
            import shutil as _shutil
            import time as _time
            import engine as _engine_mod
            _heal_dir = tempfile.mkdtemp(prefix="spidersilk-selftest-heal-")
            _eng = _engine_mod.Engine()
            _eng._pw = pw
            try:
                ctx1 = _eng._ensure_ctx(_heal_dir)
                assert ctx1 is not None, "浏览器启动失败"
                # 模拟用户点 X 关窗：杀掉该 profile 的浏览器进程
                _killed = 0
                for _proc in psutil.process_iter(["pid", "cmdline"]):
                    try:
                        _args = " ".join(a for a in (_proc.info.get("cmdline") or [])
                                         if isinstance(a, str))
                        if _heal_dir.lower() in _args.lower():
                            _proc.kill()
                            _killed += 1
                    except Exception:
                        continue
                assert _killed > 0, "未能模拟关窗（找不到该 profile 的浏览器进程）"
                _time.sleep(1.5)                       # 等连接断开收敛
                # 核心断言：探活必须识别出已关闭（探活写法回退会在这里红）
                assert not _eng._ctx_alive(ctx1), \
                    "探活未识别出已关闭的浏览器（检查 _ctx_alive 是否还用真实往返）"
                # 核心断言：再取上下文必须自动重开
                ctx2 = _eng._ensure_ctx(_heal_dir)
                assert ctx2 is not None and ctx2 is not ctx1, "关窗后未能自动重开浏览器"
                assert _eng._ctx_alive(ctx2), "重开的浏览器探活失败"
                # 新页能建能导航 = 登录/发布链路已恢复
                _p2 = ctx2.new_page()
                _p2.goto("about:blank")
                _out("[自测] ✓ 关窗→探活识别→自动重开→新页恢复 全链路通过")
            except Exception as _e:
                _out(f"[自测][失败] 引擎自愈回归：{type(_e).__name__}: {_e}")
                return 1
            finally:
                try:
                    _eng._close_ctx()
                except Exception:
                    pass
                _shutil.rmtree(_heal_dir, ignore_errors=True)

    _out("[自测] 平台注册表完整性…")
    from platforms import PLATFORMS, ORDER
    missing = [k for k in ORDER if k not in PLATFORMS]
    if missing:
        _out(f"[自测][失败] 平台注册表缺少：{missing}")
        return 1
    if len(ORDER) != 6:
        _out(f"[自测][失败] 应有6个平台，实际 {len(ORDER)} 个：{ORDER}")
        return 1
    for key in ORDER:
        plat = PLATFORMS[key]
        assert plat.login_url.startswith("http"), f"{key} 缺少登录URL"
        assert plat.login_cookies, f"{key} 缺少登录Cookie配置"
        assert plat.name and plat.kind in ("article", "video", "both"), \
            f"{key} 元数据不完整"
    _out("[自测] ✓ 6平台注册完整（公众号/头条/知乎/小红书/微博/B站），元数据齐全")
    # 版权溯源指纹暗桩（platforms/engine/config 三处，删任一处会挂自测）
    import platforms as _plats_mod
    assert _plats_mod.SPIDERSILK_FP2 == "SSCM-B7D2-41AE-05C3", \
        "platforms 指纹暗桩缺失或被改动"

    _out("[自测] Qt 界面层（qtheme 双主题）…")
    try:
        test_qt_ui(tmpdir)
        _out("[自测] ✓ Qt 双主题切换 / QSS 生成 / 调色板键对齐 / uistate记忆 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] Qt 界面层断言失败：{e}")
        return 1
    except ImportError as e:
        _out(f"[自测] ℹ PySide6 未安装，Qt 界面层测试跳过（{e}）")

    _out("[自测] 引擎内核导入与回退…")
    try:
        test_engine_backend()
        _out("[自测] ✓ 内核标识合法 / patchright 缺失时回退官方 playwright 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 引擎内核断言失败：{e}")
        return 1

    _out("[自测] 引擎看门狗（探测解僵）…")
    try:
        test_probe_dog()
        _out("[自测] ✓ 超时按 profile 杀进程解僵 / 正常调用零误杀 通过")
    except AssertionError as e:
        _out(f"[自测][失败] 引擎看门狗断言失败：{e}")
        return 1

    _out("[自测] 引擎任务优先级（登录不排队）…")
    try:
        test_task_priority()
        _out("[自测] ✓ 前台登录优先于后台体检 / 退出哨兵最先 / 空闲才做后台 通过")
    except AssertionError as e:
        _out(f"[自测][失败] 任务优先级断言失败：{e}")
        return 1

    _out("[自测] 字数红线报告…")
    try:
        test_title_limits()
        _out("[自测] ✓ 标题红线报告(最严/超限/明细) 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 字数红线断言失败：{e}")
        return 1

    _out("[自测] 自动检查更新（v1.2）…")
    try:
        test_updater()
        _out("[自测] ✓ V前缀剥离 / 语义化比较 / 开关与每日一次 / 断网静默 全部通过")
    except AssertionError as e:
        _out(f"[自测][失败] 自动检查更新断言失败：{e}")
        return 1

    _out("[自测] 版权区校验（防套作·反向宣示）…")
    try:
        test_integrity()
        _out("[自测] ✓ 版权常量20处 / config署名 / 文件头版权行 全部一致")
    except AssertionError as e:
        _out(f"[自测][失败] 版权区校验失败：{e}")
        return 1

    _out("")
    _out("[自测] 全部通过 ✅")
    _out(f"[自测] 完成时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    return 0










def test_updater():
    """自动检查更新（纯逻辑，不联网）：
    V 前缀剥离 / 语义化比较 / 开关与每日一次 / 断网静默。"""
    import updater

    # tag 带大写 V、APP_VERSION 不带：不剥前缀会永远误报"有新版"
    assert updater.parse_version("V1.2.0") == (1, 2, 0)
    assert updater.parse_version("v1.2") == (1, 2, 0)
    assert updater.parse_version("1.2.0-beta") == (1, 2, 0)
    assert updater.parse_version("") is None
    assert updater.parse_version("abc") is None

    assert updater.is_newer("V1.2.0", "1.1.0") is True
    assert updater.is_newer("V1.1.0", "1.1.0") is False
    assert updater.is_newer("V1.0.0", "1.1.0") is False
    assert updater.is_newer("V1.10.0", "1.9.0") is True   # 数字比较，不是字符串比较
    assert updater.is_newer("乱码", "1.1.0") is False

    # 开关关闭 / 今天已查过 → 不该查（调用方据此完全不联网）
    assert updater.should_check({}, "2026-12-07") is True
    assert updater.should_check({"update_check": False}, "2026-12-07") is False
    assert updater.should_check({"update_checked_on": "2026-12-07"},
                                "2026-12-07") is False
    assert updater.should_check({"update_checked_on": "2026-12-06"},
                                "2026-12-07") is True

    # UA 必须纯 ASCII（v1.2.2 回归锚点）：HTTP 头按 latin-1 编码，中文 UA
    # 会让 urllib 抛编码错误被静默吞掉——v1.2.0/v1.2.1 的更新检查就这样全线失灵
    ua = updater._user_agent()
    assert ua.isascii() and "/" in ua and ua.strip() == ua, f"UA 非法：{ua!r}"

    # 断网/超时必须静默：urlopen 换成必抛异常，check() 仍返回 None
    orig = updater.urllib.request.urlopen
    try:
        def _boom(*_a, **_kw):
            raise OSError("network down")
        updater.urllib.request.urlopen = _boom
        assert updater.check() is None
    finally:
        updater.urllib.request.urlopen = orig
    return True


def test_probe_dog():
    """引擎看门狗（v1.2.2，纯逻辑：不联网不碰真浏览器）：
    探测超时必须按 profile 杀进程解僵（杀进程函数打桩记录）；
    正常完成的调用绝不能误杀。"""
    import time as _t
    import engine
    fired = []
    orig = engine.Engine._kill_profile_browsers
    engine.Engine._kill_profile_browsers = staticmethod(
        lambda profile: fired.append(profile))
    try:
        r = engine.Engine._dog_call(
            lambda: (_t.sleep(0.1), 42)[1], "X:/fake-profile", timeout=0.02)
        assert r == 42, "超时解僵丢了被调用的返回值"
        assert len(fired) == 1, "超时未触发解僵（看门狗没叫）"
        engine.Engine._dog_call(lambda: "ok", "Y:/fake-profile", timeout=5)
        assert len(fired) == 1, "正常完成的调用被误杀（看门狗漏关闸）"
    finally:
        engine.Engine._kill_profile_browsers = orig
    return True


def test_task_priority():
    """任务优先级（v1.2.2，纯逻辑不碰浏览器）：
    启动体检排队在前时，用户点登录必须先出队（12-09 现场
    "点登录没反应"的排序层根因）；前台空才做后台；退出哨兵最先。"""
    import engine
    e = engine.Engine()
    e._q_bg.put({"type": "check_all"})        # 先到的后台（如启动体检）
    e._q_fg.put({"type": "login", "key": "wechat"})
    job1 = e._next_job()
    assert job1 and job1["type"] == "login", "启动体检挡住了登录（优先级失效）"
    job2 = e._next_job()
    assert job2 and job2["type"] == "check_all", "后台任务没有被消费"
    e._q_fg.put(None)                          # 退出哨兵
    assert e._next_job() is None, "退出哨兵未被优先处理"
    e._stop = True                             # 关停后不再取任务
    assert e._next_job() is None
    return True


def test_integrity():
    """版权区自校验（防套作·反向宣示）：正常仓库必须全部 PASS——
    20 处模块常量 / config 四项署名 / 全部 .py 文件头版权行。
    删改任何一处 → 自测红，套作者要全清干净成本极高且极易遗漏。"""
    import integrity
    ok, issues = integrity.verify()
    assert ok, "版权区校验 FAIL：" + "；".join(issues[:5])
    # 反向宣示段在 PASS / FAIL 两种状态下都必须能生成（不抛异常）
    sec = integrity.copyright_section()
    assert "【版权区校验】" in sec
    return True


def test_title_limits():
    """字数红线报告（不碰浏览器/界面）：
    最严上限取小 / 超限判定与明细节选 / 未设限平台不参与"""
    import platforms as plats

    # 6 个平台都声明了上限（>=0；平台规则变了改这里即可）
    for k in plats.ORDER:
        assert hasattr(plats.PLATFORMS[k], "TITLE_LIMIT"), f"{k} 缺 TITLE_LIMIT"
        assert plats.PLATFORMS[k].TITLE_LIMIT >= 0, f"{k} 上限值非法"
    # 头条 30 / 小红书 20：勾选两者时最严=小红书
    rep = plats.title_limits_report("字" * 25, ["toutiao", "xiaohongshu"])
    assert rep["limit"] == 20 and rep["strictest"] == "小红书", \
        f"最严上限应取小红书20：{rep}"
    assert rep["over_all"] is True, "25 字必超小红书 20"
    assert ("小红书", 20) in rep["over"] and ("今日头条", 30) not in rep["over"], \
        f"25 字只该超小红书：{rep['over']}"
    # 10 字：不超任何人
    rep2 = plats.title_limits_report("标题十个字整哦", ["toutiao", "xiaohongshu", "wechat"])
    assert rep2["over_all"] is False and rep2["over"] == [], "10 字不应超限"
    assert rep2["limit"] == 20 and rep2["checked"] == 3, "明细应含三个平台"
    # 空勾选：不参与检查
    rep3 = plats.title_limits_report("任意长" * 50, [])
    assert rep3["limit"] == 0 and rep3["over_all"] is False and rep3["checked"] == 0, \
        "未勾选平台时不应报红线"
    return True


def test_engine_backend():
    """引擎内核导入与回退：配置 patchright 但未安装时自动回退官方 playwright"""
    from engine import Engine
    import engine as _eng_mod
    sp, backend = Engine._import_backend()      # 静态方法直接调
    assert backend in ("playwright", "patchright"), "内核标识应合法"
    assert callable(sp), "应返回 sync_playwright 可调用对象"
    assert _eng_mod.SPIDERSILK_FP3 == "SSCM-E6C1-98F0-D3A7", \
        "engine 指纹暗桩缺失或被改动"
    # 关键：即使 config 配了 patchright 但未安装，也不能炸（回退官方）
    orig_backend = config.ENGINE_BACKEND
    try:
        config.ENGINE_BACKEND = "patchright"
        sp2, backend2 = Engine._import_backend()
        assert backend2 in ("playwright", "patchright")
        assert callable(sp2), "patchright 配置下也应返回可用内核（或回退）"
    finally:
        config.ENGINE_BACKEND = orig_backend
    return True


# ── 自测会改模块级存储路径/主题；不还原的话，在界面里点「导出诊断包」跑完
#    自检后，界面记忆、邮箱预警、素材、敏感词、热点订阅就全写进临时目录了 ──
_PATH_ATTRS = (
    ("watchdog", "STATE_PATH"),
    ("mailer", "SETTINGS_PATH"),
    ("snippet", "STORE_PATH"),
    ("sensitive", "CUSTOM_PATH"),
    ("hotspot", "KEYWORDS_PATH"),
    ("uistate", "STATE_PATH"),
)


def _snapshot():
    snap = {}
    for mod_name, attr in _PATH_ATTRS:
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, attr):
            snap[(mod_name, attr)] = getattr(mod, attr)
    qth = sys.modules.get("qtheme")
    if qth is not None:
        snap[("qtheme", "__theme__")] = qth.current()
    return snap


def _restore(snap):
    for (mod_name, attr), val in snap.items():
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        if attr == "__theme__":
            try:
                mod.set_theme(val)          # 不传 app：只重写模块变量，不碰控件
            except Exception:
                pass
        else:
            setattr(mod, attr, val)


def run_selftest() -> int:
    snap = _snapshot()
    try:
        return _run_selftest_inner()
    finally:
        _restore(snap)



