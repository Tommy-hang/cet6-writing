#!/usr/bin/env python3
"""
CET-6 High-Scoring Writing & Translation Corpus Compiler.

Parses all 14 structured Markdown documents under docs/ and builds:
  - data/writing_corpus.json      : Complete structured JSON dataset
  - data/writing_corpus_bundle.js : Zero-CORS JS bundle powering index.html

Usage:
  python scripts/build_writing_data.py          # build & verify
  python scripts/build_writing_data.py --check  # validate only (CI)
"""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
DATA_DIR = ROOT / "data"


def clean_md_inline(s: str) -> str:
    s = s.strip()
    s = re.sub(r"^\*+|\*+$", "", s).strip()
    return s


def strip_bold_italic(s: str) -> str:
    s = re.sub(r"\*\*\*([^*]+)\*\*\*", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"\*([^*]+)\*", r"\1", s)
    return s.strip()


def split_sections_h2(text: str) -> dict:
    parts = re.split(r"(?m)^## ", text)
    out = {}
    for p in parts[1:]:
        nl = p.find("\n")
        if nl == -1:
            continue
        heading = p[:nl].strip()
        body = p[nl + 1 :].strip()
        out[heading] = body
    return out


def parse_table_rows(text: str) -> list:
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        if re.match(r"^\|\s*:?---", line):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        rows.append(cols)
    return rows


def parse_guide_00(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    secs = split_sections_h2(text)
    # 1. Anti-cliche 15-group table
    upgrades = []
    for h, body in secs.items():
        if h.startswith("二、"):
            rows = parse_table_rows(body)
            for idx, cols in enumerate(rows[1:], 1):
                if len(cols) >= 4:
                    upgrades.append({
                        "id": f"up_{idx:02d}",
                        "category": strip_bold_italic(cols[0]),
                        "bad": strip_bold_italic(cols[1]),
                        "good": strip_bold_italic(cols[2]),
                        "principle": strip_bold_italic(cols[3]),
                    })
    # 2. Scoring redlines & 4 question blueprints & 30-min SOP
    redlines = []
    for h, body in secs.items():
        if h.startswith("一、"):
            for m in re.finditer(r"^\d+\.\s+\*\*([^*]+)\*\*：(.+)$", body, re.M):
                redlines.append({"title": m.group(1).strip(), "detail": m.group(2).strip()})
    blueprints = []
    for h, body in secs.items():
        if h.startswith("三、"):
            blocks = re.split(r"(?m)^### ", body)[1:]
            for b in blocks:
                lines = b.strip().splitlines()
                title = lines[0].strip()
                bullets = [l.strip() for l in lines[1:] if l.strip()]
                blueprints.append({"title": title, "lines": bullets})
    sop = []
    for h, body in secs.items():
        if h.startswith("四、"):
            rows = parse_table_rows(body)
            for cols in rows[1:]:
                if len(cols) >= 3:
                    sop.append({
                        "stage": strip_bold_italic(cols[0]),
                        "time": strip_bold_italic(cols[1]),
                        "actions": cols[2],
                    })
    return {
        "upgrades": upgrades,
        "redlines": redlines,
        "blueprints": blueprints,
        "sop": sop,
    }


def parse_phrasebank_01(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    secs = split_sections_h2(text)
    modules = []
    word_upgrades = []
    six_patterns = []

    for idx, (h, body) in enumerate(secs.items(), 1):
        if h.startswith("模块 8"):
            # Word upgrade table
            sec_81 = re.search(r"### 8\.1.*?(?=### 8\.2|$)", body, re.S)
            if sec_81:
                for ri, cols in enumerate(parse_table_rows(sec_81.group(0))[1:], 1):
                    if len(cols) >= 3:
                        word_upgrades.append({
                            "id": f"wu_{ri:02d}",
                            "zh": cols[0],
                            "basic": cols[1],
                            "advanced": cols[2],
                        })
            # 6 zero-mistake patterns
            sec_83 = re.search(r"### 8\.3.*", body, re.S)
            if sec_83:
                pat_blocks = re.split(r"(?m)^(?=\d+\.\s+\*\*)", sec_83.group(0))
                for pb in pat_blocks:
                    m = re.match(r"^\d+\.\s+\*\*([^*]+)\*\*(.*)$", pb.strip(), re.S)
                    if m:
                        title = m.group(1).strip()
                        exs = [strip_bold_italic(x) for x in re.findall(r"(?m)^\s+\*\s+(.+)$", m.group(2))]
                        six_patterns.append({"title": title, "examples": exs})
            continue

        # Modules 1..7: collect items (English italicized sentences + Chinese explanations)
        items = []
        lines = body.splitlines()
        cur_sub = ""
        i = 0
        while i < len(lines):
            ln = lines[i].strip()
            if ln.startswith("### "):
                cur_sub = ln[4:].strip()
            elif re.match(r"^\*\s+\*\*([^*]+)\*\*：(.+)$", ln):
                m = re.match(r"^\*\s+\*\*([^*]+)\*\*：(.+)$", ln)
                label = m.group(1).strip()
                rest = m.group(2).strip()
                en_m = re.search(r"\*([^*]+)\*", rest)
                zh_m = re.search(r"（([^）]+)）\s*$", rest)
                if en_m:
                    items.append({
                        "id": f"pb_{idx}_{len(items)+1}",
                        "sub": cur_sub,
                        "label": label,
                        "en": en_m.group(1).strip(),
                        "zh": zh_m.group(1).strip() if zh_m else "",
                    })
                else:
                    # e.g. formula line with backticks
                    items.append({
                        "id": f"pb_{idx}_{len(items)+1}",
                        "sub": cur_sub,
                        "label": label,
                        "en": rest.replace("`", ""),
                        "zh": "",
                    })
            elif re.match(r"^\*\s+\*\*([^*]+)\*\*：\s*$", ln):
                cur_sub = re.match(r"^\*\s+\*\*([^*]+)\*\*：", ln).group(1).strip()
            elif re.match(r"^\*\s+\*([^*]+)\*(.*)$", ln):
                m = re.match(r"^\*\s+\*([^*]+)\*(.*)$", ln)
                en = m.group(1).strip()
                rest = m.group(2).strip()
                zh = ""
                zh_m = re.search(r"（([^）]+)）", rest)
                if zh_m:
                    zh = zh_m.group(1).strip()
                elif i + 1 < len(lines) and lines[i + 1].strip().startswith("（"):
                    zh = lines[i + 1].strip().strip("（）")
                    i += 1
                items.append({
                    "id": f"pb_{idx}_{len(items)+1}",
                    "sub": cur_sub,
                    "label": cur_sub or f"积木 {len(items)+1}",
                    "en": en,
                    "zh": zh,
                })
            i += 1

        # Also extract hedging table in Module 2 if present
        hedging = []
        if "|" in body:
            for cols in parse_table_rows(body)[1:]:
                if len(cols) >= 3:
                    hedging.append({"fn": cols[0], "phrases": cols[1], "ex": strip_bold_italic(cols[2])})

        modules.append({
            "id": f"mod_{idx}",
            "title": h,
            "items": items,
            "hedging": hedging,
        })

    return {
        "modules": modules,
        "wordUpgrades": word_upgrades,
        "sixPatterns": six_patterns,
    }


# Stable legacy ID prefix map so reordering topics by exam frequency never breaks user localStorage progress
LEGACY_ID_MAP = {
    "科技AI与数字素养": 1,
    "独立学习与个人成长": 2,
    "大学教育与职业发展": 3,
    "人际沟通与团队亲情": 4,
    "心理健康与现代生活": 5,
    "城市化环保与可持续发展": 6,
    "传统文化与全球化": 7,
    "社会治理人口与青年责任": 8,
    "经济消费与商业创新": 9,
    "名言哲理与万能思辨库": 10,
}

TOPIC_PREDICTION_META = {
    "独立学习与个人成长": {"hits": "近6年7次", "prob": "96%", "tag": "🔥 必背头号基石", "tier": "high"},
    "科技AI与数字素养": {"hits": "近6年5次", "prob": "95%", "tag": "🔥 时代头号风口", "tier": "high"},
    "大学教育与职业发展": {"hits": "近6年5次", "prob": "92%", "tag": "🔥 连续高频命中", "tier": "high"},
    "人际沟通与团队亲情": {"hits": "近6年5次", "prob": "86%", "tag": "⭐ 稳定高频赛道", "tier": "mid"},
    "社会治理人口与青年责任": {"hits": "近6年4次", "prob": "85%", "tag": "⭐ 强势上升赛道", "tier": "mid"},
    "心理健康与现代生活": {"hits": "空窗3年", "prob": "84%", "tag": "⚡ 轮动反弹押题", "tier": "surge"},
    "城市化环保与可持续发展": {"hits": "近6年3次", "prob": "82%", "tag": "⭐ 译写双热赛道", "tier": "mid"},
    "传统文化与全球化": {"hits": "翻译第1", "prob": "写78%/译98%", "tag": "🏆 翻译必背榜首", "tier": "trans"},
    "经济消费与商业创新": {"hits": "轮考常青", "prob": "76%", "tag": "📌 创新消费常青", "tier": "base"},
    "名言哲理与万能思辨库": {"hits": "突袭兜底", "prob": "74%", "tag": "🛡️ 防突袭保命域", "tier": "base"},
}


def parse_topic_file(path: Path, idx: int) -> dict:
    text = path.read_text(encoding="utf-8")
    title_m = re.search(r"^#\s+(.+)$", text, re.M)
    full_title = title_m.group(1).strip() if title_m else path.stem
    short_title = re.sub(r"^\d+_", "", path.stem)
    stable_id_num = LEGACY_ID_MAP.get(short_title, idx)
    pred_meta = TOPIC_PREDICTION_META.get(short_title, {"hits": "高频", "prob": "80%", "tag": "核心主题", "tier": "mid"})
    heat_m = re.search(r"\*\*命题热度\*\*：(.+)", text)
    heat = heat_m.group(1).strip() if heat_m else "★★★★★"
    pred_m = re.search(r"\*\*下场押题预测\*\*：(.+)", text)
    predict_note = pred_m.group(1).strip() if pred_m else ""

    secs = split_sections_h2(text)
    sec_map = {}
    for k, v in secs.items():
        for num in ["一", "二", "三", "四", "五", "六", "七"]:
            if k.startswith(f"{num}、"):
                sec_map[num] = (k, v)

    # Sec 1: trends & prompts
    trends = [l.strip() for l in sec_map.get("一", ("", ""))[1].splitlines() if l.strip()]

    # Sec 2: Collocations table
    collocations = []
    sec2_body = sec_map.get("二", ("", ""))[1]
    for ci, cols in enumerate(parse_table_rows(sec2_body)[1:], 1):
        if len(cols) >= 3:
            collocations.append({
                "id": f"t{stable_id_num:02d}_c{ci:02d}",
                "en": strip_bold_italic(cols[0]),
                "zh": cols[1],
                "ex": strip_bold_italic(cols[2]),
            })

    # Sec 3: 4D Arguments / Frameworks (supports bullet blocks OR table frameworks like Topic 10)
    arguments = []
    sec3_body = sec_map.get("三", ("", ""))[1]
    if "|" in sec3_body and not re.search(r"(?m)^\*\s+\*\*【", sec3_body):
        for cols in parse_table_rows(sec3_body)[1:]:
            if len(cols) >= 3:
                arguments.append({
                    "dimension": strip_bold_italic(cols[0]),
                    "points": [f"**核心破题立论**：{cols[1]}", f"**14分辩证限定**：{cols[2]}"],
                })
    else:
        arg_blocks = re.split(r"(?m)^(?=\*\s+\*\*【|###\s+)", sec3_body)
        for ab in arg_blocks:
            ab = ab.strip()
            if not ab:
                continue
            first_line, *rest = ab.splitlines()
            head = strip_bold_italic(re.sub(r"^(\*\s+|###\s+)", "", first_line)).strip("【】")
            pts = [r.strip() for r in rest if r.strip()]
            if head and pts:
                arguments.append({"dimension": head, "points": pts})

    # Sec 4: 9 High-Scoring Sentences
    sentences = []
    sec4_body = sec_map.get("四", ("", ""))[1]
    sent_blocks = re.split(r"(?m)^(?=\d+\.\s+\*\*【)", sec4_body)
    for si, sb in enumerate(sent_blocks, 1):
        sb = sb.strip()
        if not sb or not re.match(r"^\d+\.\s+\*\*【", sb):
            continue
        lines = [l.strip() for l in sb.splitlines() if l.strip()]
        tag_m = re.search(r"【([^】]+)】", lines[0])
        tag = tag_m.group(1).strip() if tag_m else f"高分句 {si}"
        en, zh, note = "", "", ""
        for ln in lines[1:]:
            if ln.startswith("*★亮点*") or ln.startswith("★亮点") or "亮点" in ln[:10]:
                note = re.sub(r"^\*?★?亮点\*?[:：]\s*", "", ln).strip()
            elif ln.startswith("（") and ln.endswith("）"):
                zh = ln[1:-1].strip()
            elif not en:
                en = strip_bold_italic(ln)
            elif not zh:
                zh = ln.strip("（）")
        if en:
            sentences.append({
                "id": f"t{stable_id_num:02d}_s{len(sentences)+1:02d}",
                "tag": tag,
                "en": en,
                "zh": zh,
                "note": note,
            })

    # Sec 5: Modern Evidence
    evidence = []
    sec5_body = sec_map.get("五", ("", ""))[1]
    ev_blocks = re.split(r"(?m)^(?=\d+\.\s+\*\*)", sec5_body)
    for eb in ev_blocks:
        eb = eb.strip()
        if not eb or not re.match(r"^\d+\.\s+\*\*", eb):
            continue
        lines = [l.strip() for l in eb.splitlines() if l.strip()]
        t_m = re.match(r"^\d+\.\s+\*\*([^*]+)\*\*", lines[0])
        ev_title = t_m.group(1).strip() if t_m else lines[0]
        ev_text = " ".join(strip_bold_italic(l) for l in lines[1:])
        evidence.append({"title": ev_title, "text": ev_text})

    # Sec 6: 14-Point Model Essay + Dissection
    sec6_body = sec_map.get("六", ("", ""))[1]
    prompt_lines = []
    essay_paras = []
    word_count = ""
    dissection = []
    in_dissect = False
    for ln in sec6_body.splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith("### "):
            in_dissect = True
            continue
        if in_dissect:
            if s.startswith("* "):
                dissection.append(s[2:].strip())
        elif s.startswith(">"):
            content = s.lstrip(">").strip()
            if not content:
                continue
            wc_m = re.match(r"^\*\((\d+\s*words?)\)\*$", content, re.I)
            if wc_m:
                word_count = wc_m.group(1)
            else:
                essay_paras.append(content)
        else:
            prompt_lines.append(s)

    # Sec 7: Topic Translation Terms & Drills
    sec7_heading, sec7_body = sec_map.get("七", ("翻译联动", ""))
    trans_terms = []
    trans_drills = []
    term_sec = re.split(r"(?m)^### 高难度", sec7_body)[0]
    for cols in parse_table_rows(term_sec)[1:]:
        for j in range(0, len(cols) - 1, 2):
            if cols[j] and cols[j + 1]:
                trans_terms.append({
                    "id": f"t{stable_id_num:02d}_tr{len(trans_terms)+1:02d}",
                    "zh": strip_bold_italic(cols[j]),
                    "en": strip_bold_italic(cols[j + 1]),
                })
    drill_parts = re.split(r"(?m)^### 高难度.*", sec7_body)
    if len(drill_parts) > 1:
        d_blocks = re.split(r"(?m)^(?=\d+\.\s+\*\*原文\*\*)", drill_parts[1])
        for db in d_blocks:
            db = db.strip()
            if not db or not re.match(r"^\d+\.\s+\*\*原文\*\*", db):
                continue
            zh_m = re.search(r"\*\*原文\*\*：(.+)", db)
            an_m = re.search(r"\*\*拆解\*\*：(.+)", db)
            en_m = re.search(r"\*\*译文\*\*：(.+)", db)
            if zh_m and en_m:
                trans_drills.append({
                    "zh": zh_m.group(1).strip(),
                    "analysis": an_m.group(1).strip() if an_m else "",
                    "en": strip_bold_italic(en_m.group(1)),
                })

    return {
        "id": path.stem,
        "index": idx,
        "stableId": stable_id_num,
        "shortTitle": short_title,
        "title": full_title,
        "heat": heat,
        "examHits": pred_meta["hits"],
        "predictProb": pred_meta["prob"],
        "predictTag": pred_meta["tag"],
        "predictTier": pred_meta["tier"],
        "predictNote": predict_note,
        "trends": trends,
        "collocations": collocations,
        "arguments": arguments,
        "sentences": sentences,
        "evidence": evidence,
        "essay": {
            "prompt": "\n".join(prompt_lines),
            "paragraphs": essay_paras,
            "wordCount": word_count,
            "dissection": dissection,
        },
        "translationTitle": sec7_heading,
        "translations": trans_terms,
        "translationDrills": trans_drills,
    }


def parse_translation_03(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    secs = split_sections_h2(text)
    techniques = []
    themes = []
    patterns = []
    passages = []

    for h, body in secs.items():
        if h.startswith("一、"):
            for b in re.split(r"(?m)^### ", body)[1:]:
                lines = b.strip().splitlines()
                techniques.append({
                    "title": lines[0].strip(),
                    "lines": [l.strip() for l in lines[1:] if l.strip()],
                })
        elif h.startswith("二、"):
            for b in re.split(r"(?m)^### ", body)[1:]:
                lines = b.strip().splitlines()
                t_name = lines[0].strip()
                terms = []
                for cols in parse_table_rows("\n".join(lines[1:]))[1:]:
                    for j in range(0, len(cols) - 1, 2):
                        if cols[j] and cols[j + 1]:
                            terms.append({"zh": strip_bold_italic(cols[j]), "en": strip_bold_italic(cols[j + 1])})
                themes.append({"title": t_name, "terms": terms})
        elif h.startswith("三、"):
            for m in re.finditer(r"^\d+\.\s+\*\*([^*]+)\*\*：(.+)$", body, re.M):
                patterns.append({
                    "id": f"tp_{len(patterns)+1:02d}",
                    "label": m.group(1).strip(),
                    "en": strip_bold_italic(m.group(2)),
                })
        elif h.startswith("四、"):
            for b in re.split(r"(?m)^### ", body)[1:]:
                lines = b.strip().splitlines()
                p_title = lines[0].strip()
                rest = "\n".join(lines[1:])
                zh_m = re.search(r">\s*\*\*中文原文\*\*：\s*\n>\s*(.+)", rest)
                an_m = re.search(r"\*\*拆解思路\*\*：(.+)", rest)
                en_m = re.search(r"\*\*高分参考译文\*\*：\s*\n\s*>\s*(.+)", rest)
                if zh_m and en_m:
                    passages.append({
                        "title": p_title,
                        "zh": zh_m.group(1).strip(),
                        "analysis": an_m.group(1).strip() if an_m else "",
                        "en": en_m.group(1).strip(),
                    })

    return {
        "techniques": techniques,
        "themes": themes,
        "patterns": patterns,
        "passages": passages,
    }


def parse_sprint48_04(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    secs = split_sections_h2(text)
    golden24 = []
    outlines = []
    hot40 = []
    checklist = []

    for h, body in secs.items():
        if h.startswith("一、"):
            for b in re.split(r"(?m)^### ", body)[1:]:
                lines = b.strip().splitlines()
                g_title = lines[0].strip()
                sents = []
                for ln in lines[1:]:
                    m = re.match(r"^(\d+)\.\s+(.+)$", ln.strip())
                    if m:
                        raw = m.group(2).strip()
                        lbl_m = re.match(r"^\*\*([^*]+)\*\*：(.+)$", raw)
                        if lbl_m:
                            sents.append({"num": int(m.group(1)), "label": lbl_m.group(1), "en": strip_bold_italic(lbl_m.group(2))})
                        else:
                            sents.append({"num": int(m.group(1)), "label": "", "en": strip_bold_italic(raw)})
                golden24.append({"group": g_title, "sentences": sents})
        elif h.startswith("二、"):
            for cols in parse_table_rows(body)[1:]:
                if len(cols) >= 3:
                    outlines.append({
                        "topic": strip_bold_italic(cols[0]),
                        "collocs": [c.strip(" `") for c in cols[1].split(",")],
                        "angle": cols[2],
                    })
        elif h.startswith("三、"):
            for m in re.finditer(r"^\*\s+\*\*([^*]+)\*\*：(.+)$", body, re.M):
                cat = m.group(1).strip()
                pairs = []
                for chunk in m.group(2).split("·"):
                    pm = re.search(r"`([^`]+)`（([^）]+)）", chunk)
                    if pm:
                        pairs.append({"en": pm.group(1).strip(), "zh": pm.group(2).strip()})
                hot40.append({"category": cat, "pairs": pairs})
        elif h.startswith("四、"):
            for m in re.finditer(r"^-\s+\[\s*\]\s+\*\*([^*]+)\*\*：(.+)$", body, re.M):
                checklist.append({"title": m.group(1).strip(), "detail": m.group(2).strip()})

    return {
        "golden24": golden24,
        "outlines": outlines,
        "hot40": hot40,
        "checklist": checklist,
    }


def build(check_only: bool = False) -> bool:
    topic_dir = DOCS_DIR / "02_全覆盖十大主题语料库"
    topic_files = sorted(topic_dir.glob("*.md"))
    if len(topic_files) != 10:
        print(f"ERROR: expected 10 topic files, found {len(topic_files)}")
        return False

    guide00 = parse_guide_00(DOCS_DIR / "00_评分标准与反模板避坑指南.md")
    phrase01 = parse_phrasebank_01(DOCS_DIR / "01_学术功能句型与短语库.md")
    topics = [parse_topic_file(p, i) for i, p in enumerate(topic_files, 1)]
    trans03 = parse_translation_03(DOCS_DIR / "03_六级段落翻译冲刺总攻.md")
    sprint04 = parse_sprint48_04(DOCS_DIR / "04_考前48小时速查一页纸.md")

    # Sanity checks
    errors = []
    if len(guide00["upgrades"]) < 15:
        errors.append(f"Expected 15 anti-cliche upgrades, got {len(guide00['upgrades'])}")
    if len(phrase01["modules"]) < 7:
        errors.append(f"Expected 7 phrasebank modules, got {len(phrase01['modules'])}")
    for t in topics:
        if len(t["collocations"]) < 20:
            errors.append(f"{t['id']}: collocations={len(t['collocations'])} (<20)")
        if len(t["sentences"]) < 9:
            errors.append(f"{t['id']}: sentences={len(t['sentences'])} (<9)")
        if len(t["essay"]["paragraphs"]) < 3:
            errors.append(f"{t['id']}: essay paragraphs={len(t['essay']['paragraphs'])} (<3)")
        if len(t["translations"]) < 10:
            errors.append(f"{t['id']}: translations={len(t['translations'])} (<10)")
        if len(t["translationDrills"]) < 2:
            errors.append(f"{t['id']}: translationDrills={len(t['translationDrills'])} (<2)")
    if len(trans03["passages"]) < 3:
        errors.append(f"Expected 3 full translation passages, got {len(trans03['passages'])}")

    total_collocs = sum(len(t["collocations"]) for t in topics)
    total_sents = sum(len(t["sentences"]) for t in topics)
    total_trans = sum(len(t["translations"]) for t in topics)
    total_drills = sum(len(t["translationDrills"]) for t in topics)
    total_g24 = sum(len(g["sentences"]) for g in sprint04["golden24"])
    total_t03_terms = sum(len(x["terms"]) for x in trans03["themes"])

    print(
        f"PARSED: 10 topics | {total_collocs} collocations | {total_sents} golden sentences | "
        f"10 model essays | {total_trans}+{total_t03_terms} translation terms | {total_drills} sentence drills + "
        f"{len(trans03['passages'])} full passages | {len(guide00['upgrades'])} upgrades | {total_g24} sprint-48 bricks"
    )

    if errors:
        print("VALIDATION ERRORS:")
        for e in errors:
            print("  -", e)
        return False

    if check_only:
        print("CHECK PASSED!")
        return True

    payload = {
        "generatedAt": "2026-12-08",
        "stats": {
            "topics": len(topics),
            "collocations": total_collocs,
            "sentences": total_sents,
            "essays": len(topics),
            "topicTranslations": total_trans,
            "coreTranslations": total_t03_terms,
            "upgrades": len(guide00["upgrades"]),
            "golden24": total_g24,
        },
        "guide": guide00,
        "phrasebank": phrase01,
        "topics": topics,
        "translationArena": trans03,
        "sprint48": sprint04,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "writing_corpus.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "writing_corpus_bundle.js").write_text(
        "window.CET6_WRITING_STUDIO = " + json.dumps(payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    print("WRITING STUDIO BUNDLE BUILT SUCCESSFULLY!")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compile CET-6 writing & translation corpus.")
    parser.add_argument("--check", action="store_true", help="Validate without writing files.")
    args = parser.parse_args()
    if not build(check_only=args.check):
        raise SystemExit(1)
