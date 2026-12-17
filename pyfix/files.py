"""Чтение и сохранение исходников без перезаписи файлов."""

from pathlib import Path


def read_source(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Откройте текстовый файл Python в кодировке UTF-8.") from exc


def save_copy(path: Path, code: str) -> None:
    try:
        with path.open("x", encoding="utf-8", newline="") as stream:
            stream.write(code)
    except FileExistsError as exc:
        raise FileExistsError(f"Файл «{path.name}» уже существует. Выберите другое имя.") from exc
