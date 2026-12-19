# academic-humanizer-ru

**[Русский](README.md) | [English](README.en.md) | [llms.txt](llms.txt)**

[![CI](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml/badge.svg)](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](scripts/audit_style_ru.py)
[![Zero Dependencies Core](https://img.shields.io/badge/Core-Zero%20Dependencies-2ea44f)](scripts/audit_style_ru.py)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-7c3aed)](SKILL.md)

**`academic-humanizer-ru`** is an open-source Agent Skill and zero-dependency Python toolkit for auditing and humanizing **Russian academic, mathematical, and technical writing** (peer-reviewed journal papers, theses, dissertations, coursework, engineering reports) in **Word (`.docx` with OMML `m:oMath` equations)**, **LaTeX (`.tex`)**, **Markdown**, and chat.

It strips LLM prose patterns, Russian bureaucratese (*канцелярит*), and English-to-Russian calques while **strictly preserving formulas, quantifiers, proofs, citations, tables, numbers (Fact Lock), and authorial voice**.

---

## Why a Dedicated Academic Humanizer for Russian?

General-purpose humanizers routinely break scientific documents: they soften mathematical quantifiers, destroy Word OMML equations when overwriting `paragraph.text`, flag equation references like `(2.1)` as excessive parentheses, or cycle technical terminology into inconsistent synonyms.

| Capability | `blader/humanizer` | `ilyautov/humanizer-ru` | **`academic-humanizer-ru`** |
| --- | --- | --- | --- |
| Primary domain | English general / Wikipedia prose | General Russian prose (blogs, marketing, articles) | **Russian academic, math & engineering papers (DOCX / LaTeX)** |
| 3-pass protocol (rewrite → anti-AI self-critique → voice pass) | Yes | Yes | **Yes (preserves authentic author/advisor voice)** |
| EN→RU calques, bureaucracy, zero-tolerance em-dash (`—` U+2014) ban, homoglyphs, Fact Lock, 0–100 score | No | Yes | **Yes (math-aware: ignores equation refs `(1.2)` & `где x – ...`, allows GOST en-dash `–`)** |
| Safe Word `.docx` XML workflow (OMML `m:oMath`, footnotes, drawings, tables, `python-docx` cleanup, strict B&W GOST layout: no blue headings, colored tables, or callout boxes) | No | No | **Yes (`check_docx_preservation.py` + `docx-workflow.md`)** |
| LaTeX `.tex` preservation (math envs, `verbatim`/`minted`, `%`-comment stripping, brace & `\begin/\end` balance) | No | No | **Yes (`check_latex_preservation.py` + `latex-workflow.md`)** |
| Mathematical integrity rules (quantifiers, convergence modes, notation consistency) | No | Partial | **Yes (`references/math-integrity.md`)** |
| Optional local Russian neural AI-text classifiers (`bert`, `mini-frida`, `ruatd`) | No | No | **Yes (`--neural`)** |
| External dependencies for core CLI | — | `razdel`, `pymorphy3` | **Zero (pure Python 3.10+ stdlib)** |

---

## Installation

### Via `skills` CLI (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)

```bash
npx skills add GriGkos/academic-humanizer-ru
```

### Manual installation

```bash
git clone https://github.com/GriGkos/academic-humanizer-ru.git ~/.agents/skills/academic-humanizer-ru
```

*(For Claude Code use `~/.claude/skills/academic-humanizer-ru`; for global Antigravity use `~/.gemini/config/skills/academic-humanizer-ru`.)*

Optional dependencies (only required for `--neural`):

```bash
pip install -r requirements-neural.txt
```

---

## Quick Start (Offline CLI)

```bash
# Run on the bundled example (0-100 score + EN->RU calques + homoglyphs + Fact Lock)
python scripts/audit_style_ru.py --input examples/before.txt --compare examples/after.txt --genre article

# Audit a Word document with optional local Russian neural detectors
python scripts/audit_style_ru.py --input paper.docx --compare paper_v2.docx --neural --allow-download

# Verify Word (.docx) OMML equations, footnotes, drawings, tables, citations, and hygiene
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx

# Verify LaTeX (.tex) equations, verbatim blocks, citations/labels, and brace balance
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex
```

---

## Agent Modes

- **`audit`** — read-only diagnostics: 0–100 cleanliness score, burstiness CV, calques/clichés, invisible chars/homoglyphs, and optional `--neural` hot-paragraph report.
- **`review`** — read-only stylistic & structural critique with targeted rewrite suggestions.
- **`edit`** *(default)* — surgical rewrite of mechanical/bureaucratic paragraphs preserving all formulas, proofs, citations, and live authorial passages.
- **`deep`** — paragraph-level restructuring (e.g., fixing outline introductions and formulaic bulleted conclusions) while preserving mathematical dependencies.

---

## Credits & Ethics

Inspired by [blader/humanizer](https://github.com/blader/humanizer), [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru), and [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), rebuilt specifically for Russian academic, mathematical, and technical documents. Intended for clarity and authentic academic prose — not for fabricating scientific results. Local scores and classifiers are diagnostic tools, not guarantees for third-party plagiarism systems.
