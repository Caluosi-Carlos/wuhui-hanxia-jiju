# -*- coding: utf-8 -*-
"""无悔华夏 唐诗集句：韵脚与平仄工具。

韵表来自《集句系统押韵逐字表 v2.0（小李杜版本）》（474句版本）。
表内没有的收尾字用 pypinyin 按中华新韵十四韵规则兜底。
"""
from pypinyin import pinyin, Style

GROUP_NAMES = {
    1: ("一麻", ["a", "ia", "ua"]),
    2: ("二波", ["o", "e", "uo"]),
    3: ("三皆", ["ie", "üe"]),
    4: ("四开", ["ai", "uai"]),
    5: ("五微", ["ei", "ui"]),
    6: ("六豪", ["ao", "iao"]),
    7: ("七尤", ["ou", "iu"]),
    8: ("八寒", ["an", "ian", "uan", "üan"]),
    9: ("九文", ["en", "in", "un", "ün"]),
    10: ("十唐", ["ang", "iang", "uang"]),
    11: ("十一庚", ["eng", "ing", "ong", "iong"]),
    12: ("十二齐", ["i", "er", "ü"]),
    13: ("十三支", ["-i(zhi/chi/shi/ri/zi/ci/si)"]),
    14: ("十四姑", ["u"]),
}

# 逐字表 v2.0 原表字符（数量列是“诗句数”，不是字数）
GROUP_CHARS = {
    1: "下家斜沙涯花",
    2: "国多奢娥得折歌波涩热罗者脉脱色落著阁",
    3: "别咽接斜月灭绝雪",
    4: "台哀开徊来海白采钗",
    5: "催回妃归微晖杯水灰眉苇薇飞黑",
    6: "乔了倒刀啸宵小少描晓朝毛毫烧照笑老腰钓道雕高髻鸟箫",
    7: "休候头寿州幽悠愁收旗楼求洲流留秋肉舟钩",
    8: "全兰关圆天娟安宽山川干年弦悬旋晏晚残泉暖烟然盘眼竿簪翻船见言还钱闲面颜鹃",
    9: "临云亲人今侵君吟寻心恩振新昏春啸林森津深淳琴神臣襟身辰邻金闻音魂",
    10: "乡光响央房杨狂王窗肠赏郎长阳霜香鸯黄",
    11: "东中京公凝名听城声平弓征情惊憎成扃明晴松桐梦横浪生蓬红胧荣莺萤蓬轻通醒重钟风鸣",
    12: "低儿去啼堤居急曲期梯泥渠碧移稀虚衣西语起蹄迷里雨馀",
    13: "丝子师思时枝此死知识试迟",
    14: "初吴图壶处夫如庐无浮炉珠舞苦赋顾骨",
}

# 诗句数量（逐字表“数量”列）
GROUP_LINE_COUNTS = {1: 15, 2: 20, 3: 9, 4: 25, 5: 24, 6: 29, 7: 42, 8: 61,
                     9: 65, 10: 27, 11: 74, 12: 36, 13: 23, 14: 20}

CHAR_TO_GROUPS = {}
for _g, _chars in GROUP_CHARS.items():
    for _c in _chars:
        CHAR_TO_GROUPS.setdefault(_c, set()).add(_g)


def _final_to_group(final: str, initial: str) -> int:
    f = final
    if f in ("a", "ia", "ua"):
        return 1
    if f in ("o", "e", "uo"):
        return 2
    if f in ("ie", "ve", "ue"):
        return 3
    if f in ("ai", "uai"):
        return 4
    if f in ("ei", "uei", "ui"):
        return 5
    if f in ("ao", "iao"):
        return 6
    if f in ("ou", "iou", "iu"):
        return 7
    if f in ("an", "ian", "uan", "van"):
        return 8
    if f in ("en", "in", "uen", "un", "vn"):
        return 9
    if f in ("ang", "iang", "uang"):
        return 10
    if f in ("eng", "ing", "ong", "iong"):
        return 11
    if f == "er":
        return 12
    if f == "i":
        if initial in ("z", "c", "s", "zh", "ch", "sh", "r"):
            return 13
        return 12
    if f in ("v", "u"):
        # strict=True 时 ü 写作 v；u 为十四姑
        return 12 if f == "v" else 14
    return 0


from functools import lru_cache

@lru_cache(maxsize=4096)
def pinyin_info(ch: str):
    """返回 (声母, 韵母(strict), 声调1-4)。取首读音。"""
    try:
        f = pinyin(ch, style=Style.FINALS, strict=True)[0][0]
        i = pinyin(ch, style=Style.INITIALS, strict=False)[0][0]
        t = pinyin(ch, style=Style.TONE3, strict=False)[0][0]
        tone = 0
        for c in reversed(t):
            if c.isdigit():
                tone = int(c)
                break
        return i, f, tone
    except Exception:
        return "", "", 0


def rhyme_groups_of_char(ch: str):
    """返回该字可能的韵部列表（逐字表优先，拼音兜底）。"""
    gs = CHAR_TO_GROUPS.get(ch)
    if gs:
        gs = set(gs)
        if len(gs) > 1:
            # 多韵部字（如 斜）：用拼音归到唯一一个；确认不了就保留全部
            i, f, t = pinyin_info(ch)
            pg = _final_to_group(f, i)
            if pg in gs:
                return [pg]
        return sorted(gs)
    i, f, t = pinyin_info(ch)
    pg = _final_to_group(f, i)
    return [pg] if pg else []


def tone_of(ch: str):
    """平/仄（1、2声为平，3、4声为仄）。"""
    i, f, t = pinyin_info(ch)
    if t in (1, 2):
        return "平"
    if t in (3, 4):
        return "仄"
    return "?"


def split_couplet(text: str):
    """把 OCR 出来的一联拆成 (出句, 对句)。覆盖 5+5 / 7+7 及少量 7+8 等杂言。"""
    t = "".join(ch for ch in text if "\u4e00" <= ch <= "\u9fff")
    n = len(t)
    if n == 10:
        return t[:5], t[5:]
    if n == 14:
        return t[:7], t[7:]
    if n == 15:  # 如 安得广厦千万间 / 大庇天下寒士俱欢颜
        return t[:7], t[7:]
    if n == 16:
        return t[:8], t[8:]
    if n == 12:
        return t[:6], t[6:]
    if n == 11:
        return t[:5], t[5:]
    if n == 13:
        return t[:6], t[6:]
    if n % 2 == 0 and n >= 8:
        return t[: n // 2], t[n // 2:]
    return t, ""


TYPE_OVERRIDES = {}

# 实测拟合：游戏把一联按“出句第2字平仄 + 对句第2字平仄”分成 4 种型，型不同=相粘，型相同=不粘。
# 27 次观测里 4-class 规则对 26 次，优于“平仄且对句仄→1类”的 2-class 规则(23/27)。
CODE2NAME = {1: "仄仄", 2: "仄平", 3: "平仄", 4: "平平"}


def couplet_type(text: str) -> int:
    if text in TYPE_OVERRIDES:
        return TYPE_OVERRIDES[text]
    a, b = split_couplet(text)
    if len(a) < 2 or len(b) < 2:
        return 0
    pa = tone_of(a[1])
    pb = tone_of(b[1])
    if pa == "?" or pb == "?":
        return 0
    return (1 if pa == "平" else 0) * 2 + (1 if pb == "平" else 0) + 1


def couplet_rhyme_groups(text: str):
    a, b = split_couplet(text)
    if not b:
        return []
    return rhyme_groups_of_char(b[-1])


def valid_len(n):
    return 10 <= n <= 16


def _final_of(ch):
    i, f, t = pinyin_info(ch)
    return f, i


# 中华新韵十四韵 + “无奖惩(转韵)组”表，来源：TapTap 索性自挂东南枝《唐诗集句~100%押韵，相粘，无消耗转韵保姆级教学》
# 结构：pypinyin(strict=True) 韵母 -> (押韵组编号 1-14, 可无奖惩转韵的组号集合)
FINAL_TABLE = {
    "a": (1, {3}), "ia": (1, {3}), "ua": (1, {3}),
    "o": (2, {8}), "uo": (2, {8}),
    "e": (2, {3, 7}),
    "ie": (3, {3}), "ve": (3, {3, 12}),
    "ai": (4, {2}), "uai": (4, {2}),
    "ei": (5, {1, 2}), "uei": (5, {1, 2}),
    "ao": (6, {3}), "iao": (6, {3}),
    "ou": (7, {8}), "iou": (7, set()),
    "an": (8, {6, 9}), "ian": (8, {6, 10}), "uan": (8, {6, 11}), "van": (8, {6, 12}),
    "en": (9, {6, 9}), "in": (9, {6, 7, 10}), "uen": (9, {6, 12}), "vn": (9, {6, 12}),
    "ang": (10, {3, 10}), "iang": (10, {3, 10}), "uang": (10, {3, 11}),
    "eng": (11, {9}), "ong": (11, {9}), "iong": (11, {9}), "ueng": (11, {9}),
    "ing": (11, {7, 10}),
    "er": (12, {7}), "v": (12, {5, 12}),
    "u": (14, {5, 8}),
}


# 多音字纠偏：pypinyin 取首读音，诗句里作韵脚时读法不同（实测 还：人未还 huán 被读成 hái，导致误判押韵→实际出韵）
CHAR_FINAL_OVERRIDE = {
    "还": "uan",  # huán，八寒（uan，转韵组 6/11）
    "了": "iao",  # liǎo，六豪
    "咽": "ie",   # yè 呜咽，三皆
    "脉": "o",    # mò 脉脉，二波
    "著": "uo",   # zhuó，二波
}


@lru_cache(maxsize=4096)
def hetero_finals(ch: str):
    """多音字的所有可能韵母(strict)：如 还 -> ('ai','an')。"""
    try:
        return tuple(dict.fromkeys(pinyin(ch, style=Style.FINALS, strict=True, heteronym=True)[0]))
    except Exception:
        return ()


def final_classes(ch: str):
    """返回 (押韵组, 转韵组集合, 韵母key)。十三支(整体认读-i)单独处理。"""
    if ch in CHAR_FINAL_OVERRIDE:
        f = CHAR_FINAL_OVERRIDE[ch]
        g, nums = FINAL_TABLE.get(f, (0, set()))
        return g, set(nums), f
    i, f, t = pinyin_info(ch)
    if f == "i" and i in ("z", "c", "s", "zh", "ch", "sh", "r"):
        g0, nums0, f0 = 13, {1, 7}, "i_zhi"
    elif f in FINAL_TABLE:
        g0, nums0 = FINAL_TABLE[f][0], set(FINAL_TABLE[f][1])
        f0 = f
    else:
        g0, nums0, f0 = _final_to_group(f, i), set(), f
    # 多音字兜底：默认读音的韵部和逐字表（474 句原表）冲突时，试其它读音，取落在表内韵部的那个
    gs = CHAR_TO_GROUPS.get(ch)
    if gs and g0 not in gs:
        for f2 in hetero_finals(ch):
            if f2 == f:
                continue
            if f2 in FINAL_TABLE:
                g2, nums2 = FINAL_TABLE[f2][0], set(FINAL_TABLE[f2][1])
            elif f2 == "i" and i in ("z", "c", "s", "zh", "ch", "sh", "r"):
                g2, nums2 = 13, {1, 7}
            else:
                g2, nums2 = _final_to_group(f2, i), set()
            if g2 in gs:
                return g2, nums2, f2
    return g0, nums0, f0


NEAR_OVERRIDE = set()   # 实测纠正：{(finalA, finalB)} 视为转韵
BLOCK_OVERRIDE = set()  # 实测纠正：共享无奖惩组但实际出韵的韵母对


def rhyme_relation(prev_text, cand_text):
    """判定 候选对上一联 的押韵关系：押韵 / 转韵(不出韵) / 出韵 / 未知。"""
    a, b = split_couplet(prev_text or "")
    c, d = split_couplet(cand_text or "")
    if not b or not d:
        return {"rel": "未知", "prev_group": 0, "cand_group": 0, "shared": []}
    pg, pnums, pf = final_classes(b[-1])
    cg, cnums, cf = final_classes(d[-1])
    shared = sorted(pnums & cnums)
    if pg == cg and pg != 0:
        rel = "押韵"
    elif shared:
        rel = "转韵"
    else:
        rel = "出韵"
    if rel == "转韵" and frozenset((pf, cf)) in BLOCK_OVERRIDE:
        rel = "出韵"
        shared = []
    if rel == "出韵" and frozenset((pf, cf)) in NEAR_OVERRIDE and pf != cf:
        rel = "转韵"
        shared = ["实测"]
    return {"rel": rel, "prev_group": pg, "cand_group": cg, "shared": shared,
            "prev_final": pf, "cand_final": cf}


def is_near_rhyme(prev_text, cand_text):
    return rhyme_relation(prev_text, cand_text)["rel"] == "转韵"


# ---------- 韵部“可达面”评分：从某个韵脚出发，押韵+转韵能覆盖多少句 ----------
FINAL_NUMS = {k: v[1] for k, v in FINAL_TABLE.items()}
FINAL_NUMS["i_zhi"] = {1, 7}


def _build_final_weights():
    """按逐字表里各韵部字数的构成，把诗句数摊到各个韵母(finish key)上。"""
    cnt = {}
    for g, chars in GROUP_CHARS.items():
        for ch in chars:
            try:
                fk = final_classes(ch)[2]
            except Exception:
                continue
            cnt[(g, fk)] = cnt.get((g, fk), 0) + 1
    tot = {}
    for (g, fk), c in cnt.items():
        tot[g] = tot.get(g, 0) + c
    w = {}
    for (g, fk), c in cnt.items():
        w[fk] = w.get(fk, 0.0) + GROUP_LINE_COUNTS.get(g, 0) * c / max(tot[g], 1)
    return w


FINAL_WEIGHTS = _build_final_weights()
_REACH = {}


def reach_of_final(fk: str) -> float:
    if fk in _REACH:
        return _REACH[fk]
    nums = FINAL_NUMS.get(fk, set())
    r = FINAL_WEIGHTS.get(fk, 0.0)
    for f2, nums2 in FINAL_NUMS.items():
        if f2 != fk and (nums & nums2):
            r += FINAL_WEIGHTS.get(f2, 0.0)
    _REACH[fk] = round(r, 1)
    return _REACH[fk]


def reach_of_char(ch: str) -> float:
    try:
        return reach_of_final(final_classes(ch)[2])
    except Exception:
        return 0.0


def edit_distance(a, b):
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if abs(la - lb) > 3:
        return 99
    dp = list(range(lb + 1))
    for i in range(1, la + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, lb + 1):
            cur = dp[j]
            cost = 0 if a[i - 1] == b[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = cur
    return dp[lb]


if __name__ == "__main__":
    for s in ["举头望明月荡胸生曾云", "曾经沧海难为水除却巫山不是云",
              "野旷天低树江清月近人", "青山横北郭白水绕东城",
              "一尺深红胜曲尘天生旧物不如新", "海上生明月天涯共此时",
              "昔人已乘黄鹤去此地空余黄鹤楼"]:
        a, b = split_couplet(s)
        print(s, "|", b[-1], rhyme_groups_of_char(b[-1]), "type", couplet_type(s))