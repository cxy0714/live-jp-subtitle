# -*- coding: utf-8 -*-
"""打包成免安装的 exe（onedir）。

    pip install pyinstaller
    python build.py

产物：dist/JPSubtitle/JPSubtitle.exe

模型不打进去，首次运行才下载到 HF 缓存（~/.cache/huggingface），
否则包会有好几个 GB。控制台窗口保留：首次下载要看进度，RTF 日志要看是否跟得上。
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "JPSubtitle"
ROOT = Path(__file__).parent

# 这些包有二进制/数据文件，PyInstaller 自动分析抓不全，必须显式 collect
COLLECT = ["soundcard", "ctranslate2", "faster_whisper", "tokenizers",
           "huggingface_hub", "onnxruntime", "av"]

# 用不到的 Qt 模块，排掉能省一两百 MB
EXCLUDE = ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
           "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtMultimedia",
           "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtBluetooth", "PySide6.QtSql",
           "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtOpenGL",
           "torch", "transformers", "matplotlib", "scipy", "pandas", "tkinter"]


def build_env():
    """构建用环境变量。

    PATH 保持完整——conda 的 `Library\\bin` 里既有必须打包的 ffi.dll
    （conda 版 _ctypes.pyd 依赖它，且名字和 python.org 版的 libffi-8.dll
    不同，PyInstaller 的 hook 不认识），也有会冲突的 ICU。两者同目录，
    没法按路径取舍，所以先全都让它找到，构建完再删 ICU（见 strip_icu）。
    """
    env = dict(os.environ)
    # PyInstaller 的 PySide6 hook 会在隔离子进程里 import QtCore。
    # 用 sitecustomize 让 ICU 修正在解释器启动阶段生效，PYTHONPATH 会被
    # 子进程继承，所以派生进程都覆盖得到。详见 tools/buildhook/。
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tools" / "buildhook"), str(ROOT)])
    return env


def strip_icu(out):
    """删掉打进包的 ICU。

    Windows 10/11 在 System32 自带 ICU，PySide6 就是按它编译的。
    conda 那份版本不同（符号带版本后缀，如 u_strlen_72 / _73），
    留在包里会让 exe 在所有机器上报 WinError 127。
    """
    hits = sorted(out.rglob("icu*.dll"))
    if not hits:
        print("[ok] 包内无 ICU DLL")
        return
    for p in hits:
        print(f"[fix] 删除 {p.relative_to(out)} ({p.stat().st_size / 1e6:.1f} MB)")
        p.unlink()
    print(f"[ok] 已删除 {len(hits)} 个 ICU DLL，运行时会用 System32 的")


def check_bundle(out):
    """确认关键二进制都在。"""
    ok = True
    for pat, why in [("ffi*.dll", "ctypes 依赖"), ("*silero_vad*.onnx", "VAD 模型"),
                     ("Qt6Core.dll", "Qt 核心"), ("Qt6Widgets.dll", "Qt 界面")]:
        hits = list(out.rglob(pat))
        if hits:
            print(f"[ok] {pat} ({why})")
        else:
            print(f"[!!] 缺 {pat} ({why})")
            ok = False
    return ok


def main():
    for d in ("build", "dist"):
        shutil.rmtree(ROOT / d, ignore_errors=True)

    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--name", NAME, "--onedir", "--console"]
    for m in COLLECT:
        cmd += ["--collect-all", m]
    for m in EXCLUDE:
        cmd += ["--exclude-module", m]
    sep = ";" if sys.platform == "win32" else ":"
    cmd += ["--add-data", f"{ROOT / 'README.md'}{sep}."]
    cmd.append(str(ROOT / "main.py"))

    print("运行:", " ".join(cmd), "\n")
    rc = subprocess.call(cmd, cwd=ROOT, env=build_env())
    if rc != 0:
        return rc
    out = ROOT / "dist" / NAME
    strip_icu(out)
    check_bundle(out)
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    print(f"\n完成: {out / (NAME + '.exe')}\n体积: {size:.0f} MB")
    print("测试: dist/JPSubtitle/JPSubtitle.exe --list-devices")
    return 0


if __name__ == "__main__":
    sys.exit(main())
