# -*- coding: utf-8 -*-
"""Windows DLL 冲突修正。必须在 import PySide6 之前调用。

问题：Anaconda/Miniconda 的 Python 会把 `Library\\bin` 加进 DLL 搜索目录，
且它排在 System32 之前。那里的 ICU 版本（如 73）常与 PySide6 编译时用的
System32 版本（Win11 是 72）不同。ICU 的导出符号带版本后缀
（u_strlen_72 / u_strlen_73），版本不匹配就报
"DLL load failed ... 找不到指定的程序"（WinError 127）。

修法：先手动加载 System32 的那份。Windows 加载器按 DLL 基名去重，
已加载的模块会被复用，所以之后 Qt 解析 icuuc.dll 时拿到的就是正确版本。
比调整 add_dll_directory 顺序可靠——后者的多目录优先级官方不保证。
"""
import ctypes
import os
import sys
from pathlib import Path

# Qt6Core 依赖的 ICU 组件
_ICU_DLLS = ("icuuc.dll", "icuin.dll", "icudt.dll")


def fix_dll_search(verbose=False):
    """返回成功预加载的 DLL 名列表。非 Windows 或找不到文件时安全跳过。"""
    if sys.platform != "win32":
        return []
    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    done = []
    for name in _ICU_DLLS:
        p = sys32 / name
        if not p.is_file():
            continue
        try:
            ctypes.WinDLL(str(p))
            done.append(name)
        except OSError as e:
            if verbose:
                print(f"[compat] 预加载 {name} 失败: {e}")
    # 双保险：把 System32 也加进搜索目录
    try:
        os.add_dll_directory(str(sys32))
    except (OSError, AttributeError):
        pass
    if verbose and done:
        print(f"[compat] 已预加载 System32 的 {', '.join(done)}")
    return done
