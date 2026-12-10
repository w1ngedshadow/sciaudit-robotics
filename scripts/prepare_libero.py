"""Восстановить обе версии LIBERO-Plus из издательского PDF для эксперимента."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.robustness import format_paper
from src.validation import ROOT, validate_record


PDF_SHA256 = "8ec0602ef6ac4b6f08c796795fcb817427f6b0bff17e931ecb248946eb3f817a"
TEXT_SHA256 = "aa52f07bb372ce41801197e231d856bfb5a267e4bbe481c9ca883eb8bb463d94"
# У разных версий Poppler пустые строки возле рисунков располагаются по-разному.
# Страница → индекс слова → (переносы, пробелы) в тексте эксперимента.
PAGE_SPACING = {4: {10: (4, 85), 77: (4, 85), 243: (2, 66), 245: (1, 77)},
 5: {349: (4, 70), 351: (1, 0)},
 7: {9: (5, 10), 10: (1, 36)},
 8: {1: (5, 0), 19: (2, 93), 30: (2, 0), 31: (1, 27), 46: (0, 21), 65: (0, 21)}}

# Три дополнительные записи автора разметки сохранены с исходными bid и метаданными.
EXTRA_BLOCKS = [{'bid': 't001',
  'kind': 'table',
  'text': 'Table 1: Comparison of simulated generalization evaluation benchmarks for VLA '
          'models.',
  'section': 'Results',
  'page': 2,
  'label': 'Table 1'},
 {'bid': 't002',
  'kind': 'table',
  'text': 'Table 2: Model performance under different perturbations. OpenVLA-OFT Original '
          '97.1, Camera 56.4; OpenVLA-OFT_w Camera 10.4.',
  'section': 'Results',
  'page': 4,
  'label': 'Table 2'},
 {'bid': 't003',
  'kind': 'table',
  'text': 'Figure 8: Performance comparison across different perturbation dimensions. The '
          'accompanying text reports Camera 92.8% and Overall 79.6% for the post-training '
          'method.',
  'section': 'Results',
  'page': 8,
  'label': 'Figure 8'}]

def prepare(pdf, pdftotext):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA256:
        raise ValueError("Нужен PDF основного текста CVPR 2026, указанный в README.")
    result = subprocess.run([pdftotext, "-layout", "-enc", "UTF-8", str(pdf), "-"],
                            stdout=subprocess.PIPE, check=True)
    text = result.stdout.decode("utf-8-sig").replace("\r\n", "\n")
    pages = [page.strip() for page in text.split("\f") if page.strip()]
    if len(pages) != 10:
        raise ValueError("Ожидалось десять страниц основного текста.")
    for page, spaces in PAGE_SPACING.items():
        parts = re.split(r"(\s+)", pages[page - 1])
        for word, (newlines, indent) in spaces.items():
            parts[2 * word + 1] = "\n" * newlines + " " * indent
        pages[page - 1] = "".join(parts)
    if hashlib.sha256("\f".join(pages).encode()).hexdigest() != TEXT_SHA256:
        raise ValueError("Разметка страниц отличается от экспериментальной. Используйте Poppler pdftotext 23.13.")
    sources = (ROOT / "data/submission/paper_sources.jsonl").read_text(encoding="utf-8")
    info = next(row for row in map(json.loads, sources.splitlines()) if row["paper_id"] == "LIBERO_PLUS")
    blocks = [{"bid": f"p{i:03}", "kind": "text", "section": f"Page {i}", "page": i, "text": page}
              for i, page in enumerate(pages, 1)]
    paper = {"paper_id": info["paper_id"], "title": info["title"],
             "source": {"url": info["source"], "authors": info["authors"], "year": info["year"]},
             "blocks": blocks + EXTRA_BLOCKS}
    validate_record(paper, "paper", pdf)
    source = ROOT / "data/papers/LIBERO_PLUS.json"
    if source.exists() and json.loads(source.read_text(encoding="utf-8")) != paper:
        raise ValueError(f"{source}: уже существует другая версия.")
    if not source.exists():
        source.write_text(json.dumps(paper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    formatted = ROOT / "data/robustness/papers/LIBERO_PLUS_format.json"
    format_paper(source, formatted)
    print("LIBERO-Plus: подготовлены исходная и форматированная статьи, по 13 блоков.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pdftotext", default="pdftotext", help="Путь к утилите Poppler")
    args = parser.parse_args()
    try:
        prepare(args.pdf, args.pdftotext)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Ошибка подготовки статьи: {exc}\n")
