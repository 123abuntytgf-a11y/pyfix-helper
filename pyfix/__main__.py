"""Запуск через python -m pyfix."""

import argparse
import sys
from pathlib import Path

from .core import fix
from .files import read_source, save_copy


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="pyfix",
        description="Проверяет Python без выполнения кода. Без аргументов открывает окно.",
    )
    parser.add_argument("file", nargs="?", help="путь к файлу UTF-8 или - для чтения из stdin")
    parser.add_argument("-o", "--output", type=Path, help="записать результат в новый файл")
    args = parser.parse_args()
    if args.file is None:
        if args.output:
            parser.error("Укажите исходный файл или - для чтения из stdin.")
        try:
            from .gui import launch
        except ImportError as exc:
            print(f"Не удалось загрузить интерфейс. Проверьте установку Tkinter. {exc}", file=sys.stderr)
            return 2
        launch()
        return 0

    try:
        source = sys.stdin.read() if args.file == "-" else read_source(Path(args.file))
        result = fix(source)
        for note in result.changes:
            print(f"Строка {note.line} — {note.text}", file=sys.stderr)
        if result.error:
            print(f"Строка {result.error.line} — {result.error.text}", file=sys.stderr)
            return 1
        if args.output:
            save_copy(args.output, result.code)
            print(f"Сохранено в {args.output}", file=sys.stderr)
        else:
            sys.stdout.write(result.code.replace("\r\n", "\n"))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Не удалось обработать файл. {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
