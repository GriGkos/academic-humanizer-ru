import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class TestAcademicHumanizerScripts(unittest.TestCase):
    def test_audit_examples_before_after(self) -> None:
        res = run_script(
            "audit_style_ru.py",
            "--input", str(EXAMPLES / "before.txt"),
            "--compare", str(EXAMPLES / "after.txt"),
            "--genre", "article",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout
        self.assertIn("англ-калька", out)
        self.assertIn("абзац-оглавление", out)
        self.assertIn("длинное-тире(—)", out)
        self.assertIn("Длинные тире — (U+2014):    3 -> 0", out)
        self.assertIn("гомоглифы=1 (модeль)", out)
        self.assertIn("ZWSP(U+200B)=1", out)
        self.assertIn("Fact Lock", out)
        self.assertIn("[OK] Все ссылки (2), годы (1), % (1) и десятичные (1) сохранены.", out)

    def test_latex_preservation_pass_and_fail(self) -> None:
        before_tex = r"""\documentclass{article}
\begin{document}
% comment with stray $ sign
В современном мире $x^2 + y^2 = 1$ и см. \cite{ref1}.
\begin{equation}\label{eq:1}
E[Z^4] = 3
\end{equation}
\begin{verbatim}
print('$literal$')
\end{verbatim}
\end{document}
"""
        after_ok = before_tex.replace("В современном мире", "Для единичной окружности верно")
        after_bad = after_ok.replace("E[Z^4] = 3", "E[Z^4] = 4}")

        with tempfile.TemporaryDirectory() as td:
            p_b = Path(td) / "before.tex"
            p_ok = Path(td) / "after_ok.tex"
            p_bad = Path(td) / "after_bad.tex"
            p_b.write_text(before_tex, encoding="utf-8")
            p_ok.write_text(after_ok, encoding="utf-8")
            p_bad.write_text(after_bad, encoding="utf-8")

            r_ok = run_script("check_latex_preservation.py", "--before", str(p_b), "--after", str(p_ok))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

            r_bad = run_script("check_latex_preservation.py", "--before", str(p_b), "--after", str(p_bad))
            self.assertEqual(r_bad.returncode, 1)
            self.assertIn("Дисбаланс фигурных скобок", r_bad.stdout)

    def test_docx_preservation_omml_and_hygiene(self) -> None:
        doc_xml_template = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <w:body>
    <w:p>
      <w:r><w:t>{text}</w:t></w:r>
      <m:oMath><m:r><m:t>{math}</m:t></m:r></m:oMath>
    </w:p>
  </w:body>
</w:document>"""
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Test</dc:title>
</cp:coreProperties>"""

        def make_docx(path: Path, text: str, math: str) -> None:
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("word/document.xml", doc_xml_template.format(text=text, math=math))
                z.writestr("docProps/core.xml", core_xml)

        with tempfile.TemporaryDirectory() as td:
            d1 = Path(td) / "before.docx"
            d2 = Path(td) / "after_ok.docx"
            d3 = Path(td) / "after_bad.docx"
            make_docx(d1, "В 2021 году ошибка составила 15% [1]: ", "x=1")
            make_docx(d2, "В 2021 году расхождение равно 15% [1]: ", "x=1")
            make_docx(d3, "Ошибка — составила 15% [1]: ", "x=2")

            r_ok = run_script("check_docx_preservation.py", "--before", str(d1), "--after", str(d2))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

            r_bad = run_script("check_docx_preservation.py", "--before", str(d1), "--after", str(d3))
            self.assertEqual(r_bad.returncode, 1)
            self.assertIn("Изменились формулы m:oMath", r_bad.stdout)
            self.assertIn("Найдены длинные тире — (U+2014): 1", r_bad.stdout)

    def test_docx_colored_table_detection(self) -> None:
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Tables</dc:title>
</cp:coreProperties>"""
        bw_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tblPr>
        <w:tblStyle w:val="TableGrid"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="4" w:color="000000"/>
          <w:bottom w:val="single" w:sz="4" w:color="auto"/>
        </w:tblBorders>
      </w:tblPr>
      <w:tr>
        <w:tc>
          <w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="FFFFFF"/></w:tcPr>
          <w:p><w:r><w:rPr><w:color w:val="000000"/></w:rPr><w:t>Этап 1</w:t></w:r></w:p>
        </w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
        colored_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tblPr>
        <w:tblStyle w:val="GridTable4-Accent1"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="4" w:color="4472C4"/>
        </w:tblBorders>
      </w:tblPr>
      <w:tr>
        <w:tc>
          <w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="1F4E79"/></w:tcPr>
          <w:p><w:r><w:rPr><w:color w:val="FFFFFF"/></w:rPr><w:t>Этап 1</w:t></w:r></w:p>
        </w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>"""

        with tempfile.TemporaryDirectory() as td:
            d_bw = Path(td) / "bw.docx"
            d_col = Path(td) / "colored.docx"
            for p, body_xml in ((d_bw, bw_xml), (d_col, colored_xml)):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("word/document.xml", body_xml)
                    z.writestr("docProps/core.xml", core_xml)

            r_clean = run_script("check_docx_preservation.py", "--before", str(d_bw), "--after", str(d_bw))
            self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
            self.assertNotIn("цветные таблицы", r_clean.stdout)

            r_col = run_script("check_docx_preservation.py", "--before", str(d_bw), "--after", str(d_col))
            self.assertEqual(r_col.returncode, 0, r_col.stdout + r_col.stderr)
            self.assertIn("Обнаружены цветные таблицы", r_col.stdout)
            self.assertIn("GridTable4-Accent1", r_col.stdout)
            self.assertIn("#1F4E79", r_col.stdout)
            self.assertIn("#4472C4", r_col.stdout)
            self.assertIn("#FFFFFF", r_col.stdout)

    def test_latex_colored_table_warning(self) -> None:
        base_tex = r"""\documentclass{article}
\begin{document}
\begin{tabular}{ll}
A & B \\
\end{tabular}
\end{document}
"""
        colored_tex = r"""\documentclass{article}
\usepackage[table]{xcolor}
\begin{document}
\begin{tabular}{ll}
\rowcolor{blue!15} A & B \\
\end{tabular}
\end{document}
"""
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "bw.tex"
            p2 = Path(td) / "colored.tex"
            p1.write_text(base_tex, encoding="utf-8")
            p2.write_text(colored_tex, encoding="utf-8")

            r_clean = run_script("check_latex_preservation.py", "--before", str(p1), "--after", str(p1))
            self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
            self.assertNotIn("цветных таблиц", r_clean.stdout)

            r_col = run_script("check_latex_preservation.py", "--before", str(p1), "--after", str(p2))
            self.assertEqual(r_col.returncode, 0, r_col.stdout + r_col.stderr)
            self.assertIn("Обнаружены команды цветных таблиц", r_col.stdout)
            self.assertIn(r"\rowcolor", r_col.stdout)

    def test_docx_blue_headings_and_callout_detection(self) -> None:
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Headings</dc:title>
</cp:coreProperties>"""
        styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:rPr><w:color w:val="2F5496" w:themeColor="accent1"/></w:rPr>
  </w:style>
</w:styles>"""
        slop_doc = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:t>Введение</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr>
        <w:shd w:val="clear" w:color="auto" w:fill="EDF2F8"/>
        <w:pBdr><w:left w:val="single" w:sz="18" w:color="2F5496"/></w:pBdr>
      </w:pPr>
      <w:r><w:t>Важный вывод в рамке.</w:t></w:r>
    </w:p>
  </w:body>
</w:document>"""
        gost_doc = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:rPr><w:color w:val="000000"/></w:rPr><w:t>Введение</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>Обычный абзац без рамки.</w:t></w:r>
    </w:p>
  </w:body>
</w:document>"""

        with tempfile.TemporaryDirectory() as td:
            d_gost = Path(td) / "gost.docx"
            d_slop = Path(td) / "slop.docx"
            for p, dxml in ((d_gost, gost_doc), (d_slop, slop_doc)):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("word/document.xml", dxml)
                    z.writestr("word/styles.xml", styles_xml)
                    z.writestr("docProps/core.xml", core_xml)

            r_ok = run_script("check_docx_preservation.py", "--before", str(d_gost), "--after", str(d_gost))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
            self.assertNotIn("цветные заголовки", r_ok.stdout)
            self.assertNotIn("callout", r_ok.stdout)

            r_slop = run_script("check_docx_preservation.py", "--before", str(d_gost), "--after", str(d_slop))
            self.assertEqual(r_slop.returncode, 0, r_slop.stdout + r_slop.stderr)
            self.assertIn("Обнаружены синие/цветные заголовки", r_slop.stdout)
            self.assertIn("#2F5496", r_slop.stdout)
            self.assertIn("callout-блоки", r_slop.stdout)

    def test_latex_colored_headings_and_tcolorbox_warning(self) -> None:
        base_tex = r"""\documentclass{article}
\begin{document}
\section{Введение}
Текст.
\end{document}
"""
        slop_tex = r"""\documentclass{article}
\usepackage{tcolorbox}
\begin{document}
\section{\textcolor{blue}{Введение}}
\begin{tcolorbox}
Важно!
\end{tcolorbox}
\end{document}
"""
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "base.tex"
            p2 = Path(td) / "slop.tex"
            p1.write_text(base_tex, encoding="utf-8")
            p2.write_text(slop_tex, encoding="utf-8")

            r_slop = run_script("check_latex_preservation.py", "--before", str(p1), "--after", str(p2))
            self.assertEqual(r_slop.returncode, 0, r_slop.stdout + r_slop.stderr)
            self.assertIn("Обнаружены цветные заголовки или декоративные врезки", r_slop.stdout)
            self.assertIn("tcolorbox", r_slop.stdout)


if __name__ == "__main__":
    unittest.main()
