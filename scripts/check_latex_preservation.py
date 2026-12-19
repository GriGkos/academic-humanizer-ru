#!/usr/bin/env python3
"""Conservative check that guarded LaTeX spans and structure survived a prose rewrite.

This is NOT a full TeX parser or a mathematical-equivalence checker. It strips
unescaped comments, checks math delimiters/environments, verbatim/code blocks,
reference/label macros, brace balance, and \\begin/\\end environment balance.
"""

from __future__ import annotations

import argparse
import difflib
from pathlib import Path
import re
import sys

MATH_ENV_NAMES = (
    r"equation\*?|align\*?|alignat\*?|gather\*?|multline\*?|"
    r"flalign\*?|eqnarray\*?|math|displaymath|split|aligned|gathered|"
    r"cases|matrix|pmatrix|bmatrix|vmatrix|Vmatrix|smallmatrix"
)
CODE_ENV_NAMES = r"verbatim\*?|lstlisting|minted"

CODE_ENV = re.compile(
    rf"\\begin\{{(?P<name>{CODE_ENV_NAMES})\}}"
    rf"(?P<body>.*?)\\end\{{(?P=name)\}}",
    re.DOTALL,
)
MATH_ENV = re.compile(
    rf"\\begin\{{(?P<name>{MATH_ENV_NAMES})\}}"
    rf"(?P<body>.*?)\\end\{{(?P=name)\}}",
    re.DOTALL,
)
DISPLAY_BRACKET = re.compile(r"\\\[.*?\\\]", re.DOTALL)
INLINE_PAREN = re.compile(r"\\\(.*?\\\)", re.DOTALL)
DOUBLE_DOLLAR = re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$", re.DOTALL)
SINGLE_DOLLAR = re.compile(r"(?<!\\)(?<!\$)\$(?!\$).*?(?<!\\)(?<!\$)\$(?!\$)", re.DOTALL)
REF_COMMANDS = re.compile(
    r"\\(?:cite|citet|citep|autocite|parencite|textcite|ref|eqref|"
    r"autoref|cref|Cref|label|includegraphics|input|bibliography|"
    r"addbibresource)\b(?:\s*\[[^\]]*\])*\s*\{[^{}]*\}",
    re.DOTALL,
)
COLORED_TABLE_RE = re.compile(
    r"(?:\\(?:rowcolor|cellcolor|columncolor|rowcolors|arrayrulecolor)\b|"
    r"\\usepackage\s*\[[^\]]*\btable\b[^\]]*\]\s*\{xcolor\}|"
    r"\\usepackage(?:\s*\[[^\]]*\])?\s*\{colortbl\})"
)
COLORED_STYLE_RE = re.compile(
    r"(?:\\(?:section|subsection|subsubsection|chapter)\*?\s*\{[^{}]*\\(?:textcolor|color)\b|"
    r"\\titleformat\b[^\n]*\\color\b|"
    r"\\begin\{tcolorbox\}|\\usepackage(?:\s*\[[^\]]*\])?\s*\{tcolorbox\})"
)


def strip_comments(text: str) -> str:
    """Remove unescaped TeX comments line by line so % $ cannot break math matching."""
    out = []
    for ln in text.splitlines():
        out.append(re.sub(r"(?<!\\)%.*", "", ln))
    return "\n".join(out)


def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def extract(text: str) -> list[tuple[str, str]]:
    clean = strip_comments(text)
    spans: list[tuple[int, int, str, str]] = []
    for kind, pattern in (
        ("code_env", CODE_ENV),
        ("math_env", MATH_ENV),
        ("math_display", DISPLAY_BRACKET),
        ("math_double_dollar", DOUBLE_DOLLAR),
        ("math_inline", INLINE_PAREN),
        ("math_dollar", SINGLE_DOLLAR),
        ("reference", REF_COMMANDS),
    ):
        for m in pattern.finditer(clean):
            if any(m.start() < end and m.end() > start for start, end, *_ in spans):
                continue
            spans.append((m.start(), m.end(), kind, normalize(m.group(0))))
    return [(kind, value) for _, _, kind, value in sorted(spans)]


def check_structure(text: str) -> list[str]:
    clean = strip_comments(text)
    # Remove verbatim/code blocks before brace checks
    clean_nocode = CODE_ENV.sub("", clean)
    issues: list[str] = []

    opens = len(re.findall(r"(?<!\\)\{", clean_nocode))
    closes = len(re.findall(r"(?<!\\)\}", clean_nocode))
    if opens != closes:
        issues.append(f"Дисбаланс фигурных скобок: '{{'={opens}, '}}'={closes}")

    stack: list[str] = []
    for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", clean_nocode):
        kind, env = m.group(1), m.group(2)
        if kind == "begin":
            stack.append(env)
        else:
            if not stack or stack[-1] != env:
                issues.append(f"Нарушена вложенность окружений возле \\end{{{env}}}")
                break
            stack.pop()
    if stack:
        issues.append(f"Незакрытые окружения: {stack}")
    return issues


def find_colored_tables(text: str) -> list[str]:
    """Flag LaTeX commands/packages that introduce colored tables or shaded rows/cells."""
    clean_nocode = CODE_ENV.sub("", strip_comments(text))
    found = sorted({m.group(0).strip() for m in COLORED_TABLE_RE.finditer(clean_nocode)})
    return found


def find_colored_headings_or_boxes(text: str) -> list[str]:
    """Flag LaTeX colored headings or decorative tcolorbox callouts."""
    clean_nocode = CODE_ENV.sub("", strip_comments(text))
    found = sorted({m.group(0).strip() for m in COLORED_STYLE_RE.finditer(clean_nocode)})
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    args = parser.parse_args()
    try:
        old_text = args.before.read_text(encoding="utf-8")
        new_text = args.after.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"Не удалось прочитать входные файлы: {exc}", file=sys.stderr)
        return 2

    struct_issues = check_structure(new_text)
    colored_tables = find_colored_tables(new_text)
    colored_style = find_colored_headings_or_boxes(new_text)
    old, new = extract(old_text), extract(new_text)

    if colored_tables:
        print(
            "[WARN] Обнаружены команды цветных таблиц в LaTeX (нарушение запрета на цветные таблицы — "
            f"используй чёрно-белое оформление booktabs/\\hline): {', '.join(colored_tables)}"
        )
    if colored_style:
        print(
            "[WARN] Обнаружены цветные заголовки или декоративные врезки в LaTeX (по ГОСТ оформление строго чёрно-белое): "
            f"{', '.join(colored_style)}"
        )

    if old == new and not struct_issues:
        print(f"OK: сохранены {len(old)} защищённых областей (математика, код, ссылки/метки), баланс скобок и окружений в норме.")
        print("Это синтаксическая проверка, а не доказательство математической эквивалентности.")
        return 0

    if struct_issues:
        for iss in struct_issues:
            print(f"[ERR] Структура LaTeX: {iss}")

    if old != new:
        print("ВНИМАНИЕ: обнаружены различия в защищённых LaTeX-областях.")
        print(f"До: {len(old)} фрагм.; после: {len(new)} фрагм.")
        old_lines = [f"{kind}: {value}" for kind, value in old]
        new_lines = [f"{kind}: {value}" for kind, value in new]
        diff = list(difflib.unified_diff(old_lines, new_lines, fromfile="before", tofile="after", lineterm=""))
        for line in diff[:160]:
            print(line)
        if len(diff) > 160:
            print(f"... ещё {len(diff)-160} строк различий")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
