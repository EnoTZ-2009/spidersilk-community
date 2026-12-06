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
 clipboardimg.py —— 图片进系统剪贴板（供编辑器 Ctrl+V 粘贴）
════════════════════════════════════════════════════════════
【职责】
  把本地图片文件复制到 Windows 剪贴板（CF_DIB 位图格式）。
  这是"纯文本模式下图片插入各平台正文"的核心通道：
  编辑器里 Ctrl+V 时会把图片按"粘贴图片"处理并自动上传。

【何时会被调用】
  platforms.py 里纯文本模式的图片粘贴流程（每张图调用一次）

【你可能会改的地方】
  · 超过 2800px 自动等比缩小 → 想发原图把 if 块删掉即可
"""
import os


def copy_image_to_clipboard(path: str) -> bool:
    """将图片复制到 Windows 剪贴板（CF_DIB 格式）。
    成功返回 True；失败（非 Windows / 无权限 / 文件损坏）返回 False。"""
    if not os.path.isfile(path):
        return False
    # 依次 import（打包环境可能缺失，缺了就走 False 回退流程）
    try:
        import io
        import win32clipboard
        import win32con
        from PIL import Image
    except Exception:
        return False

    try:
        img = Image.open(path)
        # ── 预处理：超大图压缩 + 统一为 RGB（多数编辑器不支持CMYK等模式）──
        w, h = img.size
        if max(w, h) > 2800:                     # 2800px 上限，避免粘贴卡顿
            ratio = 2800 / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        if img.mode == "RGBA":                   # 透明PNG铺白底（编辑器兼容性更好）
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[3])
            img = bg

        # ── 转成 DIB 数据写剪贴板 ──
        # 剪贴板要求 CF_DIB 格式：BMP 文件去掉前14字节文件头即是
        with io.BytesIO() as output:
            img.save(output, "BMP")
            data = output.getvalue()[14:]        # 跳过 BMP 文件头得到 DIB

        win32clipboard.OpenClipboard()           # 打开剪贴板（独占，操作完必须关闭）
        try:
            win32clipboard.EmptyClipboard()      # 清空旧内容
            win32clipboard.SetClipboardData(win32con.CF_DIB, data)  # 放入位图
        finally:
            win32clipboard.CloseClipboard()      # 无论成败都要关闭，否则系统剪贴板被锁
        return True
    except Exception:
        return False
