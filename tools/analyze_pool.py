# -*- coding: utf-8 -*-
import json, os, re, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
base = os.path.join(ROOT, "data")
db = json.load(open(os.path.join(base, 'poems_db.json'), encoding='utf-8'))
lines = db['lines']
collected = [k for k, v in lines.items() if v.get('collected') or v.get('count', 0) > 0 or v.get('picked')]
print('db lines', len(lines), 'collected-ish', len(collected))
k = list(lines)[0]
print('sample entry keys:', list(lines[k].keys()))
print('sample entry:', lines[k])

cands = collections.Counter()
prevs = set()
results = set()
for ln in open(os.path.join(base, 'logs', 'bot.log'), encoding='utf-8', errors='ignore'):
    m = re.search(r"候选: \[(.*?)\] \| 更换区", ln)
    if m:
        for x in re.findall(r"'([^']*)'", m.group(1)):
            if len(x) >= 8:
                cands[x] += 1
    m2 = re.search(r"上一联: (.+?) \| 候选", ln)
    if m2:
        prevs.add(m2.group(1))
    m3 = re.search(r"结果: (.+?) \|", ln)
    if m3:
        results.add(m3.group(1))
print('unique cands in log', len(cands), 'unique prev', len(prevs), 'union', len(set(cands) | prevs), 'results', len(results))
print('top seen:', cands.most_common(5))
