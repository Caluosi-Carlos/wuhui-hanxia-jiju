# -*- coding: utf-8 -*-
"""探查 MuMu external_renderer_ipc.dll 的导出函数，并尝试高速截图。"""
import ctypes
import os
import struct
import sys
import time
import numpy as np

# MuMu 安装目录可通过环境变量 MUMU_HOME / MUMU_RENDER_DLL 覆盖
MUMU_HOME = os.environ.get("MUMU_HOME", r"F:\mumu\MuMuPlayer")
DLL = os.environ.get("MUMU_RENDER_DLL", os.path.join(
    MUMU_HOME, r"nx_device\15.0\shell\sdk\external_renderer_ipc.dll"))


def list_exports(path):
    b = open(path, "rb").read()
    e = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, e + 6)[0]
    optsz = struct.unpack_from("<H", b, e + 20)[0]
    opt = e + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    ddir = opt + (112 if magic == 0x20B else 96)
    exp_rva, exp_sz = struct.unpack_from("<II", b, ddir)
    sec = opt + optsz

    def r2o(rva):
        for i in range(nsec):
            o = sec + i * 40
            vs = struct.unpack_from("<I", b, o + 8)[0]
            va = struct.unpack_from("<I", b, o + 12)[0]
            rs = struct.unpack_from("<I", b, o + 16)[0]
            raw = struct.unpack_from("<I", b, o + 20)[0]
            if va <= rva < va + max(vs, rs) and rva - va < rs:
                return rva - va + raw
        return None

    o = r2o(exp_rva)
    nfun, nnames = struct.unpack_from("<II", b, o + 20)
    addr_names = r2o(struct.unpack_from("<I", b, o + 32)[0])
    names = []
    for i in range(nnames):
        rva = struct.unpack_from("<I", b, addr_names + i * 4)[0]
        oo = r2o(rva)
        end = b.index(b"\0", oo)
        names.append(b[oo:end].decode())
    return names


class MumuExt:
    """MuMu 自带 external_renderer_ipc.dll 的无损截图/触控封装（MAA EmulatorExtras 同款）。"""

    CAND_PATHS = [
        os.path.join(MUMU_HOME, "nx_device", "15.0"),
        os.path.join(MUMU_HOME, "nx_device"),
        os.path.join(MUMU_HOME, "nx_main"),
        MUMU_HOME,
    ]
    PKG = b"com.syyx.whrhx"

    def __init__(self, path=None, index=0):
        self.dll = ctypes.WinDLL(DLL)
        self.handle = 0
        self.display_id = 0
        paths = [path] if path else self.CAND_PATHS
        for p in paths:
            h = self.dll.nemu_connect(ctypes.c_wchar_p(p), ctypes.c_int(index))
            if h > 0:
                self.handle = h
                self.path = p
                break
        if not self.handle:
            raise RuntimeError("nemu_connect failed")
        self.display_id = self.dll.nemu_get_display_id(self.handle, self.PKG, 0)
        if self.display_id < 0:
            raise RuntimeError("nemu_get_display_id failed: %s" % self.display_id)

    def capture(self):
        w = ctypes.c_int(0)
        h = ctypes.c_int(0)
        r = self.dll.nemu_capture_display(self.handle, self.display_id, 0, ctypes.byref(w), ctypes.byref(h), None)
        if r != 0 or w.value <= 0 or h.value <= 0:
            raise RuntimeError("capture probe failed r=%s %sx%s" % (r, w.value, h.value))
        size = w.value * h.value * 4
        buf = (ctypes.c_ubyte * size)()
        r = self.dll.nemu_capture_display(self.handle, self.display_id, size, ctypes.byref(w), ctypes.byref(h), buf)
        if r != 0:
            raise RuntimeError("capture failed r=%s" % r)
        arr = np.frombuffer(bytes(buf), dtype=np.uint8).reshape(h.value, w.value, 4)
        # 实测 MuMu 15 的像素按 GL 习惯从底行往上传，上下翻转即可还原；通道取前 3 个（RGB）
        return np.ascontiguousarray(arr[::-1, :, :3])

    def tap(self, x, y):
        r1 = self.dll.nemu_input_event_touch_down(self.handle, self.display_id, int(x), int(y))
        r2 = self.dll.nemu_input_event_touch_up(self.handle, self.display_id)
        return r1, r2

    def close(self):
        try:
            if self.handle:
                self.dll.nemu_disconnect(self.handle)
        finally:
            self.handle = 0


if __name__ == "__main__":
    names = list_exports(DLL)
    print("EXPORTS:", names)
    m = MumuExt()
    print("connected:", m.path, "handle", m.handle, "display", m.display_id)
    for i in range(5):
        t = time.time()
        img = m.capture()
        print("capture %.3fs" % (time.time() - t), img.shape, "mean", round(float(img.mean()), 1))
        time.sleep(0.2)
