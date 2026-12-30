# -*- coding: utf-8 -*-
import os, re, collections

logp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "data", "logs", "bot.log")
sessions = []
cur = None
for ln in open(logp, encoding='utf-8', errors='ignore'):
    if '点击集句后画面状态' in ln or '重进成功' in ln or '当前画面状态: MAIN' in ln:
        cur = {'start': ln[:21], 'draws': [], 'blocked': False, 'step5': False}
        sessions.append(cur)
    if cur is None:
        continue
    m = re.search(r"上一联: (.+?) \| 候选: \[(.*?)\] \| 更换区: (.*)", ln)
    if m:
        cards = [x for x in re.findall(r"'([^']*)'", m.group(2)) if x]
        prev = m.group(1)
        cur['draws'].append((cards, m.group(3)))
    if '更换无效' in ln:
        cur['blocked'] = True

print('total sessions', len(sessions))
for s in sessions[-8:]:
    draws = s['draws']
    allc = [c for d in draws for c in d[0]]
    uniq = set(allc)
    print(s['start'], 'draws', len(draws), 'slots', len(allc), 'uniq', len(uniq), 'blocked', s['blocked'], 'prev', draws[0][0] if draws else '')
    for d in draws:
        print('   ', d[1][:28], '|', len(d[0]), d[0])
