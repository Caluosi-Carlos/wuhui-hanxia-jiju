# -*- coding: utf-8 -*-
"""无悔华夏 唐诗集句 自动脚本。

用法：
  python 唐诗集句.py inspect          # 只看当前画面并解析
  python 唐诗集句.py step             # 执行一次完整集句（必要时自动点 集句/更换/确定）
  python 唐诗集句.py run --steps 10   # 连续自动集句 N 次
  python 唐诗集句.py                  # 直接运行默认 run：不设轮数上限，直到灵犀不足/触发保护
"""
import argparse
import datetime
import json
import os
import re
import sys
import time

import cv2
import numpy as np
from rapidocr_onnxruntime import RapidOCR

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB_DIR = os.path.join(ROOT, "data")
SHOT_DIR = os.path.join(ROOT, "screenshots")
LOG_DIR = os.path.join(DB_DIR, "logs")
DB_PATH = os.path.join(DB_DIR, "poems_db.json")
LOG_PATH = os.path.join(LOG_DIR, "observations.jsonl")
BOT_LOG = os.path.join(LOG_DIR, "bot.log")

sys.path.insert(0, HERE)
import adb_ctl  # noqa: E402
import rhyme_data as rd  # noqa: E402
import export_db as edb  # noqa: E402


def _cpu_threads():
    """OCR 的 CPU 线程上限，避免 ONNX Runtime 默认吃满所有核心。"""
    raw = os.environ.get("OCR_CPU_THREADS", "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    logical = os.cpu_count() or 1
    if logical <= 2:
        return 1
    if logical <= 4:
        return 2
    if logical <= 12:
        return 3
    return 4


def create_ocr():
    """优先用 DirectML 把 OCR 推理放到显卡；不可用时回退到限线程 CPU。

    OCR_DEVICE=auto（默认）| dml / gpu | cpu
    """
    mode = os.environ.get("OCR_DEVICE", "auto").strip().lower()
    threads = _cpu_threads()
    kwargs = {"intra_op_num_threads": threads, "inter_op_num_threads": 1}
    if mode not in ("cpu", "off", "0") and sys.platform == "win32":
        try:
            import onnxruntime as ort
            if "DmlExecutionProvider" in ort.get_available_providers():
                ocr = RapidOCR(det_use_dml=True, rec_use_dml=True, cls_use_dml=False, **kwargs)
                det_ep = ocr.text_det.infer.session.get_providers()
                rec_ep = ocr.text_rec.session.session.get_providers()
                if det_ep and rec_ep and det_ep[0] == "DmlExecutionProvider" and rec_ep[0] == "DmlExecutionProvider":
                    print("[OCR] 使用 DirectML 显卡推理（CPU 线程上限 %d）" % threads)
                    return ocr, "DirectML"
                print("[OCR] DirectML 未生效（det=%s, rec=%s），回退 CPU" % (det_ep, rec_ep))
            else:
                print("[OCR] 未安装 onnxruntime-directml，使用 CPU；执行 pip install onnxruntime-directml 可启用显卡加速")
        except Exception as exc:
            print("[OCR] DirectML 初始化失败，回退 CPU：%s" % exc)
    elif mode in ("dml", "gpu"):
        print("[OCR] DirectML 仅支持 Windows，回退 CPU")
    print("[OCR] 使用 CPU 推理（线程上限 %d）" % threads)
    return RapidOCR(det_use_dml=False, rec_use_dml=False, cls_use_dml=False, **kwargs), "CPU"


# 限制 OpenCV 内部线程，避免和 OCR 抢 CPU
cv2.setNumThreads(max(1, int(os.environ.get("CV2_THREADS", "1"))))
OCR, OCR_BACKEND = create_ocr()

ATTR_NAMES = ["发展年数", "发展时间", "战斗力", "灵犀", "诗意", "民心", "腐化", "威望", "军心"]

# 已知诗人（来自《诗人灵感、效果表》），用于纠正 OCR 错别字
POETS = ["白居易", "崔颢", "李白", "杜甫", "王维", "鱼玄机", "王昌龄", "李贺", "元稹", "王翰",
         "王绩", "张继", "上官婉儿", "岑参", "许浑", "王勃", "温庭筠", "孟郊", "李益", "骆宾王",
         "王湾", "韦应物", "王之涣", "孟浩然", "胡令能", "李绅", "张志和", "刘长卿", "高适",
         "李峤", "陈子昂", "贾岛", "贺知章", "张若虚", "常建", "李商隐", "杜牧",
         "韦庄", "刘禹锡", "柳宗元", "韩愈", "李煜", "崔护", "张祜", "杜荀鹤", "张九龄",
         "张籍", "王建", "李颀", "沈佺期", "宋之问", "张说", "刘方平", "崔国辅"]

# 集句诗句的常见长度：8(咏鹅短句)、10(5+5)、14(7+7)、15(7+8)；其余长度优先裁剪复核
PREFERRED_LENS = (8, 10, 14, 15)


def line_ok(text):
    """整句是否像一条合法诗句：10~16 字，或已知的 8 字短句（如“鹅鹅鹅曲项向天歌”）。"""
    if rd.valid_len(len(text)):
        return True
    return len(text) == 8 and all("\u4e00" <= ch <= "\u9fff" for ch in text)


def snap_poet(name):
    if not name:
        return name
    if name in POETS:
        return name
    best, bd = name, 99
    for p in POETS:
        d = rd.edit_distance(name, p)
        if d < bd:
            best, bd = p, d
    return best if bd <= 2 else name

# 效果类别（来自《诗句属性种类表》）
CATEGORY_EFFECTS = {
    1: {"诗意": 10, "威望": 5},
    2: {"诗意": 10, "民心": 5, "灵犀": 2},
    3: {"诗意": 10, "民心": 4, "腐化": -4},
    4: {"诗意": 10, "腐化": -4, "威望": 3},
    5: {"诗意": 10, "军心": 2, "战斗力": 2},
    6: {"诗意": 10, "军心": -4, "发展年数": 1},
    7: {"诗意": 10, "民心": -12, "战斗力": 10},
    8: {"诗意": 10, "民心": -6, "发展年数": 1},
    9: {"诗意": 20, "腐化": 10, "灵犀": 5},
}

ROW_CY = [260, 374, 487]
TAP_CARD_X = 640
TAP_JJ = (1185, 610)       # 主界面 集句
TAP_REROLL = (1200, 612)   # 选择界面 更换
TAP_OK = (640, 637)        # 结果界面 确定
TAP_BACK = (67, 55)        # 选择界面 左上角返回
TAP_CONFIRM_OK = (663, 583)  # “放弃集句”确认弹窗 确定
NO_LINES_MARKERS = ("剩余诗句不足", "没有多余", "无法集句")
DEFAULT_SMALL_GROUP_MAX = 5  # 某韵组剩余未收集 <= 该值视为小诗句组，优先清掉
CONSERVATIVE_COST = 7        # 集句消耗 >= 该值时进入保守模式
CONSERVATIVE_LINGXI = 40     # 当前灵犀 <= 该值时进入保守模式


def conservative_mode(cost, lingxi):
    """消耗涨到 7 或灵犀降到 40 及以下：优先押韵，无押韵时低灵犀也继续刷新寻找，最后转大韵不停手。"""
    return int(cost or 0) >= CONSERVATIVE_COST or int(lingxi or 0) <= CONSERVATIVE_LINGXI


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    line = "[%s] %s" % (now_str(), msg)
    print(line)
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(BOT_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def ocr_items(img):
    """对 BGR ndarray 做 OCR，返回统一结构的 items。"""
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    # 游戏文字永远是正向横排，关掉方向分类（angle cls），实测每次全屏 OCR 省约 0.4s
    res, _ = OCR(rgb, use_cls=False)
    items = []
    if not res:
        return items
    for box, text, score in res:
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        items.append({
            "x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys),
            "cx": (min(xs) + max(xs)) / 2, "cy": (min(ys) + max(ys)) / 2,
            "text": str(text).replace(" ", ""), "raw": str(text), "score": float(score),
        })
    items.sort(key=lambda d: (round(d["cy"] / 12), d["cx"]))
    return items


def ocr_region(img, box, scale=2.0):
    """放大裁剪区后 OCR，返回 (text, items)。box=(x0,y0,x1,y1)。"""
    x0, y0, x1, y1 = box
    crop = img[y0:y1, x0:x1]
    if scale != 1.0:
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    items = ocr_items(crop)
    txt = "".join(i["text"] for i in items)
    return txt, items


def extract_cn(s):
    return "".join(ch for ch in s if "\u4e00" <= ch <= "\u9fff")


def has_no_lines(items):
    """画面是否提示没有多余诗句（剩余诗句不足，无法集句）。"""
    joined = "|".join(i.get("text", "") for i in items)
    return any(k in joined for k in NO_LINES_MARKERS)


def classify(items):
    texts = [i["text"] for i in items]
    joined = "|".join(texts)
    if any("放弃集句" in t or "确认放弃" in t for t in texts):
        return "ABANDON"
    if any("确定" in t for t in texts) and (
            any(k in joined for k in ["押韵", "相粘", "不粘", "诗句效果", "全新诗句"])):
        return "RESULT"
    if any("上一联" in t for t in texts):
        return "SELECT"
    if any("灵犀不足" in t for t in texts):
        return "NO_LINGXI"
    if any("当前为" in t for t in texts) or (any("灵犀-" in t for t in texts) and any("诗意" in t for t in texts)):
        return "MAIN"
    return "UNKNOWN"


def parse_main(items):
    out = {"shiyi": None, "lingxi": None, "cost": None}
    for it in items:
        t = it["text"]
        m = re.search(r"诗意[:：]?\s*(\d+)", t)
        if m:
            out["shiyi"] = int(m.group(1))
        m = re.search(r"当前为[:：]?\s*(\d+)", t)
        if m:
            out["lingxi"] = int(m.group(1))
        m = re.search(r"灵犀[-—]\s*(\d+)", t)
        if m:
            out["cost"] = int(m.group(1))
    return out


def parse_select(items, img):
    out = {"prev": "", "cards": ["", "", ""], "reroll_raw": "", "free_left": None,
           "current_lingxi": None, "cards_ok": True}
    # 上一联
    prev = sorted([i for i in items if 135 <= i["cy"] <= 200 and 400 <= i["cx"] <= 880
                   and "上一联" not in i["text"]], key=lambda d: d["cx"])
    out["prev"] = extract_cn("".join(i["text"] for i in prev))
    out["prev"] = edb.TEXT_FIX.get(out["prev"], out["prev"])
    if not line_ok(out["prev"]):
        txt, _ = ocr_region(img, (420, 135, 880, 202), scale=2.0)
        out["prev_crop"] = txt
        t2 = extract_cn(txt)
        t2 = edb.TEXT_FIX.get(t2, t2)
        if line_ok(t2) and (len(t2) in PREFERRED_LENS or not line_ok(out["prev"])
                            or len(t2) > len(out["prev"])):
            out["prev"] = t2
    # 三张卡片
    for r, cy in enumerate(ROW_CY):
        toks = [i for i in items if abs(i["cy"] - cy) <= 34 and 380 <= i["cx"] <= 940
                and not any(k in i["text"] for k in ["正合", "我意", "合意", "更换"])]
        toks.sort(key=lambda d: d["cx"])
        txt = extract_cn("".join(i["text"] for i in toks))
        if len(txt) not in PREFERRED_LENS:
            txt2, _ = ocr_region(img, (430, cy - 36, 900, cy + 36), scale=2.0)
            t2 = extract_cn(txt2)
            if line_ok(t2) and (len(t2) in PREFERRED_LENS or not line_ok(txt)
                                or len(t2) > len(txt)):
                txt = t2
        out["cards"][r] = edb.TEXT_FIX.get(txt, txt)
    # 更换按钮区域
    rr = [i for i in items if i["cx"] >= 1080 and i["cy"] >= 635]
    out["reroll_raw"] = "|".join(i["text"] for i in rr)
    m = re.search(r"剩余次数[:：]?\s*(\d+)", out["reroll_raw"])
    if m:
        out["free_left"] = int(m.group(1))
    m = re.search(r"当前为[:：]?\s*(\d+)", out["reroll_raw"])
    if m:
        out["current_lingxi"] = int(m.group(1))
    for c in out["cards"]:
        if not line_ok(c):
            out["cards_ok"] = False
    out["prev_ok"] = line_ok(out["prev"])
    return out


def parse_result(items, img):
    out = {"poem": "", "reward_raw": "", "rhyme_ok": None, "sticky_ok": None,
           "effects": {}, "category": None, "new_poet": "", "effects_raw": ""}
    head = sorted([i for i in items if 150 <= i["cy"] <= 248 and 120 <= i["cx"] <= 1160
                   and len(extract_cn(i["text"])) >= 4], key=lambda d: d["cx"])
    out["poem"] = extract_cn("".join(i["text"] for i in head))
    out["poem"] = edb.TEXT_FIX.get(out["poem"], out["poem"])
    rew = sorted([i for i in items if 248 <= i["cy"] <= 305 and 250 <= i["cx"] <= 1030], key=lambda d: d["cx"])
    out["reward_raw"] = "|".join(i["raw"] for i in rew)
    rw = out["reward_raw"].replace(" ", "")
    out["rhyme_ok"] = bool(re.search(r"押韵[:：]?灵犀\+7", rw)) or ("押韵" in rw and "+7" in rw)
    out["sticky_ok"] = bool(re.search(r"相粘[:：]?灵犀\+2", rw)) or ("相粘" in rw and "+2" in rw)
    # 效果
    def parse_effect_tokens(eff_toks):
        eff = {}
        eff_toks = sorted(eff_toks, key=lambda d: d["cx"])
        k = 0
        while k < len(eff_toks):
            t = eff_toks[k]["text"]
            name = None
            for nm in ATTR_NAMES:
                if nm in t:
                    name = "发展年数" if nm == "发展时间" else nm
                    break
            if name:
                val = None
                rest = t.replace(name, "")
                m = re.search(r"([+-]?\d+)", rest)
                if m and rest.strip() not in ("", "+", "-"):
                    val = int(m.group(1))
                elif k + 1 < len(eff_toks):
                    m2 = re.search(r"([+-]?\d+)", eff_toks[k + 1]["text"])
                    if m2:
                        val = int(m2.group(1))
                        k += 1
                if val is not None:
                    eff[name] = val
            k += 1
        return eff

    eff_toks = [i for i in items if 322 <= i["cy"] <= 392 and 90 <= i["cx"] <= 1180]
    out["effects"] = parse_effect_tokens(eff_toks)
    out["effects_raw"] = "|".join("%s@%d" % (i["text"], i["cx"]) for i in sorted(eff_toks, key=lambda d: d["cx"]))
    # 全屏 OCR 漏字时，放大效果条区域重识别
    def cat_of(eff):
        for cat, e in CATEGORY_EFFECTS.items():
            if eff == e:
                return cat
        return None

    out["category"] = cat_of(out["effects"])
    if out["category"] is None or "诗意" not in out["effects"]:
        txt, sub = ocr_region(img, (90, 322, 1190, 394), scale=1.6)
        joined = "".join(i["text"] for i in sorted(sub, key=lambda d: d["cx"]))
        eff3 = {}
        for nm in ATTR_NAMES:
            m = re.search(re.escape(nm) + r"[:：]?\s*([+-]?\d+)", joined)
            if m:
                key = "发展年数" if nm == "发展时间" else nm
                eff3[key] = int(m.group(1))
        if len(eff3) >= len(out["effects"]):
            out["effects"] = eff3
        out["category"] = cat_of(out["effects"])
        out["effects_crop"] = joined
    # 新诗人：结果页左侧出现“激活新诗人效果：”时，裁剪头像区放大识别
    left_txt = "".join(i["text"] for i in items if i["cy"] > 395)
    if "激活" in left_txt or "诗人效果" in left_txt:
        out["has_new_poet"] = True
        cn = ""
        for box, sc in [((240, 405, 420, 540), 3.0), ((60, 400, 430, 545), 2.5)]:
            txt, sub = ocr_region(img, box, scale=sc)
            cn = extract_cn(txt)
            cn = cn.replace("激活新诗人效果", "")
            if cn:
                break
        out["new_poet"] = snap_poet(cn)
    else:
        out["has_new_poet"] = False
    return out


LAST_SNAP = {"snap": None}

# 动画等待时间（秒）：实测可缩短，后面都有“状态不对再补看一次”的兜底
SLEEP_JJ = 0.95     # 点集句后
SLEEP_REROLL = 0.95  # 点更换后
SLEEP_CARD1 = 0.70   # 第一次点卡片（出预览）
SLEEP_CARD2 = 0.85   # 第二次点卡片（确认）
SLEEP_OK = 1.00      # 点确定后
SLEEP_RETRY = 0.60   # 状态没切过来时的补等
SLEEP_BACK = 0.70    # 选择界面点返回后
SLEEP_CONFIRM = 1.10  # 确认放弃集句后


def observe_retry(pred_state, retry=1):
    """截图+OCR 一次；若状态不对，补等再试。"""
    snap = observe()
    for _ in range(retry):
        if snap["state"] == pred_state:
            break
        log("画面未到 %s（当前 %s），补等 %.1fs 再看" % (pred_state, snap["state"], SLEEP_RETRY))
        time.sleep(SLEEP_RETRY)
        snap = observe()
    return snap


def observe(img=None, save_shot=None):
    if img is None:
        img = adb_ctl.screenshot()
    if save_shot:
        adb_ctl.save_png(img, save_shot)
    items = ocr_items(img)
    state = classify(items)
    data = {"state": state, "items": items, "img": img}
    if state == "MAIN":
        data["main"] = parse_main(items)
    elif state == "SELECT":
        data["sel"] = parse_select(items, img)
    elif state == "RESULT":
        data["res"] = parse_result(items, img)
    LAST_SNAP["snap"] = data
    return data


# ---------------- 数据库 ----------------

def load_db():
    if os.path.exists(DB_PATH):
        with open(DB_PATH, "r", encoding="utf-8") as f:
            db = json.load(f)
        rd.TYPE_OVERRIDES.update(db.get("type_overrides", {}))
        rd.NEAR_OVERRIDE.update(tuple(p) for p in db.get("rel_overrides", []))
        rd.BLOCK_OVERRIDE.update(frozenset(p) for p in db.get("block_overrides", []))
        return db
    return {"meta": {"created": now_str(), "version": "v1"},
            "resources": {}, "lines": {}, "poets": {}, "stats": {"picks": 0, "rerolls": 0}}


def save_db(db):
    db["meta"]["updated"] = now_str()
    os.makedirs(DB_DIR, exist_ok=True)
    tmp = DB_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DB_PATH)


def append_log(obj):
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def get_line(db, text):
    if text not in db["lines"]:
        a, b = rd.split_couplet(text)
        db["lines"][text] = {
            "text": text, "chu": a, "dui": b,
            "last_char": b[-1] if b else "",
            "rhyme_groups": rd.rhyme_groups_of_char(b[-1]) if b else [],
            "type": rd.couplet_type(text),
            "type_src": "pinyin",
            "effects": {}, "category": None, "poet": "",
            "collected": False, "collected_count": 0,
            "cand_seen": 0, "first_seen": now_str(),
        }
    return db["lines"][text]


def resolve_text(db, text):
    """把 OCR 文本对齐到数据库里已存在的同句（容忍 1-2 字误差）。"""
    if not text:
        return text
    if text in db["lines"]:
        return text
    best, bd = text, 99
    for k in db["lines"].keys():
        d = rd.edit_distance(text, k)
        if d < bd:
            best, bd = k, d
    if bd <= 2 and abs(len(best) - len(text)) <= 1:
        return best
    return text


def eval_candidate(text, prev_text):
    """相对上一联评估：押韵/转韵/出韵/相粘。"""
    a, b = rd.split_couplet(text)
    last = b[-1] if b else ""
    groups = rd.rhyme_groups_of_char(last)
    typ = rd.couplet_type(text)
    prev_typ = rd.couplet_type(prev_text) if prev_text else 0
    sticky = (typ != prev_typ) if prev_typ else True
    relinfo = rd.rhyme_relation(prev_text, text) if (prev_text and b) else {
        "rel": "未知", "prev_group": 0, "cand_group": 0, "shared": []}
    rel = relinfo["rel"]
    return {"chu": a, "dui": b, "last": last, "groups": groups, "rhyme": rel == "押韵",
            "near": rel == "转韵", "out": rel == "出韵", "rel": rel, "relinfo": relinfo,
            "type": typ, "prev_type": prev_typ, "sticky": sticky}


def choose(sel, db, prev_text=None, max_reroll=3, safety=4):
    """返回 infos/prev。"""
    prev = prev_text or sel["prev"]
    prev_groups = rd.couplet_rhyme_groups(prev) if prev else []
    prev_type = rd.couplet_type(prev) if prev else 0
    infos = []
    for i, t in enumerate(sel["cards"]):
        if not line_ok(t):
            infos.append(None)
            continue
        raw_t = t
        t = resolve_text(db, t)
        ev = eval_candidate(t, prev)
        ev["idx"] = i
        ev["text"] = t
        ev["raw_text"] = raw_t
        ev["known"] = t in db["lines"]
        ev["collected"] = db["lines"].get(t, {}).get("collected", False)
        ev["uncollected"] = not ev["collected"]
        ev["cand_group"] = ev.get("relinfo", {}).get("cand_group") or (ev["groups"][0] if ev["groups"] else 0)
        infos.append(ev)
    return infos, prev_groups, prev_type


def fmt_card(ev, prev_groups, prev_type):
    if ev is None:
        return "无法识别"
    rel = {"押韵": "押韵", "转韵": "转韵", "出韵": "出韵"}.get(ev.get("rel"), ev.get("rel"))
    tgt = ev.get("relinfo", {}).get("cand_group", 0)
    return "%s|%s 末字%s%s(%s→%s组%s) 型%s/%s %s 相粘:%s%s" % (
        ev["chu"], ev["dui"], ev["last"], ev["groups"],
        ev.get("relinfo", {}).get("prev_final", "?"), tgt,
        "共享" + str(ev.get("relinfo", {}).get("shared", [])),
        ev["type"], prev_type, rel, "√" if ev["sticky"] else "×",
        "(已收集)" if ev["collected"] else "(未收集)")


def leave_select_to_main(db):
    """从 SELECT 点返回并确认放弃，回到主界面，返回新的 MAIN 快照。"""
    adb_ctl.tap(*TAP_BACK)
    time.sleep(SLEEP_BACK)
    snap = observe()
    for _ in range(3):
        if snap["state"] == "ABANDON":
            log("弹出放弃集句确认框，点确定返回主界面")
            adb_ctl.tap(*TAP_CONFIRM_OK)
            time.sleep(SLEEP_CONFIRM)
            snap = observe()
            continue
        if snap["state"] == "MAIN":
            break
        time.sleep(SLEEP_RETRY)
        snap = observe()
    if snap["state"] != "MAIN":
        adb_ctl.save_png(snap["img"], os.path.join(SHOT_DIR, "back_fail_%s.png" % time.strftime("%H%M%S")))
        raise RuntimeError("退回主界面失败: %s" % snap["state"])
    db["resources"].update({"main_" + k: v for k, v in snap["main"].items() if v is not None})
    save_db(db)
    return snap


def leave_select_and_reenter(db):
    """退回主界面（确认放弃本次集句），再点集句重新进入，返回新的 SELECT 快照。"""
    snap = leave_select_to_main(db)
    lingxi = snap["main"].get("lingxi")
    cost = snap["main"].get("cost") or db["resources"].get("main_cost") or 8
    if lingxi is not None and lingxi < cost:
        raise RuntimeError("STOP_NO_LINGXI: 退回主界面后灵犀不足（%s < %s），停止重进" % (lingxi, cost))
    log("已退回主界面（灵犀 %s，集句消耗 %s），重新点集句换一批" % (lingxi, cost))
    adb_ctl.tap(*TAP_JJ)
    time.sleep(SLEEP_JJ)
    snap = observe_retry("SELECT", retry=2)
    if snap["state"] == "NO_LINGXI":
        raise RuntimeError("STOP_NO_LINGXI: 重进集句时灵犀不足")
    if snap["state"] != "SELECT":
        adb_ctl.save_png(snap["img"], os.path.join(SHOT_DIR, "back_fail_%s.png" % time.strftime("%H%M%S")))
        raise RuntimeError("退回后重进集句失败: %s" % snap["state"])
    if lingxi is not None:
        db["resources"]["main_lingxi"] = max(0, int(lingxi) - int(cost))
    db["stats"]["reenters"] = db["stats"].get("reenters", 0) + 1
    save_db(db)
    return snap


def do_step(db, args):
    """一次集句流程。返回 True 表示完成一次集句，False 表示未完成（如资源不足）。"""
    # 复用上一次刚读到的 MAIN 截图结果，省掉一次截图+OCR
    cached = LAST_SNAP.get("snap")
    if cached is not None and cached["state"] == "MAIN":
        snap = cached
    else:
        snap = observe()
    LAST_SNAP["snap"] = None
    st = snap["state"]
    log("当前画面状态: %s" % st)
    main_lingxi_before = None
    main_cost_before = None
    if st == "MAIN":
        db["resources"].update({"main_" + k: v for k, v in snap["main"].items() if v is not None})
        main_lingxi_before = snap["main"].get("lingxi")
        main_cost_before = snap["main"].get("cost")
        adb_ctl.tap(*TAP_JJ)
        time.sleep(SLEEP_JJ)
        snap = observe_retry("SELECT")
        st = snap["state"]
        log("点击集句后画面状态: %s" % st)
    if st in ("NO_LINGXI", "UNKNOWN"):
        adb_ctl.save_png(snap["img"], os.path.join(SHOT_DIR, "unknown_%s.png" % time.strftime("%H%M%S")))
        raise RuntimeError("未知画面或灵犀不足: %s" % st)
    if st != "SELECT":
        raise RuntimeError("期望 SELECT 画面，实际 %s" % st)

    # 实时剩余存量表：未收集 1 分，已收集仍会再出现但降到 0.15 分（决定转韵/兜底往哪个韵组走）
    supply_tab = {}
    uncollected_tab = {}
    for tt, vv in db["lines"].items():
        gs = rd.couplet_rhyme_groups(tt)
        if gs:
            supply_tab[gs[0]] = supply_tab.get(gs[0], 0.0) + (0.15 if vv.get("collected") else 1.0)
            if not vv.get("collected"):
                uncollected_tab[gs[0]] = uncollected_tab.get(gs[0], 0) + 1
    small_group_max = getattr(args, "small_group_max", DEFAULT_SMALL_GROUP_MAX)
    max_reenter = getattr(args, "max_reenter", 5)
    small_left = {g: n for g, n in sorted(uncollected_tab.items()) if 0 < n <= small_group_max}
    if small_left:
        log("未收集诗句 %d 句；小诗句组(余<=%d): %s" % (
            sum(uncollected_tab.values()), small_group_max,
            ", ".join("%d组余%d" % (g, n) for g, n in small_left.items())))

    rerolls_done = 0
    paid_rerolls = 0
    reentered = 0
    reroll_unavailable = False
    lingxi_now = db["resources"].get("main_lingxi") or 0
    if main_lingxi_before is not None and main_cost_before is not None:
        lingxi_now = max(0, int(main_lingxi_before) - int(main_cost_before))
    if snap["sel"].get("current_lingxi") is not None:
        lingxi_now = int(snap["sel"]["current_lingxi"])
    conserve_logged = None
    while True:
        sel = snap["sel"]
        if sel.get("current_lingxi") is not None:
            lingxi_now = int(sel["current_lingxi"])
        cost_now = int(db["resources"].get("main_cost") or 8)
        conserve = conservative_mode(cost_now, lingxi_now)
        if conserve != conserve_logged:
            if conserve:
                log("保守模式：集句消耗 %s / 当前灵犀 %s（消耗>=%d 或灵犀<=%d）→ 优先押韵；无押韵继续刷新找，灵犀不足时用剩余灵犀付费刷新；仍找不到再转池里剩余较多的大韵，不自动停手" % (
                    cost_now, lingxi_now, CONSERVATIVE_COST, CONSERVATIVE_LINGXI))
            else:
                log("常规模式：集句消耗 %s / 当前灵犀 %s" % (cost_now, lingxi_now))
            conserve_logged = conserve
        prev_text = sel["prev"]
        if line_ok(prev_text):
            prev_text = resolve_text(db, prev_text)
        elif db.get("session", {}).get("last_text"):
            prev_text = db["session"]["last_text"]
        log("上一联: %s | 候选: %s | 更换区: %s" % (prev_text, sel["cards"], sel["reroll_raw"]))
        infos, prev_groups, prev_type = choose(sel, db, prev_text)
        for ev in infos:
            log("   候选 " + fmt_card(ev, prev_groups, prev_type))
        # 记录候选出现
        for t in sel["cards"]:
            if line_ok(t):
                t = resolve_text(db, t)
                ln = get_line(db, t)
                ln["cand_seen"] += 1
                ln["cand_last_seen"] = now_str()
        good = [e for e in infos if e and e["rhyme"] and e["sticky"]]
        rhyme_any = [e for e in infos if e and e["rhyme"]]
        zhuan = [e for e in infos if e and e["near"]]
        cur_group = prev_groups[0] if prev_groups else 0

        def live_supply(group):
            """实时剩余存量：未收集诗句权重 1，已收集仍可能再出现但权重降到 0.15。"""
            return supply_tab.get(group, 0.0)

        def sticky_supply(group, exclude_type):
            """目标组里未收集且相粘型不同于 exclude_type 的诗句数（下一轮可拿相粘+2）。"""
            s = 0.0
            for tt, vv in db["lines"].items():
                if vv.get("collected"):
                    continue
                gs = rd.couplet_rhyme_groups(tt)
                if gs and gs[0] == group and rd.couplet_type(tt) != exclude_type:
                    s += 1.0
            return s

        cur_size = live_supply(cur_group)
        lingxi = lingxi_now
        free_left = sel.get("free_left")
        can_free = free_left is not None and free_left > 0
        # 已累计 1 次有惩罚出韵（再出韵一次就要涨消耗）→ 进入危险状态，禁止再拿出韵
        danger = (db["stats"].get("chuyun_pending", 0) or 0) >= 1
        cap = 30 if danger else args.max_reroll
        if conserve:
            # 保守模式：不设常规安全线，只要还有灵犀就允许 1 灵犀刷新继续找；刷到灵犀为 0 才停刷。
            can_paid = (not reroll_unavailable) and lingxi > 0
        else:
            can_paid = (not reroll_unavailable) and paid_rerolls < cap and lingxi > (10 if danger else args.safety)
        prio_poets = set(db.get("priority_poets") or ("温庭筠", "鱼玄机", "张志和"))

        def eff_score(e):
            ln = db["lines"].get(e["text"], {})
            eff = ln.get("effects", {})
            sc = eff.get("灵犀", 0) * 10 + eff.get("诗意", 10) + (20 if not e["collected"] else 0)
            # 用户指定的高优先级：温庭筠/鱼玄机（免费刷新次数）、张志和（修行加强）
            if (ln.get("poet") in prio_poets
                    or "免费刷新次数" in eff or "修行加强" in eff):
                sc += 120
            return sc

        def uncollected_count(group):
            return uncollected_tab.get(group, 0)

        def is_small_group(group):
            n = uncollected_count(group)
            return 0 < n <= small_group_max

        small_uncollected = []
        for tt, vv in db["lines"].items():
            gs = rd.couplet_rhyme_groups(tt)
            if not vv.get("collected") and gs and is_small_group(gs[0]):
                small_uncollected.append(tt)
        reach_cache = {}

        def reach_small_after(text):
            """选了这联后，下一轮能通过“转韵”接到多少句未收集的小诗句组。"""
            if text in reach_cache:
                return reach_cache[text]
            n = 0
            for uu in small_uncollected:
                if uu != text and rd.rhyme_relation(text, uu)["rel"] == "转韵":
                    n += 1
            reach_cache[text] = n
            return n

        def zhuan_key(e):
            # 主动换韵落点：优先直接进小诗句组，其次能通向小诗句组的组，再按余量/相粘/效果
            tgt = e.get("cand_group") or e.get("relinfo", {}).get("cand_group", 0)
            sup = live_supply(tgt)
            ss = sticky_supply(tgt, e.get("type", 0))
            un = uncollected_count(tgt)
            direct = 1 if (e.get("uncollected") and 0 < un <= small_group_max) else 0
            in_small = 1 if (0 < un <= small_group_max) else 0
            finish = (small_group_max + 1 - un) if in_small else 0
            gate = reach_small_after(e["text"])
            return (direct, in_small, gate, finish, sup + 0.5 * ss, sup, eff_score(e),
                    1 if e["sticky"] else 0)

        def best_of(lst, keyfn):
            return sorted(lst, key=keyfn, reverse=True)[0]

        # 小诗句组优先：未收集且属于小余量组，只要押韵或转韵（不出韵）就优先清掉
        small_safe = [e for e in (rhyme_any + zhuan)
                      if e.get("uncollected") and is_small_group(e.get("cand_group") or 0)]

        def small_key(e):
            g = e.get("cand_group") or 0
            return (1 if e["rhyme"] else 0, 1 if e["sticky"] else 0,
                    small_group_max + 1 - uncollected_count(g), eff_score(e))

        def big_group_key(e):
            """保守模式兜底：优先未收集存量多的大韵组，其次相粘面、转韵安全性和效果。"""
            g = e.get("cand_group") or 0
            un = uncollected_count(g)
            ss = sticky_supply(g, e.get("type", 0))
            return (
                1 if un > small_group_max else 0,
                un,
                live_supply(g) + 0.5 * ss,
                ss,
                1 if e.get("near") else 0,
                1 if e.get("sticky") else 0,
                eff_score(e),
            )

        action = None
        if conserve:
            if good:
                b = best_of(good, lambda e: (1 if e["sticky"] else 0, eff_score(e)))
                action = ("pick", b["idx"], "保守模式：押韵+相粘")
            elif rhyme_any:
                b = best_of(rhyme_any, eff_score)
                action = ("pick", b["idx"], "保守模式：押韵(不粘)，保住韵脚")
            elif can_free:
                action = ("reroll", None, "保守模式：无押韵，先用免费更换碰押韵")
            elif can_paid:
                action = ("reroll", None, "保守模式：无押韵，花1灵犀刷新继续找押韵(当前灵犀%d)" % lingxi_now)
            else:
                # 保守模式彻底不停手：无押韵且没有刷新手段时，转向池里剩余较多的大韵。
                pool = [e for e in infos if e]
                if not pool:
                    raise RuntimeError("三张候选均无法识别: %s" % sel["cards"])
                if danger:
                    safe_pool = [e for e in pool if e.get("near")]
                    if safe_pool:
                        pool = safe_pool
                b = best_of(pool, big_group_key)
                g = b.get("cand_group") or 0
                action = ("pick", b["idx"], "保守模式：无押韵且无法继续刷新，转入较优大韵→%s组(未收集%d/总余%.1f句) %s%s%s" % (
                    g, uncollected_count(g), live_supply(g), b["rel"],
                    "/相粘" if b["sticky"] else "",
                    "【已累计1次出韵，无安全转韵可选】" if danger and not b.get("near") else ""))
        elif small_safe:
            b = best_of(small_safe, small_key)
            g = b.get("cand_group") or 0
            action = ("pick", b["idx"], "优先清小诗句组：%s组余%d句 %s%s" % (
                g, uncollected_count(g), b["rel"], "/相粘" if b["sticky"] else ""))
        elif good:
            b = best_of(good, lambda e: (1 if e["sticky"] else 0, eff_score(e)))
            action = ("pick", b["idx"], "押韵+相粘")
        elif rhyme_any:
            b = best_of(rhyme_any, eff_score)
            action = ("pick", b["idx"], "押韵(不粘)，保住韵脚")
        elif zhuan:
            # 无押韵时主动换韵，不再先烧免费/付费更换死磕当前韵组
            zbest = best_of(zhuan, zhuan_key)
            tgt = zbest.get("cand_group") or 0
            action = ("pick", zbest["idx"], "无押韵，主动换韵→%s组(未收集%d/总余%.1f句)%s%s" % (
                tgt, uncollected_count(tgt), live_supply(tgt),
                "/相粘" if zbest["sticky"] else "",
                "，可通向小诗句组%d句" % reach_small_after(zbest["text"])
                if reach_small_after(zbest["text"]) else ""))
        elif can_free:
            action = ("reroll", None, "无押韵/转韵，先用免费更换")
        elif can_paid:
            action = ("reroll", None, "无押韵/转韵，付费更换碰押韵(%d/%d)%s" % (
                paid_rerolls + 1, cap, "【危险：禁止出韵】" if danger else ""))
        elif danger:
            save_db(db)
            raise RuntimeError("STOP_DANGER: 已累计1次出韵，本轮换不到押韵/转韵，停止以免消耗上涨")
        else:
            # 被迫出韵：优先清掉未收集的小诗句组，其次选实时剩余最多、下一轮最可能押韵+相粘的韵组
            cand = [e for e in infos if e]
            if not cand:
                raise RuntimeError("三张候选均无法识别: %s" % sel["cards"])
            cand = sorted(cand, key=lambda e: (
                1 if (e.get("uncollected") and is_small_group(e.get("cand_group") or 0)) else 0,
                live_supply(e.get("cand_group") or 0) + 0.5 * sticky_supply(
                    e.get("cand_group") or 0, e.get("type", 0)),
                live_supply(e.get("cand_group") or 0), eff_score(e),
                1 if e["sticky"] else 0), reverse=True)
            g = cand[0].get("cand_group") or 0
            action = ("pick", cand[0]["idx"], "无解，出韵兜底→%s组(未收集%d/余%.1f句)%s" % (
                g, uncollected_count(g), live_supply(g),
                "/相粘" if cand[0]["sticky"] else ""))

        log("决策: %s (%s)" % (action[0], action[2]))
        append_log({"t": now_str(), "type": "select", "prev": sel["prev"], "cards": sel["cards"],
                    "reroll_raw": sel["reroll_raw"], "action": action[0], "idx": action[1], "why": action[2]})

        if action[0] == "reroll":
            was_free = can_free
            old_sig = (tuple(sel["cards"]), sel["reroll_raw"], sel.get("free_left"))
            adb_ctl.tap(*TAP_REROLL)
            rerolls_done += 1
            time.sleep(SLEEP_REROLL)
            snap = observe_retry("SELECT")
            if snap["state"] != "SELECT":
                raise RuntimeError("更换后画面异常: %s" % snap["state"])
            # 检测“更换被游戏拒绝/没反应”：提示剩余诗句不足，或候选+灵犀+免费次数全都没变
            new_sig = (tuple(snap["sel"]["cards"]), snap["sel"]["reroll_raw"], snap["sel"].get("free_left"))
            toast = has_no_lines(snap.get("items", []))
            if new_sig == old_sig or toast:
                time.sleep(0.8)
                snap = observe()
                if snap["state"] != "SELECT":
                    raise RuntimeError("更换后画面异常: %s" % snap["state"])
                new_sig = (tuple(snap["sel"]["cards"]), snap["sel"]["reroll_raw"], snap["sel"].get("free_left"))
                toast = has_no_lines(snap.get("items", []))
                if new_sig == old_sig or toast:
                    adb_ctl.save_png(snap["img"], os.path.join(SHOT_DIR, "nolines_%s.png" % time.strftime("%H%M%S")))
                    db["stats"]["reroll_blocked"] = db["stats"].get("reroll_blocked", 0) + 1
                    reason = "提示:剩余诗句不足" if toast else "候选与灵犀均未变化"
                    if conserve:
                        log("更换被拒绝/无变化（%s），保守模式不再停手，标记刷新不可用并改选当前候选中的较优大韵" % reason)
                        reroll_unavailable = True
                        snap["sel"]["free_left"] = 0
                        continue
                    log("更换被拒绝/无变化（%s），退回主界面并重新进入集句（主动换韵继续）" % reason)
                    if max_reenter > 0 and reentered >= max_reenter:
                        save_db(db)
                        raise RuntimeError("STOP_NO_LINES: 连续重进 %d 次仍无法更换（%s）" % (reentered, reason))
                    snap = leave_select_and_reenter(db)
                    reentered += 1
                    rerolls_done = 0
                    paid_rerolls = 0
                    lingxi_now = db["resources"].get("main_lingxi") or 0
                    continue
            db["stats"]["rerolls"] += 1
            if not was_free:
                paid_rerolls += 1
                lingxi_now = max(0, lingxi_now - 1)
            if snap["sel"].get("current_lingxi") is not None:
                lingxi_now = int(snap["sel"]["current_lingxi"])
            continue

        # 选卡
        idx = action[1]
        chosen_text = infos[idx]["text"]
        ev = infos[idx]
        adb_ctl.tap(TAP_CARD_X, ROW_CY[idx])
        time.sleep(SLEEP_CARD1)
        adb_ctl.tap(TAP_CARD_X, ROW_CY[idx])
        time.sleep(SLEEP_CARD2)
        snap = observe()
        # 可能需要第二次点击才确认（第一次只是选中预览）
        tries = 0
        while snap["state"] != "RESULT" and tries < 2:
            adb_ctl.tap(TAP_CARD_X, ROW_CY[idx])
            time.sleep(1.6)
            snap = observe()
            tries += 1
        if snap["state"] != "RESULT":
            adb_ctl.save_png(snap["img"], os.path.join(SHOT_DIR, "unknown_%s.png" % time.strftime("%H%M%S")))
            raise RuntimeError("选卡后未进入结果页: %s" % snap["state"])
        adb_ctl.save_png(snap["img"], os.path.join(SHOT_DIR, "last_result.png"))
        res = snap["res"]
        log("结果: %s | %s | 效果 %s | 类别 %s | 新诗人 %s" % (
            res["poem"], res["reward_raw"], res["effects"], res["category"], res["new_poet"]))
        # 写入数据库：以结果页大字为准（更清晰），不合法时退回卡片文本
        final_text = chosen_text
        if line_ok(res["poem"]):
            final_text = res["poem"]
        if final_text != chosen_text:
            # 结果页 OCR 偶尔多/漏一字（如“曲径通幽处上禅房花木深”）：优先对齐到已识别的候选诗句，其次对齐库内已有诗句
            if rd.edit_distance(final_text, chosen_text) <= 2:
                final_text = chosen_text
            else:
                final_text = resolve_text(db, final_text)
        ln = get_line(db, final_text)
        alts = ln.setdefault("ocr_alts", [])
        for alt in (chosen_text, res["poem"]):
            if alt and alt != final_text and alt not in alts:
                alts.append(alt)
        ln["effects"] = res["effects"] or ln.get("effects", {})
        ln["category"] = res["category"] if res["category"] is not None else ln.get("category")
        ln["collected"] = True
        ln["collected_count"] += 1
        ln["last_collected"] = now_str()
        ln["reward_raw"] = res["reward_raw"]
        ln["observed_rhyme_ok"] = res["rhyme_ok"]
        ln["observed_sticky_ok"] = res["sticky_ok"]
        if res["new_poet"]:
            ln["poet"] = res["new_poet"]
            db["poets"][res["new_poet"]] = {"activated": True, "first_line": final_text, "time": now_str()}
        db.setdefault("session", {})["last_text"] = final_text
        db["session"]["last_pick_time"] = now_str()
        # 预测 vs 实际 校准
        actual_rel = "押韵" if res["rhyme_ok"] else ("出韵" if "出韵" in res["reward_raw"] else "转韵")
        ln["actual_rel"] = actual_rel
        pend = db["stats"].get("chuyun_pending", 0) or 0
        if actual_rel == "押韵":
            pend = 0   # 押对韵脚清空出韵计数
        elif actual_rel == "出韵":
            pend += 1
            if pend >= 2:
                pend = 0
                old_cost = db["resources"].get("main_cost") or 8
                db["resources"]["main_cost"] = old_cost + 1
                db["stats"]["cost_increase"] = db["stats"].get("cost_increase", 0) + 1
                log("!! 累计两次出韵：集句消耗 %s → %s" % (old_cost, old_cost + 1))
        # 转韵（不出韵）不改变计数
        db["stats"]["chuyun_pending"] = pend
        log("出韵计数(未消化): %d" % pend)
        if ev:
            ln["pred_rhyme"] = ev["rhyme"]
            ln["pred_sticky"] = ev["sticky"]
            ln["pred_rel"] = ev["rel"]
            st = db["stats"].setdefault("rel_stats", {})
            k = "%s→%s" % (ev["rel"], actual_rel)
            st[k] = st.get(k, 0) + 1
            if ev["rel"] != actual_rel and actual_rel in ("押韵", "转韵", "出韵"):
                ln.setdefault("calib", {})["rel_mismatch"] = [ev["rel"], actual_rel]
                log("!! 押韵关系预测不符: 预测 %s 实际 %s" % (ev["rel"], actual_rel))
                pf, cf = ev["relinfo"].get("prev_final"), ev["relinfo"].get("cand_final")
                if pf and cf and pf != cf:
                    ov = db.setdefault("rel_overrides", [])
                    pair = [pf, cf]
                    if actual_rel == "转韵" and ev["rel"] == "出韵":
                        if pair not in ov and pair[::-1] not in ov:
                            ov.append(pair)
                        rd.NEAR_OVERRIDE.add(frozenset((pf, cf)))
                        log("   → 学习: %s 与 %s 互为转韵" % (pf, cf))
                    if actual_rel == "出韵" and ev["rel"] == "转韵":
                        bl = db.setdefault("block_overrides", [])
                        if pair not in bl and pair[::-1] not in bl:
                            bl.append(pair)
                        rd.BLOCK_OVERRIDE.add(frozenset((pf, cf)))
                        log("   → 学习: %s 与 %s 不是转韵（当作出韵）" % (pf, cf))
            else:
                calib = ln.get("calib")
                if isinstance(calib, dict):
                    calib.pop("rel_mismatch", None)
                    if not calib:
                        ln.pop("calib", None)
            if res["sticky_ok"] is not None and ev["sticky"] != res["sticky_ok"]:
                ln.setdefault("calib", {})["sticky_mismatch"] = True
                ln["type_src"] = "observed_mismatch"
                log("!! 相粘预测不符: 预测 %s 实际 %s (型 %s vs 上一联 %s)" % (
                    ev["sticky"], res["sticky_ok"], ev["type"], ev.get("prev_type")))
                if res["sticky_ok"] is False and ev.get("prev_type"):
                    # 实际不粘 => 本联型 == 上一联型，写回覆盖值
                    rd.TYPE_OVERRIDES[final_text] = ev["prev_type"]
                    db.setdefault("type_overrides", {})[final_text] = ev["prev_type"]
            elif res["sticky_ok"] is not None:
                calib = ln.get("calib")
                if isinstance(calib, dict):
                    calib.pop("sticky_mismatch", None)
                    if not calib:
                        ln.pop("calib", None)
        db["stats"]["picks"] += 1
        append_log({"t": now_str(), "type": "result", "chosen": final_text, "card": chosen_text, "res": res})
        save_db(db)
        # 点确定（后一次 observe 得到的 MAIN 结果留到下一步复用，不再重复截图+OCR）
        adb_ctl.tap(*TAP_OK)
        time.sleep(SLEEP_OK)
        snap2 = observe_retry("MAIN")
        if snap2["state"] == "MAIN":
            db["resources"].update({"main_" + k: v for k, v in snap2["main"].items() if v is not None})
        else:
            LAST_SNAP["snap"] = None
        save_db(db)
        return True


def main():
    ap = argparse.ArgumentParser(description="无悔华夏 唐诗集句 自动脚本（不带参数时默认 run；无多余诗句时自动退回重进并主动换韵）")
    ap.add_argument("cmd", nargs="?", default="run", choices=["inspect", "step", "run"])
    ap.add_argument("--steps", type=int, default=0, help="最多执行 N 次；0 或不填表示一直跑到灵犀不足/触发保护")
    ap.add_argument("--max-reroll", type=int, default=6)
    ap.add_argument("--safety", type=int, default=20)
    ap.add_argument("--small-group-max", type=int, default=DEFAULT_SMALL_GROUP_MAX,
                    help="某韵组剩余未收集 <= N 句视为小诗句组，优先清掉（默认 5）")
    ap.add_argument("--max-reenter", type=int, default=5,
                    help="连续提示剩余诗句不足时，最多退回重进几次；0 表示不限（默认 5）")
    args = ap.parse_args()

    db = load_db()
    if args.cmd == "inspect":
        snap = observe(save_shot=os.path.join(SHOT_DIR, "inspect.png"))
        print("STATE:", snap["state"])
        for k in ("main", "sel", "res"):
            if k in snap:
                print(k, json.dumps(snap[k], ensure_ascii=False, indent=1))
        for it in snap["items"]:
            print("  [%4d,%4d] %.2f %s" % (it["x0"], it["y0"], it["score"], it["raw"]))
        return 0
    if args.cmd == "step":
        try:
            ok = do_step(db, args)
            print("STEP DONE" if ok else "STEP FAILED")
            return 0 if ok else 1
        except Exception as e:
            log("出错中止: %r" % e)
            return 1
    done = 0
    rc = 0
    n = 0
    while args.steps <= 0 or n < args.steps:
        n += 1
        total = str(args.steps) if args.steps > 0 else "∞"
        log("==== 第 %d/%s 次 ====" % (n, total))
        try:
            do_step(db, args)
            done += 1
        except Exception as e:
            log("出错中止: %r" % e)
            rc = 1
            break
    log("本次运行完成 %d 次集句；累计 picks=%d rerolls=%d；资源:%s" % (
        done, db["stats"]["picks"], db["stats"]["rerolls"], db["resources"]))
    return rc


if __name__ == "__main__":
    sys.exit(main())