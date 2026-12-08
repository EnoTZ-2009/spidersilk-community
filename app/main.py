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
main.py —— 程序入口（启动就在这里）
══════════════════════════════════════════════════════
【职责】
  按启动参数分发：
    无参数          → 打开图形界面（Qt 版）
    --qt            → Qt 版界面（同无参数；显式指定用）
    --selftest      → 运行自动化自测（排查问题用，结果写入
                      %LOCALAPPDATA%\\SpiderSilk\\selftest.log）

【重新打包命令】（需先装: pip install pyinstaller + app/requirements.txt 全部依赖；
  在仓库根目录执行；打完包务必做下述"手动瘦身 + 双验证"）
  pyinstaller --noconfirm --clean --windowed ^
    --name 蜘蛛丝社区版 ^
    --add-data "app/mock_editor.html;." --add-data "app/requirements.txt;." ^
    --collect-all playwright --collect-all mammoth ^
    --collect-all markdown --collect-all docx ^
    --collect-submodules PySide6 ^
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick3D ^
    --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.Qt3D --exclude-module PySide6.QtGraphs ^
    --exclude-module PySide6.QtCharts --exclude-module PySide6.QtSvg ^
    --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtNetwork ^
    --exclude-module PySide6.QtSql --exclude-module PySide6.QtTest ^
    --exclude-module PySide6.QtBluetooth --exclude-module PySide6.QtSerialPort ^
    --exclude-module PySide6.QtPositioning --exclude-module PySide6.QtSensors ^
    --exclude-module PySide6.QtWebSockets --exclude-module PySide6.QtXml ^
    --exclude-module PySide6.QtOpenGL --exclude-module PySide6.QtOpenGLWidgets ^
    --exclude-module patchright ^
    --hidden-import win32clipboard --hidden-import win32con ^
    --hidden-import integrity ^
    --icon app/app.ico app/main.py

【打完包必做·手动瘦身（约 406MB → 239MB）】
  1. 删 dist\\蜘蛛丝社区版\\_internal\\patchright\\（静态分析误收约 100MB）
  2. 删 _internal\\PySide6\\ 下所有 "Qt6Quick/Qml/Pdf/3D/Graphs/Network/..."
     等无关 DLL（保留 opengl32sw.dll）与 translations\\ 文件夹
  3. 双验证（退出码均须为 0）：
     蜘蛛丝社区版.exe --selftest
     设环境变量 MEDIAHUB_SMOKE=12 后运行 蜘蛛丝社区版.exe（GUI 冒烟）
"""
import sys


def main():
    if "--selftest" in sys.argv:      # 自测模式：无界面，跑完退出
        from selftest import run_selftest
        sys.exit(run_selftest())
    from main_qt import run           # Qt 版界面
    run()


if __name__ == "__main__":
    main()

