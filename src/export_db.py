# -*- coding: utf-8 -*-
"""整理 DB：修正 OCR 错字、按效果补类别、导出面向用户的 CSV / 说明。
用法： python export_db.py [--no-fix]
"""
import csv, json, os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rhyme_data as rd

HERE = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.normpath(os.path.join(HERE, "..", "data"))
DB_PATH = os.path.join(DB_DIR, "poems_db.json")

CLASS_EFFECTS = {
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
CLASS_COUNTS_474 = {1: 49, 2: 57, 3: 49, 4: 56, 5: 55, 6: 52, 7: 49, 8: 53, 9: 54}
CLASS_DESC = {
    1: "诗意+10 威望+5",
    2: "诗意+10 民心+5 灵犀+2",
    3: "诗意+10 民心+4 腐化-4",
    4: "诗意+10 腐化-4 威望+3",
    5: "诗意+10 军心+2 战斗力+2",
    6: "诗意+10 军心-4 发展时间+1",
    7: "诗意+10 民心-12 战斗力+10",
    8: "诗意+10 民心-6 发展时间+1",
    9: "诗意+20 腐化+10 灵犀+5",
}

# OCR 错字 → 正确诗句（键为错句，值为正句）
TEXT_FIX = {
    "独怜幽草润边生上有黄鹏深树鸣": "独怜幽草涧边生上有黄鹂深树鸣",
    "两个黄鸣翠柳一行白鹭上青天": "两个黄鹂鸣翠柳一行白鹭上青天",
    "独炝然而涕下": "独怆然而涕下",
    "大漠狐烟直长河落日圆": "大漠孤烟直长河落日圆",
    "自古逢秋悲寂寒我言秋日胜春朝": "自古逢秋悲寂寥我言秋日胜春朝",
    "芳草姜姜鹦鹉洲": "芳草萋萋鹦鹉洲",
    "贞妇贵狗夫舍生亦如此": "贞妇贵殉夫舍生亦如此",
    "海内存知天涯若比邻": "海内存知己天涯若比邻",
    "虏骑闻之应胆慢料知短兵不敢接": "虏骑闻之应胆慑料知短兵不敢接",
    "大漠抓烟直长河落日圆": "大漠孤烟直长河落日圆",
    "大漠狐烟直长河落日圆": "大漠孤烟直长河落日圆",
    "独怜幽草涧边生上有黄深树鸣": "独怜幽草涧边生上有黄鹂深树鸣",
    "安得广厦千万间大底天下寒士俱欢颜": "安得广厦千万间大庇天下寒士俱欢颜",
    "月落马蹄霜满天江枫渔火对愁眠": "月落乌啼霜满天江枫渔火对愁眠",
    "月落马霜满天江枫渔火对愁眠": "月落乌啼霜满天江枫渔火对愁眠",
    "独坐幽里弹琴复长啸": "独坐幽篁里弹琴复长啸",
    "独坐幽掌里弹琴复长啸": "独坐幽篁里弹琴复长啸",
    "美笛何须恕杨柳春风不度玉门关": "羌笛何须怨杨柳春风不度玉门关",
    "美笛何须忽杨柳春风不度玉门关": "羌笛何须怨杨柳春风不度玉门关",
    "狐鸿海上来池潢不敢顾": "孤鸿海上来池潢不敢顾",
    "遥岭故园菊应傍战场开": "遥怜故园菊应傍战场开",
    "叶下洞庭初厂思君万里涂": "叶下洞庭初思君万里余",
    "日暮堂前花蕊娇争枯小笔上床描": "日暮堂前花蕊娇争拈小笔上床描",
    "翠羽花冠碧树鸡未明先向短墙": "翠羽花冠碧树鸡未明先向短墙啼",
    "阳无限好只是近黄昏": "夕阳无限好只是近黄昏",
    "独怜幽草润边生上有黄深树鸣": "独怜幽草涧边生上有黄鹂深树鸣",
    "独怜幽草涧边生上有黄鹏深树鸣": "独怜幽草涧边生上有黄鹂深树鸣",
    "两个黄鹏鸣翠柳一行白鹭上青天": "两个黄鹂鸣翠柳一行白鹭上青天",
    # v2 新增（第 3 轮批量集句发现）
    "独坐幽堂里弹琴复长啸": "独坐幽篁里弹琴复长啸",
    "男儿何不带吴钧收取关山五十州": "男儿何不带吴钩收取关山五十州",
    "叶下洞庭初思君万里涂": "叶下洞庭初思君万里余",
    "茫范九陌无知己暮去朝来典绣衣": "茫茫九陌无知己暮去朝来典绣衣",
    "夜闻猛雨判花尽寒恋重衰觉梦多": "夜闻猛雨判花尽寒恋重衾觉梦多",
    "夜闻猛雨判花尽寒恋重觉梦多": "夜闻猛雨判花尽寒恋重衾觉梦多",
    "云横秦岭家何在雪雪拥蓝关马不前": "云横秦岭家何在雪拥蓝关马不前",
    "安能摧眉折腰事权贵使我不得开心额": "安能摧眉折腰事权贵使我不得开心颜",
    "青笠绿衣斜风细雨不须归": "青箬笠绿蓑衣斜风细雨不须归",
    "青箬笠绿芸衣斜风细雨不须归": "青箬笠绿蓑衣斜风细雨不须归",
    "清箬笠绿芸衣斜风细雨不须归": "青箬笠绿蓑衣斜风细雨不须归",
    "青箬笠绿衰衣斜风细雨不须归": "青箬笠绿蓑衣斜风细雨不须归",
    "夕阳无限好只是近黄香": "夕阳无限好只是近黄昏",
    "莫愁前路无知已天下谁人不识君": "莫愁前路无知己天下谁人不识君",
    "夕阳无限好只是近黄昮": "夕阳无限好只是近黄昏",
    "夕阳无限好只是近黄昬": "夕阳无限好只是近黄昏",
    "夕阳无限好只是近黄错": "夕阳无限好只是近黄昏",
    "安得广厦千万间大庞天下寒士俱欢颜": "安得广厦千万间大庇天下寒士俱欢颜",
    "羌笛何须忽杨柳春风不度玉门关": "羌笛何须怨杨柳春风不度玉门关",
    "羌笛何须恕杨柳春风不度玉门关": "羌笛何须怨杨柳春风不度玉门关",
    "月落乌霜满天江枫渔火对愁眠": "月落乌啼霜满天江枫渔火对愁眠",
    "月落乌啼霜满天江枫鱼火对愁眠": "月落乌啼霜满天江枫渔火对愁眠",
    "月落鸟啼霜满天江枫渔火对愁眠": "月落乌啼霜满天江枫渔火对愁眠",
    "贞妇贵夫舍生亦如此": "贞妇贵殉夫舍生亦如此",
    "贞妇贵伺夫舍生亦如此": "贞妇贵殉夫舍生亦如此",
    "贞妇贵狗夫舍生亦如此": "贞妇贵殉夫舍生亦如此",
    "玲珑子安红豆入骨相思知不知": "玲珑骰子安红豆入骨相思知不知",
    "准南一叶下自觉洞庭波": "淮南一叶下自觉洞庭波",
    "不知细叶谁裁出品二月春风似剪刀": "不知细叶谁裁出二月春风似剪刀",
    "春眠不觉晓处处闻鸟": "春眠不觉晓处处闻啼鸟",
    "念天地之悠悠独伦然而沸下": "念天地之悠悠独怆然而涕下",
    "念天地之悠悠独炝然而涕下": "念天地之悠悠独怆然而涕下",
    "念天地之悠悠独怆然而沸下": "念天地之悠悠独怆然而涕下",
    "晴川历历汉阳树芳草姜姜鹦鹉洲": "晴川历历汉阳树芳草萋萋鹦鹉洲",
    "溪云初起日沉阁门山雨欲来风满楼": "溪云初起日沉阁山雨欲来风满楼",
    "昔人乘黄鹤去此地空余黄鹤楼": "昔人已乘黄鹤去此地空余黄鹤楼",
    "昆山玉碎风凰叫芙蓉泣露香兰笑": "昆山玉碎凤凰叫芙蓉泣露香兰笑",
    "滕王高阁临江渚佩玉鸣弯罢歌舞": "滕王高阁临江渚佩玉鸣鸾罢歌舞",
    "柴门闻犬吹风雪夜归人": "柴门闻犬吠风雪夜归人",
    "黑云压城城欲摧星甲光向日金鳞开": "黑云压城城欲摧甲光向日金鳞开",
    "诚知此恨人人有贫戏夫妻百事哀": "诚知此恨人人有贫贱夫妻百事哀",
    "翠羽花冠碧树鸡未明先向短墙蹄": "翠羽花冠碧树鸡未明先向短墙啼",
    "叶下洞庭初思君万里徐": "叶下洞庭初思君万里余",
    "两个黄鹏鸣翠柳巾一行白鹭上青天": "两个黄鹂鸣翠柳一行白鹭上青天",
    "昆山玉碎凤凰叫芙蓉拉露香兰笑": "昆山玉碎凤凰叫芙蓉泣露香兰笑",
    "衰兰送客成阳道天若有情天亦老": "衰兰送客咸阳道天若有情天亦老",
    "日蓉堂前花蕊娇争粘小笔上床描": "日暮堂前花蕊娇争拈小笔上床描",
    # 2026-12-30 数据审计补充：近形重复句合并
    "寒落古行宫宫花寂寞红": "寥落古行宫宫花寂寞红",
    "遥伶故园菊应傍战场开": "遥怜故园菊应傍战场开",
    "念天地之悠悠独炝然而沸下": "念天地之悠悠独怆然而涕下",
    # 2026-12-30 晚间自动集句批量发现的新诗句 OCR 修正
    "遥知只弟登高处遍插茱英少一人": "遥知兄弟登高处遍插茱萸少一人",
    "遥知兄弟登高处遍插茱英少一人": "遥知兄弟登高处遍插茱萸少一人",
    "人生如此自可乐岂必局束为人": "人生如此自可乐岂必局束为人鞿",
    "人生如此自可乐岂必局束为人靴": "人生如此自可乐岂必局束为人鞿",
    "纷纷暮雪下辕门风红旗冻不翻": "纷纷暮雪下辕门风掣红旗冻不翻",
    "娥应悔偷灵药碧海青天夜夜心": "嫦娥应悔偷灵药碧海青天夜夜心",
    "两岸猿声蹄不住轻舟已过万重山": "两岸猿声啼不住轻舟已过万重山",
    "探讨意未穷回艇少阳晚": "探讨意未穷回艇夕阳晚",
    "身无彩风双飞翼心有灵犀一点通": "身无彩凤双飞翼心有灵犀一点通",
    "破屋数间而已矣忽然高咏涕泗连": "破屋数间而已矣忽然高咏涕泗涟",
    "众乌高飞尽孤云独去闲": "众鸟高飞尽孤云独去闲",
    "乌去鸟来山色里人歌人哭水声中": "鸟去鸟来山色里人歌人哭水声中",
    "瑞州石工巧如神踏天磨刀割紫云": "端州石工巧如神踏天磨刀割紫云",
    "柴门闻犬风雪夜归人": "柴门闻犬吠风雪夜归人",
    "柴门闻大吹风雪夜归人": "柴门闻犬吠风雪夜归人",
    "关笛何须恕杨柳春风不度玉门关": "羌笛何须怨杨柳春风不度玉门关",
    "关笛何须怨杨柳春风不度玉门关": "羌笛何须怨杨柳春风不度玉门关",
    "五夜飓遛枕前觉一年颜状镜中来": "五夜飕飗枕前觉一年颜状镜中来",
    "娉娉袅枭十三余豆豆蔻梢头二月初": "娉娉袅袅十三余豆蔻梢头二月初",
    "百年老鸽成木魅笑声碧火巢中起": "百年老鸮成木魅笑声碧火巢中起",
    "捣麝成尘香不灭抄莲作寸丝难绝": "捣麝成尘香不灭拗莲作寸丝难绝",
    # 2026-12-30 晚间保守模式前最后一轮 33 次集句发现的新 OCR 修正
    "荒成落黄叶浩然离故关": "荒戍落黄叶浩然离故关",
    "何处吹茄薄暮天塞垣高鸟没狼烟": "何处吹笳薄暮天塞垣高鸟没狼烟",
    "草绿蒙新带榆青缀古钱": "草绿萦新带榆青缀古钱",
    "塞北梅花美笛吹淮南桂树小山词": "塞北梅花羌笛吹淮南桂树小山词",
    "羌管一声何处曲流莺百最高枝": "羌管一声何处曲流莺百啭最高枝",
    # 2026-12-30 晚间保守模式继续刷新一轮（22 次）发现的新 OCR 修正
    "九族分离作楚因深溪寂寞弦苦幽": "九族分离作楚囚深溪寂寞弦苦幽",
    "香帷风动花入楼高调鸣筝缓夜愁": "香帏风动花入楼高调鸣筝缓夜愁",
    "为人性解耽佳句语不惊人死不休": "为人性僻耽佳句语不惊人死不休",
}


def fix_texts(db):
    L = db["lines"]
    n = 0
    for wrong, right in TEXT_FIX.items():
        if wrong in L and wrong != right:
            v = L.pop(wrong)
            if right in L:
                keep = L[right]
                keep["cand_seen"] = max(keep.get("cand_seen", 0) or 0, v.get("cand_seen", 0) or 0)
                for fld, newer in (("cand_last_seen", True), ("first_seen", False)):
                    if v.get(fld) and (not keep.get(fld) or (v[fld] > keep[fld]) == newer):
                        keep[fld] = v[fld]
                keep["collected"] = bool(keep.get("collected") or v.get("collected"))
                keep["collected_count"] = (keep.get("collected_count", 0) or 0) + (v.get("collected_count", 0) or 0)
                if v.get("last_collected") and (not keep.get("last_collected")
                                                or v["last_collected"] > keep["last_collected"]):
                    keep["last_collected"] = v["last_collected"]
                if v.get("effects") and len(v["effects"]) > len(keep.get("effects") or {}):
                    keep["effects"] = v["effects"]
                for fld in ("category", "poet", "actual_rel", "reward_raw", "observed_rhyme_ok",
                            "observed_sticky_ok", "pred_rhyme", "pred_sticky", "pred_rel", "calib"):
                    if keep.get(fld) in (None, "", {}, [], False) and v.get(fld) not in (None, "", {}, [], False):
                        keep[fld] = v[fld]
                for a in [wrong] + v.get("ocr_alts", []):
                    if a and a != right and a not in keep.setdefault("ocr_alts", []):
                        keep["ocr_alts"].append(a)
            else:
                v["text"] = right
                a, b = rd.split_couplet(right)
                v["chu"], v["dui"] = a, b
                v["last_char"] = b[-1] if b else ""
                v["rhyme_groups"] = rd.rhyme_groups_of_char(b[-1]) if b else []
                v["type"] = rd.couplet_type(right)
                v.setdefault("ocr_alts", [])
                if wrong not in v["ocr_alts"]:
                    v["ocr_alts"].append(wrong)
                v["ocr_fixed_from"] = wrong
                L[right] = v
            if db.get("session", {}).get("last_text") == wrong:
                db["session"]["last_text"] = right
            n += 1
    return n


def migrate_overrides(db):
    """把已修正错字对应的 type_overrides 键迁移到正确诗句。"""
    to = db.get("type_overrides") or {}
    n = 0
    for wrong, right in TEXT_FIX.items():
        if wrong in to:
            val = to.pop(wrong)
            to.setdefault(right, val)
            n += 1
    db["type_overrides"] = to
    return n


def sync_poets(db):
    """确保诗句里出现过的诗人都在 poets 表中。"""
    poets = db.setdefault("poets", {})
    n = 0
    for t, v in db["lines"].items():
        p = v.get("poet")
        if p and p not in poets:
            poets[p] = {"activated": True, "first_line": t,
                        "time": v.get("last_collected") or v.get("first_seen") or "", "src": "line"}
            n += 1
    return n


def infer_categories(db):
    """效果残缺时，若恰好只匹配一个类别则补全。"""
    n = 0
    for t, v in db["lines"].items():
        if v.get("category"):
            continue
        eff = v.get("effects") or {}
        if not eff:
            continue
        # 只允许用“诗意”和至少一个非诗意项做证据（完整 3 项完全一致优先）
        cands = []
        for c, tmpl in CLASS_EFFECTS.items():
            keys = [k for k in eff if k != "诗意"]
            if not keys:
                continue
            if all(k in tmpl and tmpl[k] == eff[k] for k in eff) and tmpl.get("诗意") == eff.get("诗意", 10):
                cands.append(c)
        if len(cands) == 1:
            c = cands[0]
            v["category"] = c
            v["category_src"] = "inferred"
            merged = dict(CLASS_EFFECTS[c])
            merged.update(eff)
            v["effects"] = merged
            n += 1
    return n


def export_csv(db):
    L = db["lines"]
    rows = []
    for t, v in L.items():
        if not v.get("collected") and not v.get("cand_seen"):
            continue
        a, b = rd.split_couplet(t)
        grp = rd.couplet_rhyme_groups(t)
        typ = rd.couplet_type(t)
        final_key = rd.final_classes(b[-1])[2] if b else ""
        eff = v.get("effects") or {}
        rs = rd.rhyme_relation(db.get("session", {}).get("last_text", ""), t) if False else None
        rows.append({
            "诗句": t, "出句": a, "对句": b, "末字": b[-1] if b else "",
            "押韵组": "/".join(map(str, grp)), "韵母": final_key,
            "相粘型": rd.CODE2NAME.get(typ, ""), "效果类别": v.get("category") or "",
            "效果": " ".join("%s%+d" % (k, x) for k, x in eff.items()),
            "诗人": v.get("poet") or "", "已收集": "是" if v.get("collected") else "",
            "收集次数": v.get("collected_count", 0), "候选出现次数": v.get("cand_seen", 0),
            "上次押韵结果": v.get("actual_rel") or "", "预测押韵结果": v.get("pred_rel") or "",
            "校准备注": json.dumps(v.get("calib", {}), ensure_ascii=False) if v.get("calib") else "",
            "OCR备选": "|".join(v.get("ocr_alts", [])),
        })
    rows.sort(key=lambda r: (r["已收集"] != "是", r["效果类别"] or 99, r["押韵组"]))
    p = os.path.join(DB_DIR, "诗句总表.csv")
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return p, len(rows)


def export_rhyme_tables(db):
    # 韵母表
    p1 = os.path.join(DB_DIR, "韵脚转韵表.csv")
    with open(p1, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["韵母key", "押韵组号", "押韵组名", "无奖惩(转韵)组号", "可达句数(估)"])
        for fk, (g, nums) in list(rd.FINAL_TABLE.items()) + [("i_zhi", (13, {1, 7}))]:
            w.writerow([fk, g, rd.GROUP_NAMES.get(g, ""), ",".join(map(str, sorted(nums))),
                        rd.reach_of_final(fk)])
    # 押韵组表
    p2 = os.path.join(DB_DIR, "押韵组表.csv")
    with open(p2, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["组号", "组名", "总句数(474版)", "常见韵脚字", "可转韵的押韵组(共享无奖惩组)"])
        rev = {}
        for fk, (g, nums) in list(rd.FINAL_TABLE.items()) + [("i_zhi", (13, {1, 7}))]:
            rev.setdefault(g, set()).update(nums)
        for g in sorted(rd.GROUP_NAMES):
            share = {}
            for g2, nums2 in rev.items():
                if g2 != g and (nums2 & rev.get(g, set())):
                    share[g2] = sorted(nums2 & rev[g])
            w.writerow([g, rd.GROUP_NAMES[g], rd.GROUP_LINE_COUNTS.get(g, ""),
                        "".join(rd.GROUP_CHARS.get(g, [])),
                        "; ".join("%d组(%s)共享%s" % (g2, rd.GROUP_NAMES.get(g2, ""), ",".join(map(str, s)))
                                  for g2, s in sorted(share.items()))])
    # 类别表
    p3 = os.path.join(DB_DIR, "效果类别表.csv")
    with open(p3, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["类别", "效果", "474版句数", "已收集(本库)"])
        coll = {}
        for t, v in db["lines"].items():
            if v.get("collected") and v.get("category"):
                coll[v["category"]] = coll.get(v["category"], 0) + 1
        for c in range(1, 10):
            w.writerow([c, CLASS_DESC[c], CLASS_COUNTS_474[c], coll.get(c, 0)])
    return p1, p2, p3


def clean_calib(db):
    """清掉已经被后续一致结果覆盖的过期校准标记。"""
    n = 0
    for v in db["lines"].values():
        cal = v.get("calib")
        if not isinstance(cal, dict):
            continue
        if "sticky_mismatch" in cal and v.get("observed_sticky_ok") is not None \
                and v.get("pred_sticky") == v.get("observed_sticky_ok"):
            cal.pop("sticky_mismatch", None)
            n += 1
        if "rel_mismatch" in cal and v.get("actual_rel") and v.get("pred_rel") == v.get("actual_rel"):
            cal.pop("rel_mismatch", None)
            n += 1
        if not cal:
            v.pop("calib", None)
    return n


def main():
    db = json.load(open(DB_PATH, encoding="utf-8"))
    nf = fix_texts(db)
    nm = migrate_overrides(db)
    np = sync_poets(db)
    nc = infer_categories(db)
    ncal = clean_calib(db)
    db["lines"] = {k: db["lines"][k] for k in db["lines"]}
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=1)
    p, n = export_csv(db)
    t = export_rhyme_tables(db)
    print("错字修正", nf, "覆盖迁移", nm, "诗人补齐", np, "类别补齐", nc,
          "校准清理", ncal, "导出诗句", n)
    print(p)
    for x in t:
        print(x)


if __name__ == "__main__":
    main()
