# -*- coding: utf-8 -*-
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import rhyme_data as rd

OBS = os.path.join(ROOT, "data", "logs", "observations.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
recs = [json.loads(l) for l in open(OBS, encoding="utf-8") if l.strip()]
picks, last = [], None
for r in recs:
    if r.get("type") == "result":
        picks.append((last, r.get("chosen"), r.get("res", {}).get("reward_raw", "")))
        last = r.get("chosen")


def sig(text):
    a, b = rd.split_couplet(text)
    if len(a) < 2 or len(b) < 2:
        return None
    return (rd.tone_of(a[1]), rd.tone_of(b[1]), a[1], b[1])


out = []
rows = []
for prev, cur, raw in picks:
    if not prev or not cur:
        continue
    act = True if "相粘" in raw else (False if "不粘" in raw else None)
    if act is None:
        continue
    sp, sc = sig(prev), sig(cur)
    if not sp or not sc:
        continue
    rows.append((prev, cur, act, sp, sc))
    out.append("%s(%s%s) -> %s(%s%s) act=%s" % (prev, sp[2], sp[0], cur, sc[2], sc[0], "粘" if act else "不粘"))
open(os.path.join(HERE, "sticky_rows.txt"), "w", encoding="utf-8").write("\n".join(out))
print("rows", len(rows))


def acc(name, fn):
    bad = [r for r in rows if fn(r) != r[2]]
    print("%-28s ok %2d / %d" % (name, len(rows) - len(bad), len(rows)))
    for r in bad:
        print("      MISS %s (%s%s) -> %s (%s%s) act=%s" % (r[0], r[3][2], r[3][0], r[1], r[4][2], r[4][0], r[2]))


acc("4类不等→粘", lambda r: r[3][:2] != r[4][:2])
acc("2类(平仄&对仄)不等→粘", lambda r: (r[3][0] == "平" and r[3][1] == "仄") != (r[4][0] == "平" and r[4][1] == "仄"))
acc("出句2不等→粘", lambda r: r[3][0] != r[4][0])
acc("对句2不等→粘", lambda r: r[3][1] != r[4][1])
acc("前对句2=后出句2→粘", lambda r: r[3][1] == r[4][0])
acc("前出句2=后对句2→粘", lambda r: r[3][0] == r[4][1])
acc("出对相反性不等→粘", lambda r: (r[3][0] != r[3][1]) != (r[4][0] != r[4][1]))
