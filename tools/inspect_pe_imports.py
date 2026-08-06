# -*- coding: utf-8 -*-
"""列出一个 DLL/EXE 的导入表，用来排查 DLL 版本冲突。

    python tools/inspect_pe_imports.py <path-to.dll>

本项目就是用它定位到 Qt6Core 依赖的 icuuc.dll 被 conda 的旧版顶替，
详见 compat.py。纯 stdlib，不需要额外依赖。
"""
import struct
import sys
from pathlib import Path


def imports(path):
    d = Path(path).read_bytes()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    assert d[pe:pe + 4] == b"PE\0\0", "不是 PE 文件"
    coff = pe + 4
    nsec, = struct.unpack_from("<H", d, coff + 2)
    optsz, = struct.unpack_from("<H", d, coff + 16)
    opt = coff + 20
    magic, = struct.unpack_from("<H", d, opt)
    dirs = opt + (112 if magic == 0x20B else 96)
    imp_rva, _ = struct.unpack_from("<II", d, dirs + 8)

    secs = []
    for i in range(nsec):
        o = opt + optsz + i * 40
        vsz, va, rsz, ra = struct.unpack_from("<IIII", d, o + 8)
        secs.append((va, max(vsz, rsz), ra))

    def r2o(rva):
        for va, sz, ra in secs:
            if va <= rva < va + sz:
                return ra + (rva - va)
        return None

    out, off = [], r2o(imp_rva)
    while True:
        f = struct.unpack_from("<IIIII", d, off)
        if not any(f):
            break
        n = r2o(f[3])
        out.append(d[n:d.index(b"\0", n)].decode(errors="replace"))
        off += 20
    return out


if __name__ == "__main__":
    for name in imports(sys.argv[1]):
        print(name)
