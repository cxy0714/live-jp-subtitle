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


def clean_env():
    """把 PATH 清到只剩系统目录和本 venv。

    否则 PyInstaller 会把 conda 的 ICU（版本与 Qt 要求的不符）当依赖打进包，
    导致 exe 在所有机器上都报 WinError 127。详见 compat.py。
    """
    env = dict(os.environ)
    root = Path(sys.executable).parent
    keep = [str(root), str(root / "Scripts"),
            r"C:\Windows\System32", r"C:\Windows", r"C:\Windows\System32\Wbem"]
    env["PATH"] = os.pathsep.join(keep)
    env.pop("CONDA_PREFIX", None)
    return env


def check_bundle(out):
    """确认没有把错版本的 ICU 打进去。"""
    bad = [p for p in out.rglob("icu*.dll")]
    if bad:
        print("\n[!!] 包里出现 ICU DLL，可能是 conda 的错版本：")
        for p in bad:
            print(f"     {p.name} {p.stat().st_size} bytes ver="
                  f"{p.relative_to(out)}")
        print("     Qt 需要 System32 的版本。建议删掉这些文件后再测试 exe。")
        return False
    print("[ok] 包内无 ICU DLL，运行时会用 System32 的（正确）")
    return True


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
    rc = subprocess.call(cmd, cwd=ROOT, env=clean_env())
    if rc != 0:
        return rc
    out = ROOT / "dist" / NAME
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    check_bundle(out)
    print(f"\n完成: {out / (NAME + '.exe')}\n体积: {size:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
