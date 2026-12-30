# -*- coding: utf-8 -*-
"""MuMu 模拟器 adb 控制封装。"""
import os
import struct
import subprocess
import time
import cv2
import numpy as np

# MuMu 安装目录可通过环境变量 MUMU_HOME / MUMU_ADB 覆盖
MUMU_HOME = os.environ.get("MUMU_HOME", r"F:\mumu\MuMuPlayer")
ADB = os.environ.get("MUMU_ADB", os.path.join(MUMU_HOME, r"nx_device\15.0\shell\adb.exe"))
SERIAL = os.environ.get("MUMU_SERIAL", "127.0.0.1:5555")


def _run(args, timeout=20):
    return subprocess.run([ADB, "-s", SERIAL] + args, capture_output=True, timeout=timeout)


_MUMU = {"ext": None, "tried": False}
USE_MUMU_TOUCH = True  # 已验证：MuMu 原生输入接口点击准确且几乎零耗时


def _mumu():
    """惰性连接 MuMu 自带 external_renderer_ipc（MAA 截图增强同款）。"""
    if not _MUMU["tried"]:
        _MUMU["tried"] = True
        try:
            import mumu_ext
            _MUMU["ext"] = mumu_ext.MumuExt()
        except Exception:
            _MUMU["ext"] = None
    return _MUMU["ext"]


def tap(x, y):
    if USE_MUMU_TOUCH:
        ext = _mumu()
        if ext is not None:
            try:
                ext.tap(x, y)
                return
            except Exception:
                pass
    _run(["shell", "input", "tap", str(int(x)), str(int(y))])


def swipe(x1, y1, x2, y2, ms=350):
    _run(["shell", "input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(int(ms))])


def screenshot():
    """返回 BGR ndarray (1280x720)。优先 MuMu 自带渲染接口（~0.01s），其次 raw screencap，最后 PNG。"""
    ext = _mumu()
    if ext is not None:
        try:
            rgb = ext.capture()
            if rgb.shape[:2] == (720, 1280):
                return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except Exception:
            pass
    try:
        p = _run(["exec-out", "screencap"], timeout=30)
        w, h, fmt, cs = struct.unpack("<IIII", p.stdout[:16])
        if len(p.stdout) == 16 + w * h * 4:
            arr = np.frombuffer(p.stdout, dtype=np.uint8, offset=16).reshape(h, w, 4)
            return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
    except Exception:
        pass
    p = _run(["exec-out", "screencap", "-p"], timeout=30)
    data = np.frombuffer(p.stdout, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("screencap failed, bytes=%d" % len(p.stdout))
    return img


def save_png(img, path):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    cv2.imencode(".png", img)[1].tofile(path)


if __name__ == "__main__":
    t0 = time.time()
    im = screenshot()
    print("ok", im.shape, "%.2fs" % (time.time() - t0))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    save_png(im, os.path.join(root, "screenshots", "adb_test.png"))