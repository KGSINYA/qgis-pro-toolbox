# -*- coding: utf-8 -*-
"""Pure command-palette search, pinyin initials, and ranking helpers."""

import os

# GBK boundary table copied from addons/08_dict_painter.py so command search
# stays completely offline and does not depend on pypinyin or any extra wheel.
_GBK_PINYIN_BOUNDS = [
    (0xB0A1, "a"), (0xB0C5, "b"), (0xB2C1, "c"), (0xB4EE, "d"),
    (0xB6EA, "e"), (0xB7A2, "f"), (0xB8C1, "g"), (0xB9FE, "h"),
    (0xBBF7, "j"), (0xBFA6, "k"), (0xC0AC, "l"), (0xC2E8, "m"),
    (0xC4C3, "n"), (0xC5B6, "o"), (0xC5BE, "p"), (0xC6DA, "q"),
    (0xC8BB, "r"), (0xC8F6, "s"), (0xCBFA, "t"), (0xCDDA, "w"),
    (0xCEF4, "x"), (0xD1B9, "y"), (0xD4D1, "z"),
]

_DEFAULT_MODULE_KEYWORDS = {
    "01_auto_save.py": ["自动存档", "存档", "手动存档", "批量导出", "Shapefile"],
    "02_layer_switch.py": ["图层切换", "影像切换", "上一张", "下一张"],
    "03_numpad_macro.py": ["快捷输入", "小键盘", "宏"],
    "04_qaqc.py": ["属性质检", "质检", "审查"],
    "05_excel_map.py": ["表格转点", "转点", "批量出图", "坐标定位"],
    "06_word_report.py": ["Word报表", "报表", "报告"],
    "07_raster_cleaner.py": ["影像去黑边", "去黑边", "VRT", "镶嵌", "NoData"],
    "08_dict_painter.py": ["快捷填属性", "填属性", "字典"],
    "09_raster_beautify.py": ["影像自动均衡", "自动均衡", "均衡", "美化", "去偏色"],
    "99_module_studio.py": ["模块工坊", "AI造工具", "工坊"],
}


def get_default_module_keywords(rel_id):
    """Built-in Chinese/English aliases so pinyin search works in either UI language."""
    base = os.path.basename(str(rel_id or "")).lower()
    for filename, words in _DEFAULT_MODULE_KEYWORDS.items():
        if base == filename.lower():
            return list(words)
    return []


def get_pinyin_initials(text):
    """Return pinyin initials for Chinese characters plus ASCII letters/digits."""
    if not text:
        return ""
    out = []
    for ch in str(text):
        if ch.isascii():
            if ch.isalnum():
                out.append(ch.lower())
            continue
        try:
            data = ch.encode("gbk")
        except UnicodeEncodeError:
            continue
        if len(data) != 2:
            continue
        code = (data[0] << 8) + data[1]
        if not (0xB0A1 <= code <= 0xD7F9):
            continue
        letter = ""
        for bound, initial in _GBK_PINYIN_BOUNDS:
            if code >= bound:
                letter = initial
            else:
                break
        if letter:
            out.append(letter)
    return "".join(out)


def _is_subsequence(needle, haystack):
    if not needle:
        return True
    it = iter(haystack)
    return all(ch in it for ch in needle)


def _item_fields(item):
    cached = item.get("_search_cache")
    if isinstance(cached, dict):
        return cached
    title = str(item.get("title") or "")
    subtitle = str(item.get("subtitle") or "")
    raw_keywords = item.get("keywords") or []
    if isinstance(raw_keywords, str):
        keywords_text = raw_keywords
    else:
        keywords_text = " ".join(str(k) for k in raw_keywords if k is not None)
    combined = f"{title} {subtitle} {keywords_text}".strip()
    fields = {
        "title_l": title.lower(),
        "title_py": get_pinyin_initials(title),
        "hay": f"{combined.lower()} {get_pinyin_initials(combined)}".strip(),
    }
    item["_search_cache"] = fields
    return fields


def _score_token(token, fields):
    title_l = fields["title_l"]
    title_py = fields["title_py"]
    hay = fields["hay"]
    if title_l.startswith(token) or (title_py and title_py.startswith(token)):
        return 0
    if token in title_l or (title_py and token in title_py):
        return 1
    if token in hay:
        return 2
    if _is_subsequence(token, title_l) or (title_py and _is_subsequence(token, title_py)):
        return 3
    return None


def command_match_score(query, item):
    """Return 0..3 (lower is better) or None when the item does not match."""
    q = (query or "").strip().lower()
    if not q:
        return 2
    fields = _item_fields(item)
    scores = []
    for token in q.split():
        score = _score_token(token, fields)
        if score is None:
            return None
        scores.append(score)
    return max(scores) if scores else 2


def rank_commands(items, query="", pinned=None, recent=None, counts=None, limit=60):
    """Rank command items: match quality first, then pinned/recent/frequency."""
    q = (query or "").strip().lower()
    pinned_set = set(pinned or ())
    recent_pos = {}
    for idx, cid in enumerate(recent or ()):
        if isinstance(cid, str) and cid not in recent_pos:
            recent_pos[cid] = idx
    counts = counts if isinstance(counts, dict) else {}

    ranked = []
    for item in items:
        if not isinstance(item, dict):
            continue
        cid = item.get("id")
        if not cid:
            continue
        if not q and item.get("kind") == "locate" and cid not in pinned_set:
            continue
        score = command_match_score(q, item)
        if score is None:
            continue
        try:
            use_count = int(counts.get(cid, 0) or 0)
        except (TypeError, ValueError):
            use_count = 0
        key = (
            score,
            0 if cid in pinned_set else 1,
            recent_pos.get(cid, 9999),
            -use_count,
            int(item.get("priority", 50) or 50),
            str(item.get("title", "")).lower(),
        )
        ranked.append((key, item))
    ranked.sort(key=lambda pair: pair[0])
    try:
        limit = max(1, int(limit))
    except (TypeError, ValueError):
        limit = 60
    return [item for _, item in ranked[:limit]]
