# -*- coding: utf-8 -*-
"""从 bot.log 回放每次 pick 的 (预测关系, 实际关系, 韵母对)，统计转韵/出韵各韵母对的经验结果。"""
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import rhyme_data as rd

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "logs", "bot.log")

# 1) 回放日志
prev = None
decision = None
events = []
with open(LOG, encoding="utf-8") as f:
    for line in f:
        m = re.search(r"上一联: (\S+) \|", line)
        if m:
            prev = m.group(1)
            decision = None
            continue
        m = re.search(r"决策: pick \((.*?)\)", line)
        if m:
            decision = m.group(1)
            continue
        m = re.search(r"结果: (\S+) \| (.*?) \| 效果", line)
        if m and prev:
            chosen, reward = m.group(1), m.group(2)
            if "押韵" in reward and ("+7" in reward or "灵犀+7" in reward.replace("：", "")):
                actual = "押韵"
            elif "出韵" in reward:
                actual = "出韵"
            else:
                actual = "转韵"
            events.append((prev, chosen, decision or "", actual))
            prev = chosen
            decision = None

print("events:", len(events))

for tag, clear in (("原始表(no overrides)", True), ("当前含学习", False)):
    near_ok = defaultdict(int)
    near_bad = defaultdict(int)
    out_near = defaultdict(int)   # 预测出韵但实际转韵
    out_bad = defaultdict(int)
    for p, c, dec, actual in events:
        if clear:
            save_n = set(rd.NEAR_OVERRIDE); save_b = set(rd.BLOCK_OVERRIDE)
            rd.NEAR_OVERRIDE = set(); rd.BLOCK_OVERRIDE = set()
        info = rd.rhyme_relation(p, c)
        if clear:
            rd.NEAR_OVERRIDE = save_n; rd.BLOCK_OVERRIDE = save_b
        pred = info["rel"]
        if not info.get("prev_final"):
            continue
        pair = tuple(sorted((info["prev_final"], info["cand_final"])))
        if pred == "转韵":
            if actual == "转韵":
                near_ok[pair] += 1
            elif actual == "出韵":
                near_bad[pair] += 1
        elif pred == "出韵":
            if actual == "转韵":
                out_near[pair] += 1
            elif actual == "出韵":
                out_bad[pair] += 1
    print("==", tag)
    print(" 转韵→转韵 OK:", dict(near_ok))
    print(" 转韵→出韵 BAD:", dict(near_bad))
    print(" 出韵→转韵 LEARN:", dict(out_near))
    print(" 出韵→出韵:", dict(out_bad))
