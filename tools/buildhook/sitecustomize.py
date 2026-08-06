# -*- coding: utf-8 -*-
"""构建期启动钩子，只由 build.py 通过 PYTHONPATH 启用。

PyInstaller 的 PySide6 hook 会在隔离子进程里 import QtCore 来探测依赖。
那个进程不执行 main.py，所以拿不到 compat 的 ICU 修正，在 conda 环境下
会直接失败（WinError 127）。清 PATH 也没用——conda 是由解释器自身注入
DLL 搜索目录的，不经过 PATH。

sitecustomize 由 site.py 在任何用户代码之前导入，且 PYTHONPATH 会被
子进程继承，所以 PyInstaller 派生的所有进程都覆盖得到。

从 python.org 的 Python 构建时不需要这个（没有 conda 的 ICU），留着也无害。
"""
try:
    import compat

    compat.fix_dll_search()
except Exception:
    pass   # 构建期钩子失败不应中断解释器启动
