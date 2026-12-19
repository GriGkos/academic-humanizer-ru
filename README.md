# academic-humanizer-ru

**[Русский](README.md) | [English](README.en.md) | [llms.txt](llms.txt)**

[![CI](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml/badge.svg)](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](scripts/audit_style_ru.py)
[![Zero Dependencies Core](https://img.shields.io/badge/Core-Zero%20Dependencies-2ea44f)](scripts/audit_style_ru.py)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-7c3aed)](SKILL.md)

**`academic-humanizer-ru`** — открытый агентский скилл и офлайн-инструментарий для диагностики и естественной редактуры **русскоязычных научных, учебных и технических текстов** (статьи ВАК/РИНЦ, диссертации, ВКР, курсовые, рефераты, инженерные отчёты) в **Word (`.docx` с OMML-формулами)**, **LaTeX (`.tex`)**, **Markdown** и чате.

Убирает машинный «ИИ-стиль», канцелярит и английские кальки, **не ломая формулы, кванторы, доказательства, таблицы, сноски и числа (Fact Lock)**.

---

## Чем отличается от `blader/humanizer` и `ilyautov/humanizer-ru`

| Критерий | `blader/humanizer` | `ilyautov/humanizer-ru` | **`academic-humanizer-ru`** |
| --- | --- | --- | --- |
| Основной фокус | Английская проза / Wikipedia | Общий русский текст (блоги, статьи, бизнес) | **Русские научные, математические и инженерные тексты (ВАК/РИНЦ, ВКР, рефераты)** |
| Трёхпроходная редактура (правка → анти-ИИ самокритика → живой голос) | Да | Да | **Да (с сохранением авторского/научного голоса)** |
| EN→RU кальки, канцелярит, гомоглифы, Fact Lock, балл 0–100 | Нет | Да | **Да (адаптировано: формулы `(1.2)` и `где x – ...` не штрафуются)** |
| Безопасная XML-правка Word `.docx` (защита OMML `m:oMath`, сносок, таблиц, очистка `python-docx`, ГОСТ-оформление без синих заголовков, цветных таблиц и врезок) | Нет | Нет | **Да (`check_docx_preservation.py` + `docx-workflow.md`)** |
| Проверка LaTeX `.tex` (формулы, `verbatim`/`minted`, `%`-комментарии, баланс `{}` и `\begin/\end`) | Нет | Нет | **Да (`check_latex_preservation.py` + `latex-workflow.md`)** |
| Защита математической строгости (кванторы, виды сходимости, сквозные обозначения) | Нет | Частично | **Да (`references/math-integrity.md`)** |
| Опциональный локальный прогон русскими нейроклассификаторами (`bert`, `mini-frida`, `ruatd`) | Нет | Нет | **Да (`--neural`)** |
| Зависимости для базовых скриптов | — | `razdel`, `pymorphy3` | **Ноль сторонних зависимостей (чистый Python stdlib)** |

---

## Быстрая установка

### 1. Через `skills` CLI (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)

```bash
npx skills add GriGkos/academic-humanizer-ru
```

### 2. Через `git clone` (вручную)

```bash
# Универсальный путь (Codex / Antigravity workspace .agents/skills/)
git clone https://github.com/GriGkos/academic-humanizer-ru.git ~/.agents/skills/academic-humanizer-ru

# Для Claude Code
git clone https://github.com/GriGkos/academic-humanizer-ru.git ~/.claude/skills/academic-humanizer-ru

# Для Antigravity (глобально)
git clone https://github.com/GriGkos/academic-humanizer-ru.git ~/.gemini/config/skills/academic-humanizer-ru
```

Опционально — зависимости только для локального прогона нейроклассификаторами (`--neural`):

```bash
pip install -r requirements-neural.txt
```

---

## Быстрый старт (CLI — работает офлайн из коробки)

Попробуйте сразу на встроенном примере из `examples/`:

```bash
python scripts/audit_style_ru.py --input examples/before.txt --compare examples/after.txt --genre article
```

Фрагмент реального вывода:

```text
==================== СРАВНЕНИЕ ДО -> ПОСЛЕ (before.txt -> after.txt) ====================
  Оценка чистоты (0-100):     36 -> 100 (+64)
  Штампы/кальки/цепочки:      20 -> 0
  Длинные тире — (U+2014):    3 -> 0
  Burstiness CV:              0.39 -> 0.33
  Fact Lock (сохранность ссылок, годов, десятичных и %):
    [OK] Все ссылки (2), годы (1), % (1) и десятичные (1) сохранены.
```

Другие команды:

```bash
# Аудит статьи в Word (.docx) с жанровым профилем (article | thesis | report)
python scripts/audit_style_ru.py --input paper.docx --genre article

# Сравнение ДО -> ПОСЛЕ + локальные русские нейроклассификаторы (при первом запуске с --allow-download)
python scripts/audit_style_ru.py --input paper.docx --compare paper_v2.docx --neural --allow-download

# Проверка сохранности OMML-формул, сносок, рисунков, чисел в таблицах и гигиены Word (.docx)
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx

# Проверка сохранности формул, кода, ссылок и баланса скобок в LaTeX (.tex)
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex
```

---

## Как вызывать в AI-агенте

| Режим | Пример запроса |
| --- | --- |
| **`audit`** (только диагностика) | `/academic-humanizer-ru проверь article.docx в режиме audit с --neural` |
| **`review`** (разбор без правки) | `/academic-humanizer-ru оцени chapter2.tex в режиме review, покажи штампы и варианты правок` |
| **`edit`** (точечная редактура) | `/academic-humanizer-ru отредактируй paper.docx в режиме edit, сохрани все формулы и сделай paper_edited.docx` |
| **`deep`** (пересборка разделов) | `/academic-humanizer-ru перепиши Введение и Заключение в режиме deep: убери абзац-оглавление и конспектный список` |

### Использование в веб-чатах (ChatGPT / Claude / DeepSeek / GigaChat)

Если вы работаете без агентского CLI, вставьте этот короткий промпт перед своим текстом:

```text
Отредактируй мой русский научный текст в 3 прохода:
1) Убери ИИ-штампы («в современном мире», «играет ключевую роль», «важно отметить»), канцелярит,
   отглагольные/родительные цепочки, английские кальки («глубоко погрузиться», «ландшафт», «критически важно»),
   избегание связок («выступает в качестве») и деепричастные «хвосты»-обобщения.
   НЕ используй длинные тире — (U+2014) вообще: заменяй их запятой, двоеточием или двумя предложениями
   (если тире обязательно по синтаксису или ГОСТ, ставь только короткое – U+2013).
2) Проход самокритики: проверь, что в тексте всё ещё выдаёт ИИ (одинаковая длина предложений,
   мини-вывод в конце каждого абзаца, «абзац-оглавление», конспектное заключение) — исправь это.
3) Живой голос + Fact Lock: чередуй короткие тезисы (8–13 слов) и развёрнутые фразы (20–32 слова).
   НЕ меняй формулы, обозначения, кванторы, условия теорем, числа, годы, проценты и ссылки [N].
   Выдай полную отредактированную версию и краткий список изменений.
```

---

## Частые вопросы (FAQ)

**Как убрать ИИ-стиль из научной статьи ВАК/РИНЦ или ВКР без поломки формул в Word?**
Не перезаписывайте `paragraph.text` в `python-docx` — это стирает XML-формулы `m:oMath` и сноски. Используйте XML-регламент из [references/docx-workflow.md](references/docx-workflow.md) и проверяйте результат через `scripts/check_docx_preservation.py`.

**Как починить ложные срабатывания Антиплагиата на «маскировку текста»?**
`audit_style_ru.py` и `check_docx_preservation.py` автоматически находят невидимые символы (`ZWSP U+200B`, `SHY U+00AD`, `U+2011`), смешанные кириллица+латиница гомоглифы внутри слов (вроде латинской `e` в `модeль`) и служебные метаданные `generated by python-docx`.

**Нужны ли GPU и доступ в интернет?**
Нет. Оценка чистоты `0–100`, поиск калек/гомоглифов, Fact Lock, проверка `.docx` и `.tex` работают **полностью офлайн на чистом Python 3.10+** за доли секунды. Флаг `--neural` опционален и работает на CPU или GPU после однократного кэширования моделей.

**Гарантирует ли скилл прохождение коммерческого Антиплагиата?**
Нет и не должен: цель — качественный, строгий, живой научный русский без машинного шума. Оценка `0–100` и локальные нейроклассификаторы (`toiletsandpaper/russian-ai-text-detector-bert`, `mini-frida`, `orzhan/ruroberta-ruatd-binary`) — это инструмент диагностики проблемных абзацев.

---

## Структура репозитория

```text
academic-humanizer-ru/
├── SKILL.md                             # Инструкция скилла, режимы и 3-проходный протокол
├── README.md / README.en.md             # Документация (RU / EN)
├── llms.txt                             # Машиночитаемое описание для ИИ-краулеров
├── LICENSE                              # MIT
├── requirements-neural.txt              # Опциональные зависимости для --neural
├── agents/openai.yaml                   # Метаданные для совместимых клиентов
├── examples/
│   ├── before.txt                       # Пример с ИИ-штампами, кальками, гомоглифом и ZWSP
│   └── after.txt                        # Пример после 3-проходной редактуры
├── references/
│   ├── russian-academic-style.md        # Каталог ИИ-паттернов, EN->RU калек и чек-лист самокритики
│   ├── math-integrity.md                # Защита кванторов, сходимостей, доказательств и обозначений
│   ├── docx-workflow.md                 # Безопасная XML-правка .docx + Word COM -> PDF
│   └── latex-workflow.md                # Безопасная редактура .tex и сборка
├── scripts/
│   ├── audit_style_ru.py                # Сканер чистоты 0-100, Fact Lock, гомоглифы, --neural
│   ├── check_docx_preservation.py       # Контроль OMML-формул, сносок, таблиц и гигиены .docx
│   └── check_latex_preservation.py      # Контроль формул, кода, ссылок и баланса скобок в .tex
└── tests/
    └── test_scripts.py                  # Автотесты (CI на Python 3.10 и 3.12)
```

## Вдохновение и благодарности

В основу каталога паттернов и протокола редактуры легли идеи [blader/humanizer](https://github.com/blader/humanizer), [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru) и руководства [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), адаптированные и расширенные специально для русскоязычной академической, математической и инженерной литературы.
