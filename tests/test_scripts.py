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


if __name__ == "__main__":
    unittest.main()
