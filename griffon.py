"""Conservative interpretation of Griffon's two correlated lightning rolls."""
import re
from itertools import product

RES = "-敌人的闪电抗性"
DMG = "闪电技能伤害"
FIELDS = (RES, DMG)
R = r"(?:敌人的闪电抗性|闪电抗性|电抗|减抗|LR)"
D = r"(?:闪电技能伤害|电技能伤害|电伤|增伤|LD)"
TOKEN = re.compile(r"(?<!\d)([+\-]?)\s*(\d{2})(?!\d)\s*%?\s*(" + R + "|" + D + r")?", re.I)


def bounds(key, low, high, state):
    if key in FIELDS and state in ("已镶嵌", "不限"):
        return low + 3, high + 10
    return low, high


def resolve(text, jewel, values, final, overflow, conflicts, affixes, final_mode=False):
    """Replace only the lightning fields. Never combine independent marginal ranges."""
    limits = {a.name:(a.minimum, a.maximum) for a in affixes}
    if not all(k in limits for k in FIELDS):
        return [], ""
    raw = text.translate(str.maketrans("＋－−％", "+--%")).replace("减", "-").replace("加", "+")
    # Mask prefix labels first so "减17+14 防御60" keeps its +14 roll.
    raw = re.sub(r"(?:防御|防|等级|价格|编号)\s*[:：]?\s*\d+", " ", raw)
    raw = re.sub(r"\d+\s*(?:点?\s*防(?:御)?(?![御光环强化度])|元|级|号)", " ", raw)
    raw = re.sub(r"\d+\s*(?:mf|经验|寻魔)", " ", raw, flags=re.I)
    raw = re.sub(r"(?i)\bS\d{1,2}\b", " ", raw)
    raw = re.sub(r"(?<!\d)(?:电抗|减抗|敌人的闪电抗性)\s*[:：]?\s*(?=\d)", "-", raw)
    raw = re.sub(r"(?<!\d)(?:电伤|增伤|闪电技能伤害)\s*[:：]?\s*(?=\d)", "+", raw)
    tokens = []
    for m in TOKEN.finditer(raw):
        sign, number, word = m.groups()
        if sign == "-" and m.start() and raw[m.start()-1].isdigit() and not (tokens and tokens[-1][1] == DMG):
            sign = ""  # a separator in 20-15
        kind = (RES if re.fullmatch(R, word, re.I) else DMG) if word else (
            RES if sign == "-" else DMG if sign == "+" else None)
        tokens.append((int(number), kind))
    if not tokens or any(k in conflicts for k in FIELDS):
        return [], ""
    if len(tokens) == 1 and not tokens[0][1]:
        return [], ""
    for key in FIELDS:
        for target in (values, final, overflow):
            target.pop(key, None)
    if len(tokens) > 2:
        conflicts["电系数值"] = tuple(n for n, _ in tokens)
        return [], "多组数值，请核对原文"
    starts = [dict(zip(keys, (v for v, _ in tokens)))
              for keys in ((RES, DMG), (DMG, RES))
              if all(not k or k == keys[i] for i, (_, k) in enumerate(tokens))]
    if not starts:
        conflicts["电系数值"] = tuple(n for n, _ in tokens)
        return [], "方向冲突"
    def valid(row):
        return all((limits[k][0] <= v <= limits[k][1]) for k, v in row.items())
    native = bool(re.search("原生|原始|未镶|裸值|镶前", text))
    finished = bool(re.search("成品|镶后|最终|总值", text))
    known = jewel and jewel.plausible and jewel.system == "电"
    embedded = bool(jewel or re.search(r"已镶|镶嵌后|(?<!未)镶[了嵌]?\s*[新老]?电珠", text))
    if native and finished:
        conflicts["描述"] = ("原生", "成品")
        return [], "原生与成品描述冲突"
    if final_mode:
        # Only add a jewel when the seller explicitly labels the original rolls.
        if native and embedded and known:
            starts = [{k: v + (jewel.reduced if k == RES else jewel.added)
                       for k,v in row.items()} for row in starts if valid(row)]
        elif native and embedded:
            conflicts["待核对电系数值"] = tuple(v for v, _ in tokens)
            return [], "未标明成品数值"
        upper = {k: limits[k][1] + 10 for k in FIELDS}
        rows = [r for r in starts if all(limits[k][0] <= v <= upper[k] for k,v in r.items())]
        if not rows:
            if len(starts) == 1:
                final.update(starts[0])
                overflow.update({k:v for k,v in starts[0].items() if not limits[k][0] <= v <= upper[k]})
            else:
                conflicts["待核对电系数值"] = tuple(v for v, _ in tokens)
            return [], "请核对电系数值"
        values.update({k:v for k,v in rows[0].items() if all(r.get(k) == v for r in rows)})
        final.update({k:values[k] for k in FIELDS if k in values})
        return (rows, "终值方向不确定") if len(rows)>1 else ([], "")
    rows = []
    totals = []
    if not finished or (not embedded and not native):
        rows = [r for r in starts if valid(r)]
    if embedded and not native:
        if known:
            pairs = [(jewel.reduced, jewel.added)]
        elif not jewel and re.search(r"电珠", text):
            spans = [range(3, 6)] if "老电珠" in text else [range(5, 11)] if "新电珠" in text else [range(3, 6), range(5, 11)]
            pairs = [pair for span in spans for pair in product(span, repeat=2)]
        else:
            pairs = []
            rows = []
        for r in starts:
            for resistance, damage in pairs:
                original = {k: v - (resistance if k == RES else damage) for k, v in r.items()}
                if valid(original):
                    totals.append(r)
                    if original not in rows:
                        rows.append(original)
    if not rows:
        if len(starts) == 1:
            final.update(starts[0])
            overflow.update({k:v for k,v in starts[0].items() if not valid({k:v})})
        if not any(k in overflow for k in FIELDS):
            conflicts["待核对电系数值"] = tuple(v for v, _ in tokens)
        return [], "无法确定原生属性"
    values.update({k:v for k,v in rows[0].items() if all(r.get(k) == v for r in rows)})
    if totals and all(t == totals[0] for t in totals) and (finished or not any(valid(r) for r in starts)):
        final.update(totals[0])
    if len(rows) == 1:
        return [], ""
    return rows, "原生候选（减抗/电伤） " + "、".join(
        f"{r.get(RES,'?')}/{r.get(DMG,'?')}" for r in rows[:5]) + (f" 等{len(rows)}组" if len(rows)>5 else "")
