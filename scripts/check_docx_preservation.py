#!/usr/bin/env python3
"""Conservative preservation, Fact Lock & hygiene checker for edited Russian academic .docx files.

Verifies OMML equations (m:oMath), footnote references, drawings, tables, table numbers,
bracket citations [1]..[N], Fact Lock (years/percentages/decimals), and flags DOCX hygiene
issues (invisible zero-width chars, mixed Cyrillic/Latin homoglyphs, U+2011, double spaces,
python-docx metadata, stray LaTeX commands). Zero third-party dependencies.
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

LATEX_LEAK_RE = re.compile(r"(?:\\(?:leq|geq|gg|ll|approx|cdot|alpha|beta|gamma|sigma|Delta|frac|sum|int)\b|\$\$)")
MIXED_SCRIPT_WORD_RE = re.compile(r"\b(?=[A-Za-zА-Яа-яЁё]*[А-Яа-яЁё])(?=[A-Za-zА-Яа-яЁё]*[A-Za-z])[A-Za-zА-Яа-яЁё]{3,}\b")
INVISIBLE_CHARS = {
    "\u200b": "ZWSP",
    "\u200c": "ZWNJ",
    "\u200d": "ZWJ",
    "\ufeff": "BOM",
    "\u00ad": "SHY",
    "\u2060": "WJ",
    "\u2011": "U+2011",
}


def extract_math_text(el: ET.Element) -> str:
    return "".join(t.text for t in el.iter(f"{M_NS}t") if t.text).strip()


def extract_docx_state(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        doc_tree = ET.fromstring(z.read("word/document.xml"))
        fn_tree = ET.fromstring(z.read("word/footnotes.xml")) if "word/footnotes.xml" in names else None
        core_xml = z.read("docProps/core.xml").decode("utf-8", errors="replace") if "docProps/core.xml" in names else ""

    body = doc_tree.find(f"{W_NS}body")
    assert body is not None, f"Missing w:body in {path}"

    maths_txt = [extract_math_text(om) for om in body.iter(f"{M_NS}oMath")]

    fn_refs = [
        ref.get(f"{W_NS}id")
        for ref in body.iter(f"{W_NS}footnoteReference")
        if ref.get(f"{W_NS}id") not in ("-1", "0", None)
    ]
    fn_defs = []
    if fn_tree is not None:
        for fn in fn_tree.findall(f"{W_NS}footnote"):
            fid = fn.get(f"{W_NS}id")
            if fid not in ("-1", "0", None):
                fn_defs.append(fid)

    drawings = list(body.iter(f"{W_NS}drawing"))
    tables = list(body.iter(f"{W_NS}tbl"))
    table_numbers: list[list[str]] = []
    for tbl in tables:
        txt = " ".join(t.text for t in tbl.iter(f"{W_NS}t") if t.text)
        table_numbers.append(re.findall(r"\d+(?:[.,]\d+)?", txt))

    plain_paras = []
    for p in body.iter(f"{W_NS}p"):
        t = "".join(x.text for x in p.iter() if x.tag in (f"{W_NS}t", f"{M_NS}t") and x.text)
        if t.strip():
            plain_paras.append(t)
    full_text = "\n".join(plain_paras)

    cited_nums: set[int] = set()
    for grp in re.findall(r"\[(\d+(?:\s*[-–—,]\s*\d+)*)\]", full_text):
        for part in re.split(r"\s*,\s*", grp):
            m_rng = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
            if m_rng:
                a, b = int(m_rng.group(1)), int(m_rng.group(2))
                if 0 < b - a <= 50:
                    cited_nums.update(range(a, b + 1))
            elif part.isdigit():
                cited_nums.add(int(part))

    years = set(re.findall(r"\b(?:19\d{2}|20\d{2})\b", full_text))
    percents = {m.replace(",", ".").replace(" ", "") for m in re.findall(r"\b\d+(?:[.,]\d+)?\s*%", full_text)}

    prose_only = "\n".join(
        "".join(x.text for x in p.iter(f"{W_NS}t") if x.text)
        for p in body.iter(f"{W_NS}p")
    )
    inv_found = {lbl: full_text.count(ch) for ch, lbl in INVISIBLE_CHARS.items() if full_text.count(ch) > 0}
    homoglyphs = sorted({
        m.group(0) for m in MIXED_SCRIPT_WORD_RE.finditer(prose_only)
        if not (len(m.group(0)) <= 3 and re.match(r"^[a-zA-Z][А-Яа-яЁё]{1,2}$", m.group(0)))
        and not re.match(r"^[А-ЯЁ]{2,}[a-z]$", m.group(0))
    })

    hygiene = {
        "invisible": inv_found,
        "homoglyphs": homoglyphs,
        "em_dashes": prose_only.count("\u2014"),
        "double_spaces": len(re.findall(r" {2,}", full_text)),
        "python_docx_meta": "python-docx" in core_xml.lower(),
        "latex_leaks": LATEX_LEAK_RE.findall(full_text),
    }

    media_files = sorted(n for n in names if n.startswith("word/media/"))
    word_count = len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", full_text))

    return {
        "maths_txt": maths_txt,
        "fn_refs": fn_refs,
        "fn_defs": fn_defs,
        "drawings_count": len(drawings),
        "media_files": media_files,
        "tables_count": len(tables),
        "table_numbers": table_numbers,
        "cited_nums": sorted(cited_nums),
        "years": years,
        "percents": percents,
        "word_count": word_count,
        "hygiene": hygiene,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    args = parser.parse_args()

    try:
        st_b = extract_docx_state(args.before)
        st_a = extract_docx_state(args.after)
    except Exception as exc:
        print(f"Ошибка чтения DOCX: {exc}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []

    print(f"Сравнение DOCX: {args.before.name} -> {args.after.name}")
    delta_w = st_a["word_count"] - st_b["word_count"]
    pct_w = (100.0 * delta_w / st_b["word_count"]) if st_b["word_count"] else 0.0
    print(f"  Слов: {st_b['word_count']} -> {st_a['word_count']} ({delta_w:+d}, {pct_w:+.1f}%)")

    if st_b["maths_txt"] == st_a["maths_txt"]:
        print(f"  [OK] Формулы m:oMath: сохранены все {len(st_a['maths_txt'])} шт.")
    else:
        errors.append(f"Изменились формулы m:oMath: было {len(st_b['maths_txt'])}, стало {len(st_a['maths_txt'])}")
        diff = list(difflib.unified_diff(st_b["maths_txt"], st_a["maths_txt"], fromfile="before_math", tofile="after_math", lineterm=""))
        print("  [DIFF] Отличия в формулах m:oMath:")
        for ln in diff[:60]:
            print("   ", ln)

    if st_b["fn_refs"] == st_a["fn_refs"] and st_b["fn_defs"] == st_a["fn_defs"]:
        print(f"  [OK] Сноски: сохранены все {len(st_a['fn_refs'])} ссылок / {len(st_a['fn_defs'])} определений.")
    else:
        errors.append(f"Изменились сноски: refs {st_b['fn_refs']} -> {st_a['fn_refs']}, defs {st_b['fn_defs']} -> {st_a['fn_defs']}")

    if st_b["drawings_count"] == st_a["drawings_count"]:
        print(f"  [OK] Рисунки (w:drawing): {st_a['drawings_count']} шт. (media: {len(st_a['media_files'])})")
    else:
        errors.append(f"Изменилось число рисунков: {st_b['drawings_count']} -> {st_a['drawings_count']}")

    if st_b["tables_count"] == st_a["tables_count"]:
        if st_b["table_numbers"] == st_a["table_numbers"]:
            print(f"  [OK] Таблицы: {st_a['tables_count']} шт., все числовые значения совпадают.")
        else:
            warnings.append("Число таблиц прежнее, но изменились числа внутри таблиц — проверь вручную.")
    else:
        errors.append(f"Изменилось число таблиц: {st_b['tables_count']} -> {st_a['tables_count']}")

    if st_b["cited_nums"] == st_a["cited_nums"]:
        print(f"  [OK] Библиографические ссылки [...]: {len(st_a['cited_nums'])} уникальных номеров сохранены.")
    else:
        missing = sorted(set(st_b["cited_nums"]) - set(st_a["cited_nums"]))
        added = sorted(set(st_a["cited_nums"]) - set(st_b["cited_nums"]))
        warnings.append(f"Изменился набор ссылок [...]: пропали={missing}, добавлены={added}")

    lost_years = sorted(st_b["years"] - st_a["years"])
    lost_pcts = sorted(st_b["percents"] - st_a["percents"])
    if not lost_years and not lost_pcts:
        print(f"  [OK] Fact Lock: все годы ({len(st_b['years'])}) и проценты ({len(st_b['percents'])}) сохранены.")
    else:
        if lost_years:
            warnings.append(f"Fact Lock — пропали годы: {lost_years}")
        if lost_pcts:
            warnings.append(f"Fact Lock — пропали проценты: {lost_pcts}")

    hyg = st_a["hygiene"]
    if hyg["invisible"]:
        warnings.append(f"Найдены невидимые/спецсимволы: {hyg['invisible']}")
    if hyg["homoglyphs"]:
        warnings.append(f"Смешанные кириллица+латиница (гомоглифы!): {hyg['homoglyphs'][:10]}")
    if hyg["em_dashes"]:
        warnings.append(f"Найдены длинные тире — (U+2014): {hyg['em_dashes']} шт. (замени на запятую/двоеточие/точку или короткое тире – U+2013).")
    if hyg["double_spaces"]:
        warnings.append(f"Найдены двойные пробелы: {hyg['double_spaces']} шт.")
    if hyg["python_docx_meta"]:
        warnings.append("В docProps/core.xml остался маркер 'python-docx' — очисти метаданные.")
    if hyg["latex_leaks"]:
        warnings.append(f"Похоже на утечку LaTeX в текст DOCX: {hyg['latex_leaks'][:8]}")

    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [ERR]  {e}")

    if not errors and not warnings:
        print("ИТОГ: все охраняемые элементы и Fact Lock сохранены, замечаний по гигиене нет.")
    elif not errors:
        print("ИТОГ: охраняемые элементы сохранены, но есть предупреждения (см. [WARN]).")
    else:
        print("ИТОГ: обнаружены расхождения в охраняемых элементах (см. [ERR]).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
