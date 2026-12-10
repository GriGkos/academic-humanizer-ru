# academic-humanizer-ru

Агентский скилл и набор офлайн-утилит для диагностики и естественной языковой редактуры **русскоязычных академических, научных и технических текстов** (статьи ВАК/РИНЦ, курсовые, ВКР, рефераты, технические отчёты) с жёсткой защитой формул, доказательств, чисел и авторского голоса.

Работает с **Word (`.docx` с OMML-формулами `m:oMath`)**, **LaTeX (`.tex`)**, **Markdown** и текстом в чате. Совместим с **Antigravity**, **Claude Code**, **Codex**, **Cursor** и **Gemini CLI**.

---

## Зачем нужен отдельный академический humanizer

Обычные humanizer-скиллы ломают научные тексты: перефразируют кванторы («существует» → «для любого»), сносят встроенные формулы `m:oMath` при правке `.docx`, ругаются на номера уравнений `(2.1)` как на «лишние скобки» или искусственно меняют устоявшиеся термины на синонимы.

**`academic-humanizer-ru`** решает именно задачи научных и инженерных текстов на русском языке:

| Возможность | `academic-humanizer-ru` |
| --- | --- |
| Трёхпроходный протокол: правка → анти-ИИ самокритика → живой голос | Да |
| Русский академический каталог: штампы, канцелярит, EN→RU кальки, избегание связок, деепричастные хвосты, цепочки падежей | Да |
| Офлайн-оценка чистоты **0–100** + жанровые профили (`article` / `thesis` / `report`) | Да (чистый Python stdlib) |
| **Fact Lock**: автосверка ссылок `[N]`, годов, процентов и десятичных чисел до/после | Да |
| Поиск невидимых символов (`ZWSP`, `SHY`, `U+2011`) и смешанных кириллица+латиница гомоглифов | Да |
| Безопасная XML-правка **Word `.docx`** + контроль `m:oMath`, сносок, рисунков, чисел в таблицах и метаданных `python-docx` | Да (`check_docx_preservation.py`) |
| Контроль **LaTeX `.tex`**: формулы, `verbatim`/`lstlisting`/`minted`, ссылки/метки, очистка `%`-комментариев, баланс `{}` и окружений | Да (`check_latex_preservation.py`) |
| Защита математической строгости (кванторы, виды сходимости, условия, сквозные обозначения) | Да (`references/math-integrity.md`) |
| Опциональный локальный прогон русскоязычными нейроклассификаторами (`bert`, `mini-frida`, `ruroberta-ruatd`) | Да (`--neural`) |

---

## Установка

### Через `skills` CLI (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)

```bash
npx skills add GriGkos/academic-humanizer-ru
```

### Вручную через `git clone`

Склонируйте репозиторий в папку скиллов вашего агента:

- **Antigravity (глобально):** `~/.gemini/config/skills/academic-humanizer-ru` *(или `.agents/skills/academic-humanizer-ru` в корне проекта)*
- **Claude Code:** `~/.claude/skills/academic-humanizer-ru`
- **Codex / универсальный путь:** `~/.agents/skills/academic-humanizer-ru`

```bash
git clone https://github.com/GriGkos/academic-humanizer-ru.git ~/.agents/skills/academic-humanizer-ru
```

Базовые скрипты работают на **Python 3.10+ без сторонних зависимостей**. Если нужен опциональный флаг `--neural` для локального прогона русскоязычными классификаторами:

```bash
pip install -r requirements-neural.txt
```

---

## Как пользоваться в агенте

- **Аудит стиля без правки файла (оценка 0–100 + горячие абзацы):**
  ```text
  /academic-humanizer-ru проверь article.docx в режиме audit (если есть локальные модели — с --neural)
  ```
- **Точечная редактура `.docx` или `.tex`:**
  ```text
  /academic-humanizer-ru отредактируй paper.docx в режиме edit. Сохрани формулы, сноски, ссылки и числа (Fact Lock), сделай копию paper_edited.docx и покажи сравнение ДО -> ПОСЛЕ.
  ```
- **Глубокая переработка раздела:**
  ```text
  /academic-humanizer-ru перепиши Введение и Заключение в режиме deep: убери абзац-оглавление и конспектный список, сохрани все термины и выводы.
  ```

---

## Использование CLI-скриптов напрямую

### 1. Аудит стиля, чистоты 0–100, гигиены и Fact Lock

```bash
# Базовый офлайн-аудит одного файла (.docx, .tex, .md, .txt)
python scripts/audit_style_ru.py --input paper.docx --genre article

# Сравнение ДО -> ПОСЛЕ с автоматической проверкой Fact Lock
python scripts/audit_style_ru.py --input paper.docx --compare paper_edited.docx --genre article

# То же самое + прогон локальными русскоязычными классификаторами
# (при первом запуске добавьте --allow-download для кэширования моделей с HuggingFace)
python scripts/audit_style_ru.py --input paper.docx --compare paper_edited.docx --neural --allow-download
```

Пример вывода сравнения:

```text
==================== СРАВНЕНИЕ ДО -> ПОСЛЕ (article.docx -> article_v2.docx) ====================
  Оценка чистоты (0-100):     78 -> 92 (+14)
  Штампы/кальки/цепочки:      33 -> 25
  Burstiness CV:              0.64 -> 0.62
  Fact Lock (сохранность ссылок, годов, десятичных и %):
    [OK] Все ссылки (15), годы (6), % (8) и десятичные (11) сохранены.
  [bert      ] mean P(AI): 0.753 -> 0.379 | чанки>=0.5: 76.4% -> 24.1%
```

### 2. Проверка сохранности формул и структуры Word (`.docx`)

```bash
python scripts/check_docx_preservation.py --before paper.docx --after paper_edited.docx
```

Проверяет совпадение всех OMML-формул (`m:oMath`), ссылок на сноски (`word/footnotes.xml`), рисунков (`w:drawing`), числовых значений в таблицах, цитат `[1]..[N]`, годов/процентов (Fact Lock), а также отсутствие `U+2011`, невидимых символов, смешанных гомоглифов, утечек LaTeX и метаданных `python-docx`.

### 3. Проверка сохранности LaTeX (`.tex`)

```bash
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex
```

Очищает `%`-комментарии, сравнивает математические окружения, `$...$`, `\[...\]`, `verbatim`/`lstlisting`/`minted`, команды `\cite`/`\ref`/`\label`/`\eqref` и проверяет баланс фигурных скобок `{}` и вложенность `\begin` / `\end`.

---

## Структура репозитория

```text
academic-humanizer-ru/
├── SKILL.md                             # Основная инструкция, режимы и 3-проходный протокол
├── README.md
├── LICENSE                              # MIT
├── requirements-neural.txt              # Опциональные зависимости для --neural
├── agents/
│   └── openai.yaml                      # Метаданные для совместимых клиентов
├── references/
│   ├── russian-academic-style.md        # Каталог ИИ-паттернов, EN->RU калек и чек-лист самокритики
│   ├── math-integrity.md                # Защита кванторов, сходимостей, доказательств и обозначений
│   ├── docx-workflow.md                 # Безопасная XML-правка .docx + Word COM -> PDF
│   └── latex-workflow.md                # Безопасная редактура .tex и сборка
└── scripts/
    ├── audit_style_ru.py                # Сканер чистоты 0-100, Fact Lock, гомоглифы, --neural
    ├── check_docx_preservation.py       # Контроль OMML-формул, сносок, таблиц и гигиены .docx
    └── check_latex_preservation.py      # Контроль формул, кода, ссылок и баланса скобок в .tex
```

---

## Ограничения и этика

Скилл предназначен для повышения ясности, точности и естественности русскоязычных научных текстов при сохранении авторского смысла и математической строгости. Он **не предназначен** для фабрикации научных результатов. Оценка чистоты `0–100` и локальные классификаторы (`--neural`) служат диагностическим инструментом поиска механических и шаблонных фрагментов и не гарантируют конкретный результат в сторонних коммерческих системах проверки.

## Вдохновение и благодарности

При проектировании каталога паттернов и протокола редактуры учитывались идеи [blader/humanizer](https://github.com/blader/humanizer), [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru) и руководства [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing) — переработанные и дополненные под специфику русскоязычной академической, математической и инженерной литературы.
