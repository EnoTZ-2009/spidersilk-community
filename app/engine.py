# -*- coding: utf-8 -*-
# ═══ 版权声明 ═══════════════════════════════════════════
# Copyright (C) 2026 EnoTZ-2009 · 开源协议 GPL-3.0
# 本文件为「蜘蛛丝社区版」源码：分发或衍生须同样以 GPL-3.0 开源，
# 且不得删除本版权声明；完整条款见仓库根目录 LICENSE。
# 版权溯源指纹：SSCM-9F3A-C4E8-7B21（防套作标记）
# ═══════════════════════════════════════════════════════

__copyright__ = "Copyright (C) 2026 EnoTZ-2009 · GPL-3.0 · SSCM-9F3A-C4E8-7B21"

"""
═════════════════════════════════════════════════════════════
  engine.py —— 自动化引擎（后台线程，持有浏览器）【社区版】
════════════════════════════════════════════════════════════
【职责】
  单独线程管理浏览器（持久化目录=登录状态长期保留），
  GUI 通过线程安全队列投递任务，线程把日志/状态通过回调传回 GUI。

【任务类型】（GUI 投递 → _dispatch 分发）
  login     打开某平台登录页，轮询等扫码（最长 config.LOGIN_TIMEOUT 秒）
  check_all 静默体检：无头浏览器只读Cookie判断各平台登录状态，读完即关
  publish   依次在所选平台执行自动填写/发布（平台间隔可设）
  hotspots  热点雷达：抓取各平台热榜
  quit      关浏览器并退出线程

【社区版说明】
  单账号单浏览器目录（登录态长期保留）。多账号矩阵、数据回收、
  在线选择器更新等进阶能力属于蜘蛛丝完整版（闭源付费）。

【内核切换】
  config.ENGINE_BACKEND 可选 "playwright"（默认）或 "patchright"
  （反检测分支，API 完全兼容，启用方法见 config.py 顶部注释）。

【线程安全约定】（改代码必须遵守）
  · GUI 线程只调 request_xxx() 投队列，绝不直接碰 playwright 对象
  · 引擎线程只通过 log_cb/status_cb/alert_cb/publish_done_cb 回调给 GUI
  · 回调里只往 queue 塞数据（GUI 每隔200ms轮询取走渲染）

【看门狗与预警联动】
  每次体检/登录/发布的登录判断都会同步给 watchdog.evaluate()，
  状态翻转（正常→失效 / 失效→正常）时经 mailer 发邮件，
  去重规则见 watchdog.py。

【残留进程清理】
  kill_stale_browsers()：只杀命令行带本工具 profile 路径的浏览器进程
  和 playwright 驱动进程，不碰用户日常浏览器。

【探测看门狗（v1.2.2）】
  _kill_profile_browsers(dir)：定向只杀某个 profile 的浏览器；
  _dog_call(func, profile)：带看门狗的探测调用——浏览器僵死挂住调用时，
  按超时杀该 profile 浏览器管道解僵。覆盖：体检探活/登录探测/close、
  登录等待循环、发布前登录探测、热点整轮抓取（修“僵死→队列全堵”）。
"""
import datetime
import json
import os
import queue
import threading
import time

import config
import mailer
import watchdog
from platforms import PLATFORMS, ORDER
from helpers import Flow, Result

# 版权溯源指纹（防套作暗桩之一：自测会校验；版权声明见文件头部）
SPIDERSILK_FP3 = "SSCM-E6C1-98F0-D3A7"


def kill_stale_browsers():
    """清理上次异常退出可能残留的浏览器/驱动进程。

    匹配非常保守，只杀两类：
    1. 命令行里带共享浏览器目录（SpiderSilk\\browser-profile）的进程
    2. 命令同时含 playwright/run-driver 或 patchright 的 node 驱动进程
    不会影响用户日常浏览器或其他程序。"""
    markers = [
        os.path.join(config.PROFILE_DIR, ""),                   # 共享浏览器目录
    ]
    try:
        import psutil
    except Exception:
        return
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            args = proc.info.get("cmdline") or []
            joined = " ".join(a for a in args if isinstance(a, str)).lower()
            if not joined:
                continue
            hit = any(m.lower() in joined for m in markers) or (
                "run-driver" in joined and ("playwright" in joined or "patchright" in joined))
            if hit:
                proc.kill()
        except Exception:
            continue


class Engine:
    def __init__(self):
        # v1.2.2：双队列优先级——前台（登录/发布/退出）永远先于后台（体检/热点）。
        # 背景：启动静默体检要逐个探测 6 平台（20~60 秒），期间用户点「登录」
        # 会全部排队"没反应"（12-09 现场投诉）；前台优先后，登录即刻执行，
        # 体检延后到空闲时段（且能直接复用登录刚拉起的可见浏览器，更快）。
        self._q_fg = queue.Queue()    # 前台：login / publish / 退出哨兵
        self._q_bg = queue.Queue()    # 后台：check_all / hotspots
        self._q = self._q_fg         # 兼容旧名（指向前台队列）
        self._thread = None
        self._pw = None
        self._ctx = None               # 可见浏览器上下文（登录/发布期间存在）
        self._pages = {}               # 页面缓存："平台" -> Page
        self._ctxs = {}                # 浏览器上下文池 {profile目录: ctx}
        self.log_cb = None             # callable(str)
        self.status_cb = None          # callable(key, logged_in: bool|None)
        self.alert_cb = None           # callable(payload dict) 预警结果回调
        self.publish_done_cb = None    # callable(dict) 发布结束回调（含各平台结果，供失败重试用）
        self.hotspots_cb = None         # callable(dict) 热榜抓取结果回调
        self.progress_cb = None          # callable(cur, total) 发布进度回调（第N/M个平台）
        self._stop = False
        self._last_pub_results = None   # 最近一次发布的详细结果
        self._last_pub_job = None       # 最近一次发布的原始任务（重试复用）

    # ---------------- 对外接口（GUI 线程调用） ----------------

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="engine")
        self._thread.start()

    def request_login(self, key):
        """打开某平台登录页（前台任务：优先于后台体检/热点）"""
        self._q_fg.put({"type": "login", "key": key})

    def request_check_all(self):
        """静默体检（后台任务：空闲时段才执行，不挡登录/发布）"""
        self._q_bg.put({"type": "check_all"})

    def request_publish(self, keys, content, mode, interval):
        """投递发布任务（前台任务）"""
        self._q_fg.put({"type": "publish", "keys": keys, "content": content,
                      "mode": mode, "interval": interval})

    def request_quit(self):
        self._q_fg.put(None)

    def request_hotspots(self):
        """请求抓取各平台热榜（后台任务，空闲时段执行）"""
        self._q_bg.put({"type": "hotspots"})

    # ---------------- 日志/状态回调 ----------------

    def _log(self, msg):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def _status(self, key, val):
        if self.status_cb:
            try:
                self.status_cb(key, val)
            except Exception:
                pass

    def _alert(self, payload):
        if self.alert_cb:
            try:
                self.alert_cb(payload)
            except Exception:
                pass

    def _progress(self, cur, total):
        """发布进度上报（第 cur/total 个平台）；GUI 用于按钮文字实时更新"""
        if self.progress_cb:
            try:
                self.progress_cb(cur, total)
            except Exception:
                pass

    # ---------------- 工作线程 ----------------

    @staticmethod
    def _import_backend():
        """v2.1：按 config.ENGINE_BACKEND 导入自动化内核。
        patchright = Playwright 的反检测分支（API 完全兼容），
        未安装/导入失败时自动回退官方 playwright，保证程序永远能跑。"""
        want = getattr(config, "ENGINE_BACKEND", "playwright").lower()
        if want == "patchright":
            try:
                from patchright.sync_api import sync_playwright   # 反检测内核
                return sync_playwright, "patchright"
            except Exception as e:
                # 回退时打日志（引擎已起，日志回调可用时才打；否则静默）
                try:
                    Engine._backend_note = f"patchright 未安装（{type(e).__name__}），已回退官方 playwright"
                except Exception:
                    pass
        from playwright.sync_api import sync_playwright           # 官方内核
        return sync_playwright, "playwright"

    def _run(self):
        try:
            sync_playwright, backend = self._import_backend()
        except Exception as e:
            self._log(f"[严重] 自动化组件加载失败：{e}")
            return
        if backend == "patchright":
            self._log("🛡 已启用 Patchright 反检测内核（--disable-blink-features=AutomationControlled 由内核内置）")
        else:
            note = getattr(Engine, "_backend_note", "")
            if note:
                self._log(f"ℹ️ {note}；如需启用请 pip install patchright（见 README 维护指南）")
        # 先清上次异常退出可能残留的浏览器（否则会锁住用户目录导致启动失败）
        try:
            kill_stale_browsers()
        except Exception:
            pass
        try:
            with sync_playwright() as pw:
                self._pw = pw
                while True:
                    job = self._next_job()
                    if job is None:
                        break
                    try:
                        self._dispatch(job)
                    except Exception as e:
                        self._log(f"[错误] 任务执行异常：{type(e).__name__}: {e}")
                self._close_ctx()
        except Exception as e:
            self._log(f"[严重] 浏览器引擎异常退出：{type(e).__name__}: {e}")

    def _next_job(self):
        """v1.2.2：带优先级的任务获取（前台登录/发布/退出 > 后台体检/热点）。
        两队列都空时以 0.25s 周期轮询（等待前台，兼顾后台不饿死）；
        stop_now() 置位 _stop 后立即退出返回 None。"""
        while not self._stop:
            try:
                return self._q_fg.get(timeout=0.25)   # ① 前台优先
            except queue.Empty:
                pass
            try:
                return self._q_bg.get_nowait()         # ② 空闲才做后台
            except queue.Empty:
                continue                               # ③ 都空：回①再等
        return None

    def _dispatch(self, job):
        t = job.get("type")
        if t == "login":
            self._do_login(job["key"])
        elif t == "check_all":
            self._do_check_all()
        elif t == "hotspots":
            self._do_hotspots()
        elif t == "publish":
            try:
                self._do_publish(job)
            finally:
                # 无论发布结果如何（含异常/提前返回），都通知界面复位按钮
                if self.publish_done_cb:
                    try:
                        self.publish_done_cb(self._last_pub_results)
                    except TypeError:
                        self.publish_done_cb()      # 兼容旧签名
                    except Exception:
                        pass

    def stop_now(self):
        """用户关闭窗口时调用：中断长任务并请求退出"""
        self._stop = True
        self.request_quit()

    # ---------------- 浏览器启动（v2.1：支持任意 profile 目录） ----------------

    def _launch_persistent(self, headless: bool, profile_dir: str = None):
        """按 Edge → Chrome → 内置 Chromium 顺序启动持久化浏览器。
        profile_dir：v2.1 账号隔离目录；不传=主账号旧目录（兼容旧调用）。
        返回 (ctx, channel名)；全部失败返回 (None, 最后异常)。"""
        profile_dir = profile_dir or config.PROFILE_DIR
        last_err = None
        for channel in ("msedge", "chrome", None):
            try:
                kwargs = dict(
                    user_data_dir=profile_dir,
                    headless=headless,
                )
                if headless:
                    kwargs["viewport"] = {"width": 1280, "height": 800}
                else:
                    kwargs["viewport"] = None
                    kwargs["args"] = [
                        "--start-maximized",
                        "--lang=zh-CN",
                        "--disable-blink-features=AutomationControlled",
                    ]
                    kwargs["ignore_default_args"] = ["--enable-automation"]
                if channel:
                    kwargs["channel"] = channel
                ctx = self._pw.chromium.launch_persistent_context(**kwargs)
                try:
                    ctx.add_init_script(
                        "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
                except Exception:
                    pass
                try:
                    # 富文本粘贴链路需要剪贴板权限（Chromium 对自动化上下文放宽）
                    ctx.grant_permissions(["clipboard-read", "clipboard-write"])
                except Exception:
                    pass
                return ctx, channel
            except Exception as e:
                last_err = e
        return None, last_err

    # ---------------- 探测看门狗（v1.2.2：解僵） ----------------

    @staticmethod
    def _kill_profile_browsers(profile_dir):
        """定向杀掉命令行带 profile_dir 的浏览器进程（只影响本工具 profile）。
        供看门狗解僵用：浏览器进程活着但管道僵死时，杀掉进程能让挂住的
        Playwright 同步调用立刻抛错返回（sync API 不能跨线程干预，
        杀进程是唯一干净解法）。返回杀掉的 pid 列表。"""
        killed = []
        try:
            import psutil
        except Exception:
            return killed
        marker = (profile_dir or "").lower()
        if not marker:
            return killed
        for proc in psutil.process_iter(["pid", "cmdline"]):
            try:
                args = proc.info.get("cmdline") or []
                joined = " ".join(a for a in args if isinstance(a, str)).lower()
                if marker in joined:
                    proc.kill()
                    killed.append(proc.pid)
            except Exception:
                continue
        if killed:
            time.sleep(1.0)    # v1.2.2：给 profile 目录锁释放留一拍（Terminate 后句柄关闭需要一点时间）
        return killed

    @staticmethod
    def _dog_call(func, profile, timeout=None):
        """带看门狗的探测调用（v1.2.2）。
        场景：体检/登录前探测（ctx.cookies() 等）遇到浏览器进程活着但
        管道僵死 → 同步调用永远挂住 → 单线程引擎的整条任务队列堵塞
        （v1.2.1 发布当天现场：启动体检的无头 Edge 僵死，登录全无响应）。
        方案：看门狗线程 timeout 秒后仍未返回 → 杀该 profile 的浏览器，
        管道断裂让挂住的调用抛错解围；正常完成的调用零扰动。"""
        if timeout is None:
            timeout = config.PROBE_DOG_TIMEOUT
        done = threading.Event()

        def _bark():
            if not done.wait(timeout):
                Engine._kill_profile_browsers(profile)

        threading.Thread(target=_bark, daemon=True,
                         name="probe-dog").start()
        try:
            return func()
        finally:
            done.set()

    @staticmethod
    def _ctx_alive(ctx) -> bool:
        """上下文真实探活（v1.2.1 新增）。
        cookies() 与浏览器进程做一次真实往返，浏览器已关闭必然抛错。
        旧写法「_ = ctx.pages」只是读本地列表，浏览器关了也不抛 →
        永远探不出死活，用户手动关闭浏览器窗口后登录/体检/发布全部
        连环 TargetClosedError 且引擎永不重建——本修复的根因点。"""
        try:
            ctx.cookies()
            return True
        except Exception:
            return False

    def _ensure_ctx(self, acc_profile: str = None):
        """取得可见浏览器上下文（登录/发布用）；不存在则启动。
        v2.1：按 profile 目录从 _ctxs 池取（多账号各自一个浏览器）。
        不传=主账号（兼容旧调用，并维持 self._ctx 指向主账号）。
        v1.2.1：探活改用 _ctx_alive（真实往返），浏览器被手动关闭后
        能被探出并自动重开，不再连环 TargetClosedError。"""
        profile = acc_profile or config.PROFILE_DIR
        ctx = self._ctxs.get(profile)
        if ctx is not None:
            # v1.2.2：探活上狗——浏览器僵死（进程活/管道死）时 cookies() 永挂，
            # 看门狗超时杀进程解僵，_ctx_alive 捕获管道断裂判死 → 出池重建
            if self._dog_call(lambda: self._ctx_alive(ctx), profile):
                if profile == config.PROFILE_DIR:
                    self._ctx = ctx                        # 兼容旧字段
                return ctx
            self._ctxs.pop(profile, None)   # 已失效，丢弃重建（v1.2.1：能探出死了）
            if self._ctx is ctx:
                self._ctx = None
        ctx, channel = self._launch_persistent(headless=False, profile_dir=profile)
        if ctx is None:
            self._log("✗ 无法启动浏览器：请确认本机已安装 Microsoft Edge 或 Chrome（Windows 自带 Edge）")
            self._log(f"  详细原因：{channel}")
            return None
        self._ctxs[profile] = ctx
        if profile == config.PROFILE_DIR:              # 主账号同步旧字段
            self._ctx = ctx
            name = {"msedge": "Microsoft Edge", "chrome": "Chrome"}.get(channel, "内置 Chromium")
            self._log(f"💻 浏览器已启动（使用本机 {name}，登录状态自动保留在本机）")
        return ctx

    def _close_ctx(self):
        """关闭全部浏览器上下文（v2.1：多账号池 + 兼容旧主账号字段）。
        v1.2.2：close 上狗——僵死上下文的 close() 会永挂（无超时上限），
        看门狗超时杀进程解围，退出不被僵尸拖死。"""
        if self._ctx is not None:                       # 兼容：旧字段指向的也在池里
            c = self._ctx
            try:
                self._dog_call(lambda: c.close(), config.PROFILE_DIR)
            except Exception:
                pass
            self._ctx = None
        for profile, ctx in list(self._ctxs.items()):
            try:
                self._dog_call(lambda c=ctx: c.close(), profile)
            except Exception:
                pass
        self._ctxs = {}

    def _page_for(self, key):
        """取该平台的发布页：优先复用已打开的标签页，否则新建。"""
        pk = key
        # 复用前探活（页面被关掉就重建）
        page = self._pages.get(pk)
        if page is not None:
            try:
                page.bring_to_front()
                return page
            except Exception:
                self._pages.pop(pk, None)
        ctx = self._ensure_ctx(config.PROFILE_DIR)
        if ctx is None:
            return None
        try:
            page = ctx.new_page()
        except Exception:
            # v1.2.1：探活刚通过浏览器又被关（秒关竞态）→ 丢弃重建一次再试
            self._ctxs.pop(config.PROFILE_DIR, None)
            if self._ctx is ctx:
                self._ctx = None
            ctx = self._ensure_ctx(config.PROFILE_DIR)
            if ctx is None:
                return None
            try:
                page = ctx.new_page()
            except Exception as e:
                self._log(f"✗ 创建页面失败：{type(e).__name__}: {e}")
                return None
        self._pages[pk] = page
        return page

    # ---------------- 任务：热点雷达 ----------------

    def _do_hotspots(self):
        """抓取各平台热榜（urllib 四源 + Playwright 知乎）。
        结果经 hotspots_cb 回传 GUI；失败源不会中断整体。"""
        import hotspot
        if self._stop:
            return
        self._log("📡 正在抓取各平台热榜…（约5~20秒）")
        # v1.2.2：整轮抓取上狗（知乎无头浏览器僵死会永挂；正常全程≤60s，给 90s）
        data = self._dog_call(
            lambda: hotspot.fetch_all(pw=self._pw),
            config.PROFILE_DIR, timeout=90)
        try:
            n = sum(len(v) for v in (data.get("items") or {}).values())
        except Exception:
            data, n = {"items": {}, "ok": [], "errors": {}}, 0
        if n:
            self._log("📡 热榜已抓取：" + str(n) + " 条（来源 "
                      + "、".join(hotspot.SOURCE_NAMES.get(k, k)
                                   for k in data.get("ok", [])) + "）")
        else:
            self._log("✗ 热榜抓取失败：所有源都未成功（检查网络或稍后再试）")
        if self.hotspots_cb:
            try:
                self.hotspots_cb(data)
            except Exception:
                pass

    # ---------------- 任务：登录 ----------------

    def _do_login(self, key):
        """打开某平台的登录页等扫码（登录态在共享浏览器目录里长期保留）"""
        plat = PLATFORMS.get(key)
        if plat is None:
            return
        ctx = self._ensure_ctx(config.PROFILE_DIR)
        if ctx is None:
            return
        try:
            if self._dog_call(lambda: plat.logged_in(ctx), config.PROFILE_DIR):
                self._log(f"✓ {plat.name} 已是登录状态")
                self._status(key, True)
                self._record_one(key, True)
                page = self._page_for(key)
                if page is not None:
                    try:
                        page.goto(plat.login_url, wait_until="domcontentloaded", timeout=45000)
                    except Exception:
                        pass
                return
        except Exception:
            pass

        page = self._page_for(key)
        if page is None:
            return
        try:
            page.goto(plat.login_url, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            self._log(f"✗ {plat.name} 登录页打开失败：{type(e).__name__}: {e}")  # v1.2.1：带具体原因
            return
        self._log(f"🔑 已打开 {plat.name} 登录页，请在弹出的浏览器窗口中扫码/登录…")
        deadline = time.time() + config.LOGIN_TIMEOUT
        while time.time() < deadline and not self._stop:
            try:
                # v1.2.2：单次等待上狗（正常 2 秒内完成；僵死超 25s 杀进程解僵）
                self._dog_call(lambda: page.wait_for_timeout(2000),
                               config.PROFILE_DIR)
            except Exception:
                # v1.2.1：等待期间浏览器被手动关闭——中止等待，不当作程序错误刷屏
                # （v1.2.2 看门狗解僵杀进程后同样落到这里：管道断→异常→优雅中止）
                self._log(f"ℹ 浏览器窗口已被关闭，{plat.name} 登录等待中止")
                self._status(key, None)
                return
            try:
                if self._dog_call(lambda: plat.logged_in(ctx), config.PROFILE_DIR):
                    self._log(f"🎉 {plat.name} 登录成功！状态已保存，下次无需重复登录")
                    self._status(key, True)
                    self._record_one(key, True)
                    return
            except Exception:
                pass
        self._status(key, None)
        self._log(f"⏳ {plat.name} 登录等待超时；若你已完成登录，可点击「重新体检」刷新")

    # ---------------- 任务：全平台体检 ----------------

    def _do_check_all(self):
        """静默体检：各平台各起一次无头浏览器读 Cookie，读完即关。
        v1.2.2：探测/关闭调用全部上探测看门狗——浏览器僵死时按超时
        杀掉解僵，不再把单线程队列挂死在第一个平台上。"""
        states = {}
        t0 = time.time()
        for key in ORDER:
            if self._stop:                       # v1.2.2：关停不等体检跑完
                break
            plat = PLATFORMS[key]
            profile = config.PROFILE_DIR
            # 已在池里的可见上下文直接用（免得把用户正开着的浏览器关掉）
            exist = self._ctxs.get(profile)
            temp = None
            try:
                if exist is not None:
                    if self._dog_call(lambda: self._ctx_alive(exist), profile):   # 探活上狗（v1.2.2）
                        ctx = exist
                    else:
                        self._ctxs.pop(profile, None)    # 死上下文出池（能探出死了）
                        if self._ctx is exist:
                            self._ctx = None
                        ctx = None
                else:
                    ctx = None
                if ctx is None:
                    temp, err = self._launch_persistent(headless=True, profile_dir=profile)
                    if temp is None:
                        self._log(f"✗ 体检失败：无法启动浏览器（{err}）")
                        self._alert({"failed": [], "recovered": [], "email_sent": False,
                                     "email_enabled": mailer.is_ready(), "error": True})
                        return
                    ctx = temp
                ok = bool(self._dog_call(lambda: plat.logged_in(ctx), profile))
            except Exception:
                ok = False
            finally:
                if temp is not None:                       # 无头临时浏览器读完即关
                    try:                                   # v1.2.2：close 同样上狗，僵死可解
                        self._dog_call(lambda: temp.close(), profile)
                    except Exception:
                        pass
            states[key] = ok

        ok_cnt = sum(1 for v in states.values() if v)
        self._log(f"🔎 体检完成：{ok_cnt}/{len(states)} 个平台登录有效"
                  + f"，耗时 {round(time.time() - t0)} 秒")
        for key in ORDER:
            val = states.get(key, False)
            self._status(key, val)
            if not val:
                self._log(f"  ✗ {PLATFORMS[key].name}：未登录或已失效")
        self._report_states(states)

    # ---------------- 看门狗 + 邮件预警 ----------------

    def _record_one(self, key, ok):
        """记录单平台状态并按需发预警（登录/发布等单点位发现状态变化时）"""
        try:
            failed, recovered = watchdog.evaluate(
                {key: ok}, {k: PLATFORMS[k].name for k in ORDER})
            self._send_alert_mail(failed, recovered)
        except Exception as e:
            self._log(f"  （状态记录异常：{type(e).__name__}）")

    def _report_states(self, states):
        """体检结果写入看门狗，状态变化触发邮件"""
        try:
            failed, recovered = watchdog.evaluate(
                states, {k: PLATFORMS[k].name for k in ORDER})
        except Exception:
            failed, recovered = [], []
        for n in failed:
            self._log(f"  ⚠️ {n} 由正常转为失效")
        for n in recovered:
            self._log(f"  ✅ {n} 已恢复正常")
        self._send_alert_mail(failed, recovered, states)

    def _send_alert_mail(self, failed, recovered, states=None):
        """有变化才处理邮件；把当前失效清单同步给界面横幅"""
        email_enabled = mailer.is_ready()
        email_sent = False
        if failed or recovered:
            if email_enabled:
                ok, err = mailer.send_alert(failed, recovered)
                if ok:
                    email_sent = True
                    s = mailer.load_settings()
                    self._log(f"📧 预警邮件已发送至 {s.get('receiver')}")
                else:
                    self._log(f"✗ 预警邮件发送失败：{err}")
            else:
                self._log("ℹ️ 未启用邮件预警（可在「预警设置」中绑定邮箱，失效时自动提醒）")
        if states:
            failed_names = [PLATFORMS[k].name for k in ORDER
                            if states.get(k) is False]
        else:
            failed_names = list(failed)
        self._alert({
            "failed": failed_names,         # 当前失效平台名列表（给首页横幅用）
            "alerted": list(failed),        # 本次真正新失效/补发提醒的平台
            "recovered": list(recovered),
            "email_sent": email_sent,
            "email_enabled": email_enabled,
        })

    # ---------------- 任务：发布 ----------------

    def _do_publish(self, job):
        # 先清空：提前 return（浏览器起不来/未勾平台）时不能让界面拿到上一轮结果
        self._last_pub_results = None
        keys = [k for k in job["keys"] if k in PLATFORMS]
        content = job["content"]
        mode = job.get("mode", "semi")
        interval = job.get("interval", config.DEFAULT_INTERVAL)
        # 保存原始任务（失败自动重试时复用相同内容）
        self._last_pub_job = {"keys": keys, "content": content,
                              "mode": mode, "interval": interval}

        if not keys:
            self._log("✗ 未选择任何发布平台")
            return
        ctx = self._ensure_ctx()                     # 共享浏览器（登录态所在地）
        if ctx is None:
            return

        # ── 多视频（分段）展开：videos 列表存在时逐段发布 ──
        videos = content.get("videos") or \
                 ([content["video"]] if content.get("video") else [])
        episodes = list(videos)
        if len(episodes) > 1:
            coll = content.get("collection") or "默认合集"
            self._log(f"🎬 检测到 {len(episodes)} 段视频，将逐段发布："
                      f"合集「{coll}」+ 标题自动编号"
                      + ("（第N集）" if content.get("auto_numbering", True) else ""))
            base_title = (content.get("title") or "").strip()
            all_details, all_results = [], []
            for ep, v in enumerate(episodes, 1):
                if self._stop:
                    self._log("⏹ 收到退出请求，中止后续分段发布")
                    break
                sub = dict(content)
                sub["video"] = v
                sub["episode"] = ep
                sub["episodes_total"] = len(episodes)
                # 自动编号：标题加"第N集"（有合集时）；无合集时可加 (N/M)
                if content.get("auto_numbering", True) and base_title:
                    if content.get("collection"):
                        sub["title"] = f"{base_title} 第{ep}集"
                    else:
                        sub["title"] = f"{base_title}（{ep}/{len(episodes)}）"
                self._log(f"═══════ 第 {ep}/{len(episodes)} 段："
                          f"{os.path.basename(v)} ═══════")
                if ep > 1:
                    self._log("⏳ 段间隔 10 秒（等各平台呼吸，降低风控）…")
                    for _ in range(10):
                        if self._stop:
                            break
                        time.sleep(1)
                details, results = self._publish_round(
                    keys, sub, mode, interval, f"{base_title}第{ep}集")
                all_details.extend(details)
                all_results.extend(results)
            self._last_pub_results = all_details
            self._log("═══════ 多段发布全部完成 ═══════")
            for plat, res in all_results:
                self._log(f"  {plat.name}："
                          + ("✅" if res.filled else "⚠️ " + res.msg))
            self._save_history(all_results, mode,
                               (content.get("collection") or base_title)[:30])
            return

        # ── 单视频/图文：原有流程 ──
        snippet = (content.get("title") or content.get("body") or "")[:30]
        details, results = self._publish_round(
            keys, content, mode, interval, snippet)
        self._last_pub_results = details

        # 发布汇总
        self._log("═══════ 本次发布汇总 ═══════")
        for plat, res in results:
            tag = "✅ 已自动填写" if res.filled else "⚠️ " + res.msg
            if res.filled and mode == "auto":
                tag = "✅ 已自动填写并尝试发布"
            self._log(f"  {plat.name}：{tag}")
        if mode == "semi":
            self._log("（半自动模式：请到浏览器各平台页面确认无误后，逐个点击「发布」按钮）")
        # 注意：多段模式不要在此再存一条历史，上面分支已经存过
        if len(episodes) <= 1:
            self._save_history(results, mode, snippet)

    def _publish_round(self, keys, content, mode, interval, title_snippet):
        """一轮发布（单视频/图文/多段模式的其中一段）。
        返回 (details, results)：详情列表 + (平台, Result) 列表。"""
        mode_name = "全自动" if mode == "auto" else "半自动"
        self._log(f"🚀 开始{mode_name}发布，共 {len(keys)} 个平台："
                  + "、".join(PLATFORMS[k].name for k in keys))

        results = []
        details = []   # [(key, 平台名, 是否成功, msg), ...] 供界面失败重试用
        for idx, key in enumerate(keys):
            plat = PLATFORMS[key]
            if self._stop:
                self._log("⏹ 收到退出请求，中止后续平台发布")
                break
            if idx > 0:
                wait = interval if mode == "auto" else min(interval, 4)
                if wait > 0:
                    self._log(f"⏳ 等待 {max(wait, 0)} 秒后处理下一个平台（降低风控风险）…")
                    for _ in range(int(wait)):
                        if self._stop:
                            break
                        time.sleep(1)

            self._log(f"── {plat.emoji} {plat.name}（{idx + 1}/{len(keys)}）──")
            ctx = self._ensure_ctx(config.PROFILE_DIR)
            if ctx is None:
                results.append((plat, Result(False, "浏览器启动失败")))
                details.append((key, plat.name, False, "浏览器启动失败"))
                self._progress(idx + 1, len(keys))
                continue
            try:
                # v1.2.2：发布前登录探测上狗（cookies() 无超时，僵死会堵死发布队列）
                logged = self._dog_call(lambda: plat.logged_in(ctx),
                                        config.PROFILE_DIR)
            except Exception:
                logged = False
            if not logged:
                self._log(f"  ✗ {plat.name} 未登录或登录过期，已跳过；请先在左侧登录")
                self._status(key, False)
                self._record_one(key, False)
                results.append((plat, Result(False, "未登录")))
                details.append((key, plat.name, False, "未登录"))
                self._progress(idx + 1, len(keys))   # 跳过也算处理完一个
                continue
            self._record_one(key, True)

            page = self._page_for(key)
            if page is None:
                results.append((plat, Result(False, "浏览器标签页创建失败")))
                details.append((key, plat.name, False, "浏览器标签页创建失败"))
                self._progress(idx + 1, len(keys))
                continue
            f = Flow(self._log, page, content, mode)
            try:
                res = plat.publish(f)
            except Exception as e:
                res = Result(False, f"自动化过程出错：{type(e).__name__}: {e}")
                self._pages.pop(key, None)

            # 流程中可能切换到新页面（如公众号新标签），记录复用
            self._pages[key] = getattr(f, "page", None) \
                if f.page is not None else self._pages.get(key)
            self._log(f"  → {res.msg}")
            results.append((plat, res))
            details.append((key, plat.name, bool(res.filled), res.msg))
            self._progress(idx + 1, len(keys))       # 每完成一个平台上报进度
        _ = title_snippet   # 预留给历史记录（外层已拼装）
        return details, results

    def _save_history(self, results, mode, title_snippet=""):
        """发布记录写入 history.jsonl（每行一条 JSON）。"""
        try:
            rec = {
                "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "mode": mode,
                "title": title_snippet,
                "platforms": [{"name": p.name, "ok": r.filled} for p, r in results],
            }
            with open(config.HISTORY_PATH, "a", encoding="utf-8") as fp:
                fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass
