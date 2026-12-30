# -*- coding: utf-8 -*-
import sys, time
from rapidocr_onnxruntime import RapidOCR

ocr = RapidOCR()
for path in sys.argv[1:]:
    t0 = time.time()
    res, _ = ocr(path)
    print("=== ", path, " cost %.2fs" % (time.time() - t0))
    if res:
        for box, text, score in res:
            xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
            print("  [%4d,%4d,%4d,%4d] %.2f %s" % (min(xs), min(ys), max(xs), max(ys), float(score), text))