#!/usr/bin/env python3
"""Style, AI-pattern, hygiene & Fact Lock auditor for Russian academic texts (.docx, .tex, .md, .txt).

Runs two complementary passes:
  1. Fast zero-dependency deterministic audit (0-100 cleanliness score):
     - Russian academic AI patterns (content inflation, EN->RU calques, copula avoidance,
       trailing participial summaries, bureaucracy, verbal-noun & genitive chains,
       negative parallelisms, outline paragraphs, chatbot artifacts, vague attributions);
     - Math-aware punctuation & rhythm metrics (textual em-dash density, non-math
       parentheses density, sentence-length burstiness CV, repetitive openers);
     - Antiplagiat hygiene (invisible zero-width/soft-hyphen chars, mixed Cyrillic/Latin
       homoglyphs inside words, U+2011, double spaces, stray LaTeX leaks);
     - Automatic Fact Lock diff (citations, years, key numbers) when --compare is used.
  2. Optional --neural pass using locally cached Russian classifiers (bert, mini-frida, ruatd).
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

STOP_HEADINGS = {
    "литература",
    "список литературы",
    "список использованных источников",
    "список использованной литературы",
    "библиографический список",
    "references",
    "информация об авторах",
    "information about the authors",
    "контрольные вопросы по материалам реферата",
}

# (category, regex, weight)
AI_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    ("вводная-пустышка", re.compile(
        r"\b(?:важно отметить|следует подчеркнуть|стоит отметить|необходимо отметить|следует отметить|нельзя не отметить|несомненно,?\s+что)\b", re.I
    ), 1.5),
    ("штамп-вывод", re.compile(
        r"\b(?:таким образом,?\s+можно сделать вывод|подводя итог(?:и)?|проведённ\w+\s+(?:исследование|рассмотрение|анализ)\s+позволяет\s+(?:сделать|подвести)|дальнейшие исследования откроют новые горизонты)\b", re.I
    ), 2.2),
    ("псевдозначимость", re.compile(
        r"\b(?:в современном мире|на сегодняшний день|в современных условиях|имеет первостепенное значение|играет (?:ключевую|важнейшую|решающую) роль|фундаментальное значение|мощный инструмент|уникальн\w+\s+(?:возможност\w+|методологическ\w+)|исключительно актуальн\w+|ключевая веха)\b", re.I
    ), 2.0),
    ("англ-калька", re.compile(
        r"\b(?:глубоко погрузиться|ландшафт исследований|цифров\w+\s+ландшафт|проливает свет на|служит свидетельством|навигаци\w+\s+по\s+сложност|бесшовн\w+\s+интеграци|критически важно|выходит далеко за рамки|невозможно переоценить|переоценить сложно|привносит ясность|в конечном счёте|в конце концов)\b", re.I
    ), 1.8),
    ("избегание-связки", re.compile(
        r"\b(?:выступает в качестве|служит инструментом|является одним из основных инструментов|представляет собой\s+(?:мощный|уникальный|ключевой|важный|методологическ\w+)|служит наглядной иллюстрацией|имеет место быть)\b", re.I
    ), 1.5),
    ("канцелярит", re.compile(
        r"\b(?:в рамках данного|в контексте данного|в целях повышения|осуществляется\s+(?:проведение|выполнение|анализ|оценка|расчёт)|производится\s+(?:осуществление|выполнение|проведение)|в соответствии с вышеизложенным)\b", re.I
    ), 1.5),
    ("дееприч-хвост", re.compile(
        r",\s+(?:тем самым\s+)?(?:подчёркивая|обеспечивая|демонстрируя|отражая|свидетельствуя|создавая|формируя)\s+(?:важность|значимость|более глубокое|общую эффективность|комплексн\w+)[^.!?]{0,70}[.!?]", re.I
    ), 1.8),
    ("параллелизм", re.compile(
        r"\b(?:не только\b[^.!?;]{3,90}\bно и|не просто\b[^.!?;]{3,70}\bа\b|не столько\b[^.!?;]{3,70}\bсколько)\b", re.I
    ), 1.0),
    ("абзац-оглавление", re.compile(
        r"(?:в\s+первой\s+главе|в\s+первом\s+разделе).{10,260}(?:во\s+второй\s+главе|во\s+втором\s+разделе)", re.I | re.S
    ), 2.5),
    ("артефакт-чатбота", re.compile(
        r"\b(?:ниже представлен\w*|давайте рассмотрим|надеюсь,?\s+это поможет|простыми словами|иными словами,?\s+проще говоря|грубо говоря)\b", re.I
    ), 1.6),
    ("расплывчатая-атрибуция", re.compile(
        r"\b(?:ряд исследователей отмечает|многие авторы указывают|эксперты сходятся во мнении)\b(?![^.!?]{0,60}\[\d)", re.I
    ), 1.4),
]

VERBAL_NOUN_CHAIN = re.compile(
    r"(?:\b[а-яё]{5,}(?:ени[еяюям]|ани[еяюям]|ост[ьией]|аци[ияю]|изаци[ияю])\b[\s,]+){3,}",
    re.I,
)
GENITIVE_CHAIN = re.compile(
    r"(?:\b[а-яё]{5,}(?:ия|ости|ения|ания|овки|ики|оров|аров|ов|ей|ых|их)\b\s+){4,}",
    re.I,
)
DANNYI_RE = re.compile(r"\bданн(?:ый|ая|ое|ые|ого|ой|ому|ым|ых|ыми)\b", re.I)

INVISIBLE_CHARS = {
    "\u200b": "ZWSP(U+200B)",
    "\u200c": "ZWNJ(U+200C)",
    "\u200d": "ZWJ(U+200D)",
    "\ufeff": "BOM(U+FEFF)",
    "\u00ad": "SHY(U+00AD)",
    "\u2060": "WJ(U+2060)",
    "\u2011": "NBHYPHEN(U+2011)",
}

LATEX_LEAK_RE = re.compile(r"(?:\\(?:leq|geq|gg|ll|approx|cdot|alpha|beta|gamma|sigma|Delta|frac|sum|int)\b|\$[A-Za-z0-9\\])")
MIXED_SCRIPT_WORD_RE = re.compile(r"\b(?=[A-Za-zА-Яа-яЁё]*[А-Яа-яЁё])(?=[A-Za-zА-Яа-яЁё]*[A-Za-z])[A-Za-zА-Яа-яЁё]{3,}\b")

# Ignore obvious technical abbreviations that legitimately mix letters (rare without hyphen)
ALLOWED_MIXED = {"pH", "mД", "мД"}

GENRE_WEIGHTS = {
    "article": {"cliche": 1.15, "dash_limit": 4.5, "paren_limit": 3.0, "cv_target": 0.35},
    "thesis": {"cliche": 1.00, "dash_limit": 5.5, "paren_limit": 3.8, "cv_target": 0.33},
    "report": {"cliche": 0.90, "dash_limit": 5.5, "paren_limit": 4.0, "cv_target": 0.30},
}

DEFAULT_NEURAL_MODELS = [
    ("bert", "toiletsandpaper/russian-ai-text-detector-bert", None),
    ("mini-frida", "toiletsandpaper/russian-ai-text-detector-mini-frida", None),
    ("ruatd", "orzhan/ruroberta-ruatd-binary", "ai-forever/ruRoberta-large"),
]


@dataclass
class Section:
    title: str
    paragraphs: list[str] = field(default_factory=list)


def is_section_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 130:
        return False
    if s.endswith(".") and not re.match(r"^\d+(\.\d+)*\.\s+\S", s):
        return False
    low = s.lower()
    if low in {"введение", "заключение", "выводы", "аннотация"} or low in STOP_HEADINGS:
        return True
    if re.match(r"^(?:глава\s+\d+|\d+(?:\.\d+){0,2}\.?)\s+[А-ЯЁA-Z]", s):
        return True
    if s.startswith("#"):
        return True
    return False


def strip_tex_for_prose(raw: str) -> list[Section]:
    text = re.sub(r"(?<!\\)%.*", "", raw)
    m_doc = re.search(r"\\begin\{document\}(.*)\\end\{document\}", text, re.S)
    if m_doc:
        text = m_doc.group(1)
    for env in (
        "verbatim", "lstlisting", "minted", "thebibliography",
        "equation", "equation*", "align", "align*", "gather", "gather*",
        "multline", "multline*", "tabular", "table", "figure",
    ):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = re.sub(r"\\\[.*?\\\]|\$\$.*?\$\$", " [формула] ", text, flags=re.S)
    text = re.sub(r"(?<!\\)\$[^$]+\$", " x ", text)

    sections: list[Section] = [Section("Основной текст")]
    parts = re.split(r"\\(?:chapter|section|subsection|subsubsection)\*?\{([^}]*)\}", text)
    if len(parts) > 1:
        sections = []
        if parts[0].strip():
            sections.append(Section("Вступление", _split_tex_paras(parts[0])))
        for i in range(1, len(parts), 2):
            title = _clean_tex_inline(parts[i])
            if title.lower() in STOP_HEADINGS:
                break
            paras = _split_tex_paras(parts[i + 1])
            if paras:
                sections.append(Section(title, paras))
    else:
        sections[0].paragraphs = _split_tex_paras(text)
    return [s for s in sections if s.paragraphs]


def _clean_tex_inline(s: str) -> str:
    s = re.sub(r"\\(?:cite|ref|eqref|label|footnote|textbf|textit|emph)\*?(?:\[[^\]]*\])?\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", s)
    s = s.replace("{", "").replace("}", "").replace("~", " ")
    return re.sub(r"\s+", " ", s).strip()


def _split_tex_paras(chunk: str) -> list[str]:
    return [cleaned for block in re.split(r"\n\s*\n", chunk) if len(cleaned := _clean_tex_inline(block)) >= 40]


def extract_docx_sections(path: Path, include_all: bool = False) -> tuple[list[Section], str]:
    with zipfile.ZipFile(path) as z:
        tree = ET.fromstring(z.read("word/document.xml"))
    body = tree.find(f"{W_NS}body")
    if body is None:
        return [], ""

    raw_paras: list[str] = []
    for el in body:
        if el.tag != f"{W_NS}p":
            continue
        txt = "".join(t.text for t in el.iter() if t.tag in (f"{W_NS}t", f"{M_NS}t") and t.text).strip()
        if txt:
            raw_paras.append(txt)

    full_raw = "\n".join(raw_paras)
    sections: list[Section] = []
    cur = Section("Основной текст")
    started = include_all

    for p in raw_paras:
        low = p.strip().lower().rstrip(".")
        if not include_all and low in STOP_HEADINGS:
            break
        if not started:
            if low.startswith("введение") or re.match(r"^1[\.\s]+\S", p) or len(p) > 220:
                started = True
            else:
                continue
        if is_section_heading(p):
            if cur.paragraphs:
                sections.append(cur)
            cur = Section(p.strip().lstrip("#").strip())
        elif re.match(r"^(?:рисунок|рис\.|таблица)\s+\d+", low):
            continue
        elif len(p) >= 35:
            cur.paragraphs.append(p)
    if cur.paragraphs:
        sections.append(cur)
    return sections, full_raw


def extract_plain_sections(path: Path, include_all: bool = False) -> tuple[list[Section], str]:
    raw = path.read_text(encoding="utf-8")
    sections: list[Section] = []
    cur = Section("Основной текст")
    for block in re.split(r"\n\s*\n", raw):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first_low = lines[0].lstrip("#").strip().lower().rstrip(".")
        if not include_all and first_low in STOP_HEADINGS:
            break
        if is_section_heading(lines[0]):
            if cur.paragraphs:
                sections.append(cur)
            cur = Section(lines[0].lstrip("#").strip())
            body_lines = lines[1:]
        else:
            body_lines = lines
        for ln in body_lines:
            if ln.startswith("|") or re.match(r"^(?:рисунок|рис\.|таблица)\s+\d+", ln.lower()):
                continue
            if len(ln) >= 35:
                cur.paragraphs.append(ln)
    if cur.paragraphs:
        sections.append(cur)
    return sections, raw


def load_document(path: Path, include_all: bool = False) -> tuple[list[Section], str, str]:
    ext = path.suffix.lower()
    if ext == ".docx":
        secs, raw = extract_docx_sections(path, include_all=include_all)
        return secs, raw, "docx"
    if ext == ".tex":
        raw = path.read_text(encoding="utf-8")
        return strip_tex_for_prose(raw), raw, "tex"
    secs, raw = extract_plain_sections(path, include_all=include_all)
    return secs, raw, "plain"


def split_sentences(text: str) -> list[str]:
    t = re.sub(r"\b(т\.?\s*е|т\.?\s*д|т\.?\s*п|т\.?\s*к|др|см|рис|табл|гл|разд|п\.?\s*п|п\.?\s*н|гг|г|стр|с)\.", r"\1<DOT>", text, flags=re.I)
    t = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", t)
    sents = [s.replace("<DOT>", ".").strip() for s in re.split(r"[.!?]+(?:\s+|$)", t) if s.strip()]
    return [s for s in sents if len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", s)) >= 3]


def sent_word_counts(text: str) -> list[int]:
    return [len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", s)) for s in split_sentences(text)]


def extract_facts(text: str) -> dict[str, set[str]]:
    """Fact Lock extractor: bracket citations, 4-digit years, decimals & percentages."""
    citations: set[str] = set()
    for grp in re.findall(r"\[(\d+(?:\s*[-–—,]\s*\d+)*)\]", text):
        for part in re.split(r"\s*,\s*", grp):
            m_rng = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
            if m_rng:
                a, b = int(m_rng.group(1)), int(m_rng.group(2))
                if 0 < b - a <= 50:
                    citations.update(str(k) for k in range(a, b + 1))
            elif part.isdigit():
                citations.add(part)

    years = set(re.findall(r"\b(?:19\d{2}|20\d{2})\b", text))
    # Decimals & percentages (normalize comma -> dot for comparison)
    decimals = {m.replace(",", ".") for m in re.findall(r"\b\d+[.,]\d+\b", text)}
    percents = {m.replace(",", ".").replace(" ", "") for m in re.findall(r"\b\d+(?:[.,]\d+)?\s*%", text)}
    return {"citations": citations, "years": years, "decimals": decimals, "percents": percents}


def count_math_aware_punctuation(paragraphs: list[str], total_chars: int) -> tuple[int, float, float]:
    """Return exact count of forbidden em-dashes (U+2014), plus textual en-dashes and non-math prose parentheses per 1000 chars."""
    em_dashes = 0
    en_dashes = 0
    prose_parens = 0
    for p in paragraphs:
        em_dashes += p.count("\u2014")
        # Exclude equation legend paragraphs starting with 'где '
        if not p.lstrip().lower().startswith("где "):
            en_dashes += len(re.findall(r"(?<=\s)\u2013(?=\s)", p))
        for inner in re.findall(r"\(([^()]{3,140})\)", p):
            # Ignore figure/table/formula/citation refs like (рис. 1), (см. [2]), (1.2)
            if re.match(r"^(?:рис\.|рисунок|табл\.|таблица|см\.|разд\.|гл\.|п\.|формул|\d)", inner.strip(), re.I):
                continue
            rus_words = re.findall(r"[А-Яа-яЁё]{3,}", inner)
            if len(rus_words) >= 3:
                prose_parens += 1
    k = max(total_chars / 1000.0, 0.5)
    return em_dashes, en_dashes / k, prose_parens / k


def find_homoglyphs(text: str) -> list[str]:
    bad = []
    for m in MIXED_SCRIPT_WORD_RE.finditer(text):
        w = m.group(0)
        if w in ALLOWED_MIXED:
            continue
        # Ignore patterns like 'мД' / 'pH' or Cyrillic acronym + single Latin math subscript (e.g. ВТДk)
        if len(w) <= 3 and re.match(r"^[a-zA-Z][А-Яа-яЁё]{1,2}$", w):
            continue
        if re.match(r"^[А-ЯЁ]{2,}[a-z]$", w):
            continue
        bad.append(w)
    return sorted(set(bad))


def analyze_heuristics(sections: list[Section], raw_text: str, fmt: str, genre: str) -> dict:
    gw = GENRE_WEIGHTS[genre]
    all_paras = [(sec.title, p) for sec in sections for p in sec.paragraphs]
    plain_paras = [p for _, p in all_paras]
    all_text = "\n".join(plain_paras)
    total_chars = len(all_text)
    total_words = len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", all_text))
    k_words = max(total_words / 1000.0, 0.3)

    all_lens = sent_word_counts(all_text)
    mean_len = statistics.mean(all_lens) if all_lens else 0.0
    std_len = statistics.pstdev(all_lens) if len(all_lens) > 1 else 0.0
    cv_len = (std_len / mean_len) if mean_len > 0 else 0.0

    para_findings = []
    cliche_totals: dict[str, int] = {}
    weighted_cliche_sum = 0.0

    for idx, (sec_title, p) in enumerate(all_paras, 1):
        score = 0.0
        reasons: list[str] = []
        for cname, pat, weight in AI_PATTERNS:
            hits = pat.findall(p)
            if hits:
                score += weight * len(hits)
                weighted_cliche_sum += weight * len(hits)
                cliche_totals[cname] = cliche_totals.get(cname, 0) + len(hits)
                reasons.append(f"{cname} ({len(hits)})")
        vn_hits = VERBAL_NOUN_CHAIN.findall(p)
        if vn_hits:
            score += 1.0 * len(vn_hits)
            weighted_cliche_sum += 0.9 * len(vn_hits)
            cliche_totals["отглагольная-цепочка"] = cliche_totals.get("отглагольная-цепочка", 0) + len(vn_hits)
            reasons.append(f"отглагольная-цепочка ({len(vn_hits)})")
        gc_hits = GENITIVE_CHAIN.findall(p)
        if gc_hits:
            score += 0.9 * len(gc_hits)
            weighted_cliche_sum += 0.8 * len(gc_hits)
            cliche_totals["родительная-цепочка"] = cliche_totals.get("родительная-цепочка", 0) + len(gc_hits)
            reasons.append(f"родительная-цепочка ({len(gc_hits)})")
        em_hits = p.count("\u2014")
        if em_hits:
            score += 1.2 * em_hits
            cliche_totals["длинное-тире(—)"] = cliche_totals.get("длинное-тире(—)", 0) + em_hits
            reasons.append(f"длинное-тире(—) ({em_hits})")
        plens = sent_word_counts(p)
        if len(plens) >= 4:
            pmean = statistics.mean(plens)
            pcv = (statistics.pstdev(plens) / pmean) if pmean else 0.0
            if pcv < 0.22 and pmean >= 13:
                score += 1.2
                reasons.append(f"ровный ритм (CV={pcv:.2f}, ср.={pmean:.0f} сл.)")
        if score > 0:
            para_findings.append((score, idx, sec_title, reasons, p[:115]))

    danny_count = len(DANNYI_RE.findall(all_text))
    danny_per_kw = danny_count / k_words
    if danny_per_kw > 4.5:
        cliche_totals["избыточный-данный"] = danny_count

    em_dash_count, dash_per_kc, paren_per_kc = count_math_aware_punctuation(plain_paras, total_chars)
    if fmt == "tex":
        em_dash_count += len(re.findall(r"(?<!-)---(?!-)", raw_text))
    bold_leads = sum(1 for p in plain_paras if re.match(r"^(?:[-–•*]|\d+\.)\s+\*\*[^*]{2,45}\*\*\s*[:—–-]", p))

    # Section-level burstiness & repeated openers
    sec_reports = []
    for sec in sections:
        stxt = "\n".join(sec.paragraphs)
        slens = sent_word_counts(stxt)
        smean = statistics.mean(slens) if slens else 0.0
        scv = (statistics.pstdev(slens) / smean) if len(slens) > 1 and smean else 0.0
        openers = [re.split(r"\s+", p.strip())[0].lower().rstrip(",.:;") for p in sec.paragraphs if p.strip()]
        rep_openers = sum(1 for a, b in zip(openers, openers[1:]) if a == b and len(a) > 2)
        sec_cliches = sum(len(pat.findall(stxt)) for _, pat, _ in AI_PATTERNS)
        sec_reports.append(
            dict(
                title=sec.title,
                chars=len(stxt),
                sents=len(slens),
                mean_w=smean,
                cv=scv,
                cliches=sec_cliches,
                rep_openers=rep_openers,
            )
        )

    # Hygiene & forensics
    inv_found = {label: raw_text.count(ch) for ch, label in INVISIBLE_CHARS.items() if raw_text.count(ch) > 0}
    homoglyphs = find_homoglyphs(all_text)
    double_spaces = len(re.findall(r" {2,}", all_text))
    latex_leaks = len(LATEX_LEAK_RE.findall(all_text)) if fmt != "tex" else 0

    hygiene = {
        "invisible": inv_found,
        "homoglyphs": homoglyphs,
        "double_spaces": double_spaces,
        "latex_leaks": latex_leaks,
    }

    # Deterministic 0-100 cleanliness score
    pen_cliche = min(48.0, (weighted_cliche_sum / k_words) * 4.2 * gw["cliche"])
    pen_danny = min(6.0, max(0.0, danny_per_kw - 4.5) * 1.2)
    pen_em_dash = min(14.0, em_dash_count * 2.5)
    pen_dash = min(8.0, max(0.0, dash_per_kc - gw["dash_limit"]) * 2.0)
    pen_paren = min(7.0, max(0.0, paren_per_kc - gw["paren_limit"]) * 2.2)
    pen_cv = min(14.0, max(0.0, gw["cv_target"] - cv_len) * 65.0) if len(all_lens) >= 8 else 0.0
    pen_bold = min(6.0, max(0, bold_leads - 2) * 1.5)
    pen_hyg = min(15.0, (len(homoglyphs) * 4.0) + (sum(inv_found.values()) * 1.5) + (latex_leaks * 3.0) + min(3.0, double_spaces * 0.5))

    cleanliness = max(0, min(100, round(100.0 - (pen_cliche + pen_danny + pen_em_dash + pen_dash + pen_paren + pen_cv + pen_bold + pen_hyg))))

    return {
        "genre": genre,
        "cleanliness": cleanliness,
        "penalties": {
            "штампы/кальки": round(pen_cliche + pen_danny, 1),
            "дл.тире(—)/скобки/списки": round(pen_em_dash + pen_dash + pen_paren + pen_bold, 1),
            "ритм(CV)": round(pen_cv, 1),
            "гигиена/гомоглифы": round(pen_hyg, 1),
        },
        "sections_count": len(sections),
        "paras_count": len(all_paras),
        "total_chars": total_chars,
        "total_words": total_words,
        "sent_count": len(all_lens),
        "mean_sent_words": mean_len,
        "burstiness_cv": cv_len,
        "em_dash_count": em_dash_count,
        "dash_per_kc": dash_per_kc,
        "paren_per_kc": paren_per_kc,
        "danny_per_kw": danny_per_kw,
        "cliche_totals": cliche_totals,
        "sec_reports": sec_reports,
        "para_findings": sorted(para_findings, reverse=True),
        "hygiene": hygiene,
        "facts": extract_facts(all_text),
    }


def make_chunks(paras: list[str], target_chars: int = 1100) -> list[str]:
    chunks, buf, cur = [], [], 0
    for p in paras:
        if cur + len(p) > target_chars and buf:
            chunks.append("\n".join(buf))
            buf = [p]
            cur = len(p)
        else:
            buf.append(p)
            cur += len(p)
    if buf:
        chunks.append("\n".join(buf))
    return chunks


def run_neural_audit(sections: list[Section], model_keys: list[str], local_only: bool = True) -> dict:
    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        print(f"Не удалось импортировать torch/transformers для --neural: {exc}", file=sys.stderr)
        return {}

    all_paras = [p for sec in sections for p in sec.paragraphs]
    chunks = make_chunks(all_paras, target_chars=1100)
    total_chars = sum(len(c) for c in chunks) or 1

    def score_text(tok, mdl, ai_idx: int, text: str) -> float:
        sub_chunks = [text] if len(text) <= 1300 else make_chunks(text.splitlines(), target_chars=1100)
        probs, weights = [], []
        for ch in sub_chunks:
            if len(ch.strip()) < 30:
                continue
            inp = tok(ch, return_tensors="pt", truncation=True, max_length=512)
            with torch.no_grad():
                p_ai = torch.softmax(mdl(**inp).logits, dim=-1)[0, ai_idx].item()
            probs.append(p_ai)
            weights.append(len(ch))
        if not probs:
            return 0.0
        return sum(p * w for p, w in zip(probs, weights)) / sum(weights)

    def calibrate_ai_idx(tok, mdl) -> int:
        s_hu = "Вчера с ребятами гоняли на дачу, шашлыки подгорели, но все равно посидели душевно."
        s_ai = "В современном мире искусственный интеллект играет ключевую роль в оптимизации производственных процессов. Таким образом, внедрение данных технологий позволяет существенно повысить эффективность."
        with torch.no_grad():
            p_ai = torch.softmax(mdl(**tok(s_ai, return_tensors="pt", truncation=True, max_length=512)).logits, dim=-1)[0]
            p_hu = torch.softmax(mdl(**tok(s_hu, return_tensors="pt", truncation=True, max_length=512)).logits, dim=-1)[0]
        return 1 if (p_ai[1] - p_hu[1]) >= (p_ai[0] - p_hu[0]) else 0

    selected = [m for m in DEFAULT_NEURAL_MODELS if m[0] in model_keys]
    results: dict = {"models": {}, "para_scores": {i: {} for i in range(len(all_paras))}}

    for key, mid, tid in selected:
        try:
            tok = AutoTokenizer.from_pretrained(tid or mid, local_files_only=local_only)
            mdl = AutoModelForSequenceClassification.from_pretrained(mid, local_files_only=local_only)
        except Exception as exc:
            print(f"[SKIP {key}] Не удалось загрузить {mid} (local_only={local_only}): {exc}", file=sys.stderr)
            continue
        mdl.eval()
        ai_idx = calibrate_ai_idx(tok, mdl)
        c_scores = [score_text(tok, mdl, ai_idx, ch) for ch in chunks]
        avg_p = sum(sc * len(ch) for ch, sc in zip(chunks, c_scores)) / total_chars
        flagged_chars = sum(len(ch) for ch, sc in zip(chunks, c_scores) if sc >= 0.5)
        pct_flagged = 100.0 * flagged_chars / total_chars
        sec_scores = [(sec.title, score_text(tok, mdl, ai_idx, "\n".join(sec.paragraphs)), len("\n".join(sec.paragraphs))) for sec in sections]
        for i, p in enumerate(all_paras):
            results["para_scores"][i][key] = score_text(tok, mdl, ai_idx, p)
        results["models"][key] = {
            "model_id": mid,
            "mean_p": avg_p,
            "pct_flagged": pct_flagged,
            "flagged_chunks": sum(sc >= 0.5 for sc in c_scores),
            "total_chunks": len(c_scores),
            "sections": sec_scores,
        }
    return results


def cleanliness_label(score: int) -> str:
    if score >= 88:
        return "отлично"
    if score >= 75:
        return "хорошо"
    if score >= 58:
        return "есть штампы/ровность"
    return "сильный ИИ-след / канцелярит"


def print_report(path: Path, sections: list[Section], heur: dict, neural: dict | None, top_k: int) -> None:
    print(f"\n==================== АУДИТ СТИЛЯ: {path.name} (genre={heur['genre']}) ====================")
    pens = ", ".join(f"{k}=-{v}" for k, v in heur["penalties"].items() if v > 0) or "штрафов нет"
    print(f"Оценка чистоты: {heur['cleanliness']}/100 [{cleanliness_label(heur['cleanliness'])}] ({pens})")
    print(
        f"Объём: {heur['sections_count']} разд., {heur['paras_count']} абз., "
        f"{heur['sent_count']} предл., {heur['total_words']} слов ({heur['total_chars']} симв.)"
    )
    print(
        f"Ритм и пунктуация: ср. длина={heur['mean_sent_words']:.1f} сл., burstiness CV={heur['burstiness_cv']:.2f} | "
        f"дл.тире(—)={heur['em_dash_count']} | кор.тире(–)={heur['dash_per_kc']:.1f}/1k | скобки={heur['paren_per_kc']:.1f}/1k | «данный»={heur['danny_per_kw']:.1f}/1k сл."
    )
    hyg = heur["hygiene"]
    inv_str = ", ".join(f"{k}={v}" for k, v in hyg["invisible"].items()) if hyg["invisible"] else "0"
    hom_str = f"{len(hyg['homoglyphs'])} ({', '.join(hyg['homoglyphs'][:6])})" if hyg["homoglyphs"] else "0"
    print(
        f"Гигиена: невидимые={inv_str} | гомоглифы={hom_str} | "
        f"двойные пробелы={hyg['double_spaces']} | утечки LaTeX={hyg['latex_leaks']}"
    )
    if heur["cliche_totals"]:
        items = ", ".join(f"{k}={v}" for k, v in sorted(heur["cliche_totals"].items(), key=lambda kv: -kv[1]))
        print(f"Найденные сигналы: {items}")
    else:
        print("Найденные сигналы: явные штампы, кальки и цепочки не найдены.")

    print("\n--- По разделам ---")
    for sr in heur["sec_reports"]:
        flag = "!" if (sr["cliches"] >= 2 or (sr["sents"] >= 6 and sr["cv"] < 0.28) or sr["rep_openers"] >= 2) else " "
        print(
            f" {flag} {sr['title'][:58]:58s} | сл./предл={sr['mean_w']:4.1f} CV={sr['cv']:.2f} "
            f"| сигналы={sr['cliches']:2d} | повт.зачины={sr['rep_openers']}"
        )

    if heur["para_findings"]:
        print(f"\n--- Топ-{min(top_k, len(heur['para_findings']))} абзацев по эвристикам ---")
        for score, idx, sec_title, reasons, snip in heur["para_findings"][:top_k]:
            print(f"  P[{idx:02d}] score={score:.1f} [{sec_title[:32]}] ({'; '.join(reasons)})")
            print(f"        {snip}...")

    if neural and neural.get("models"):
        print("\n--- Локальные нейроклассификаторы (диагностика естественности) ---")
        for key, info in neural["models"].items():
            print(
                f"  [{key:10s}] mean P(AI)={info['mean_p']:.3f} | "
                f"чанки>=0.5: {info['pct_flagged']:.1f}% ({info['flagged_chunks']}/{info['total_chunks']})"
            )
        print("\n--- Разделы с P(AI) >= 0.40 хотя бы на одной модели ---")
        keys = list(neural["models"].keys())
        any_hot = False
        for i in range(len(sections)):
            vals = {k: neural["models"][k]["sections"][i][1] for k in keys}
            if max(vals.values()) >= 0.40:
                any_hot = True
                v_str = ", ".join(f"{k}={vals[k]:.3f}" for k in keys)
                print(f"  ### {sections[i].title[:56]:56s} | {v_str}")
        if not any_hot:
            print("  Нет разделов с P(AI) >= 0.40 — все разделы в спокойной зоне.")

        all_paras = [p for sec in sections for p in sec.paragraphs]
        rank_keys = [k for k in ("bert", "mini-frida") if k in keys] or keys
        ranked = []
        for idx, p in enumerate(all_paras):
            if len(p) < 100:
                continue
            sc_map = neural["para_scores"][idx]
            avg = sum(sc_map[k] for k in rank_keys) / len(rank_keys)
            ranked.append((avg, idx + 1, sc_map, p[:115]))
        print(f"\n--- Топ-{min(top_k, len(ranked))} «горячих» абзацев по классификаторам ---")
        for avg, idx, sc_map, snip in sorted(ranked, reverse=True)[:top_k]:
            v_str = ", ".join(f"{k}={sc_map[k]:.3f}" for k in keys)
            print(f"  P[{idx:02d}] avg={avg:.3f} ({v_str}) | {snip}...")


def print_fact_lock_diff(f1: dict[str, set[str]], f2: dict[str, set[str]]) -> None:
    print("  Fact Lock (сохранность ссылок, годов, десятичных и %):")
    ok_all = True
    labels = [("citations", "Ссылки [...]"), ("years", "Годы"), ("percents", "Проценты"), ("decimals", "Десятичные")]
    for key, lbl in labels:
        lost = sorted(f1[key] - f2[key])
        added = sorted(f2[key] - f1[key])
        if lost:
            ok_all = False
            print(f"    [WARN] {lbl}: пропали={lost[:10]}" + (f", добавлены={added[:10]}" if added else ""))
    if ok_all:
        print(f"    [OK] Все ссылки ({len(f1['citations'])}), годы ({len(f1['years'])}), % ({len(f1['percents'])}) и десятичные ({len(f1['decimals'])}) сохранены.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Путь к .docx, .tex, .md или .txt")
    parser.add_argument("--compare", type=Path, default=None, help="Второй файл для сравнения ДО -> ПОСЛЕ + Fact Lock")
    parser.add_argument("--genre", choices=("article", "thesis", "report"), default="article", help="Жанровый профиль строгости")
    parser.add_argument("--neural", action="store_true", help="Запустить локальные русскоязычные нейроклассификаторы")
    parser.add_argument("--models", default="bert,mini-frida,ruatd", help="Модели через запятую (bert,mini-frida,ruatd)")
    parser.add_argument("--allow-download", action="store_true", help="Разрешить скачивание моделей из HuggingFace")
    parser.add_argument("--all", action="store_true", help="Не обрезать титульник и список литературы")
    parser.add_argument("--top", type=int, default=8, help="Сколько проблемных абзацев выводить")
    args = parser.parse_args()

    model_keys = [k.strip() for k in args.models.split(",") if k.strip()]
    files = [args.input] + ([args.compare] if args.compare else [])
    summaries = []

    for fpath in files:
        if not fpath.exists():
            print(f"Файл не найден: {fpath}", file=sys.stderr)
            return 2
        sections, raw, fmt = load_document(fpath, include_all=args.all)
        heur = analyze_heuristics(sections, raw, fmt, args.genre)
        neural = run_neural_audit(sections, model_keys, local_only=not args.allow_download) if args.neural else None
        print_report(fpath, sections, heur, neural, args.top)
        summaries.append((fpath.name, heur, neural))

    if len(summaries) == 2:
        (n1, h1, ne1), (n2, h2, ne2) = summaries
        print(f"\n==================== СРАВНЕНИЕ ДО -> ПОСЛЕ ({n1} -> {n2}) ====================")
        print(f"  Оценка чистоты (0-100):     {h1['cleanliness']} -> {h2['cleanliness']} ({h2['cleanliness'] - h1['cleanliness']:+d})")
        c1 = sum(h1["cliche_totals"].values())
        c2 = sum(h2["cliche_totals"].values())
        print(f"  Штампы/кальки/цепочки:      {c1} -> {c2}")
        print(f"  Длинные тире — (U+2014):    {h1['em_dash_count']} -> {h2['em_dash_count']}")
        print(f"  Burstiness CV:              {h1['burstiness_cv']:.2f} -> {h2['burstiness_cv']:.2f}")
        print_fact_lock_diff(h1["facts"], h2["facts"])
        if ne1 and ne2 and ne1.get("models") and ne2.get("models"):
            for k in ne1["models"]:
                if k in ne2["models"]:
                    m1, m2 = ne1["models"][k], ne2["models"][k]
                    print(
                        f"  [{k:10s}] mean P(AI): {m1['mean_p']:.3f} -> {m2['mean_p']:.3f} | "
                        f"чанки>=0.5: {m1['pct_flagged']:.1f}% -> {m2['pct_flagged']:.1f}%"
                    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
