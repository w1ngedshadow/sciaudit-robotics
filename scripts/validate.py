"""Проверка одного файла проекта из командной строки."""

import argparse
import sys
from pathlib import Path

# При запуске python scripts/validate.py Python добавляет в путь только scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.validation import SCHEMAS, validate_file


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=SCHEMAS, required=True)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, help="Файл утверждений для prediction и annotation")
    args = parser.parse_args()
    try:
        count = validate_file(args.kind, args.path, args.inputs)
    except (ValueError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    print(f"Проверено записей: {count}. Файл: {args.path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
