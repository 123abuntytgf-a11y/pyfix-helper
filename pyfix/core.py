"""Предлагает точечные правки и проверяет результат компилятором Python."""

import ast
import io
import re
import symtable
import tokenize
import warnings
from dataclasses import dataclass

PAIRS = {"(": ")", "[": "]", "{": "}"}
CALLS = {
    "pritn": "print", "prnit": "print", "prnt": "print", "pirnt": "print",
    "printt": "print", "Print": "print", "imput": "input",
    "inpt": "input", "intput": "input", "rnage": "range", "rang": "range",
    "ragne": "range", "lne": "len", "lenght": "len",
}
LITERALS = {"true": "True", "false": "False", "null": "None", "none": "None"}
MAX_REPAIRS = 30


@dataclass(frozen=True)
class Note:
    line: int
    text: str


@dataclass(frozen=True)
class Result:
    code: str
    changes: tuple[Note, ...]
    error: Note | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _tokens(line: str) -> list[tokenize.TokenInfo]:
    tokens = []
    try:
        for t in tokenize.generate_tokens(io.StringIO(line).readline):
            if t.type not in {
                tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                tokenize.COMMENT, tokenize.ENDMARKER,
            }:
                tokens.append(t)
    except tokenize.TokenError:
        # При незакрытой скобке нужны токены, прочитанные до конца строки.
        pass
    return tokens


def _condition_equal(tokens: list[tokenize.TokenInfo]) -> int | None:
    if not tokens or tokens[0].string not in {"if", "elif", "while"}:
        return None
    depth = 0
    for token in tokens[1:]:
        value = token.string
        if value in PAIRS:
            depth += 1
        elif value in PAIRS.values():
            depth -= 1
        elif depth == 0:
            if value in {":", "lambda"}:
                break
            if value == "=":
                return token.start[1]
    return None


def _repair(lines: list[str], number: int, error: SyntaxError) -> tuple[str, str] | None:
    """Меняем одну строку за проход, затем запрашиваем следующую ошибку."""
    line = lines[number - 1]
    tokens = _tokens(line)
    if not tokens:
        return None
    end = tokens[-1].end[1]
    msg = error.msg
    if msg == "expected ':'":
        return line[:end] + ":" + line[end:], "Добавлено двоеточие перед блоком."

    # У нескольких строк может быть разная вложенность. Не угадываем границы блока.
    if "was never closed" in msg or "expected an indented block" in msg:
        if any(s.strip() and not s.lstrip().startswith("#") for s in lines[number:]):
            return None
    if "expected an indented block" in msg and number > 1:
        header = lines[number - 2]
        prefix = header[:len(header) - len(header.lstrip())]
        if (
            header.rstrip().endswith(":") and not header.lstrip().startswith("#")
            and line.strip() and line == prefix + line.lstrip() and "\t" not in prefix
            and tokens[0].string not in {"else", "elif", "finally", "except", "case"}
        ):
            return "    " + line, "Добавлен отступ для команды внутри блока."

    if "invalid syntax" in msg or "meant '=='" in msg:
        pos = _condition_equal(tokens)
        if pos is not None:
            return line[:pos] + "=" + line[pos:], "Для сравнения в условии нужно ==."

    if "Missing parentheses in call to 'print'" in msg and tokens[0].string == "print":
        start = tokens[0].end[1]
        args = line[start:end].lstrip()
        if not any(t.string in {";", ">>"} for t in tokens):
            return line[:start] + "(" + args + ")" + line[end:], "Добавлены скобки в print()."

    if "was never closed" in msg:
        pos = (error.offset or 0) - 1
        if 0 <= pos < len(line) and line[pos] in PAIRS:
            close = PAIRS[line[pos]]
            return line[:end] + close + line[end:], f"Добавлена закрывающая скобка «{close}»."

    mismatch = re.search(r"closing parenthesis '(.)' does not match opening parenthesis '(.)'", msg)
    if mismatch:
        wrong, opening = mismatch.groups()
        pos = (error.offset or 0) - 1
        if opening in PAIRS and 0 <= pos < len(line) and line[pos] == wrong:
            close = PAIRS[opening]
            return line[:pos] + close + line[pos + 1:], f"Скобка «{wrong}» заменена на «{close}»."
    return None


def _explain(error: SyntaxError) -> Note:
    msg = error.msg
    if isinstance(error, TabError):
        hint = "В отступах смешаны пробелы и табуляция. Используйте один способ."
    elif "expected an indented block" in msg:
        hint = "После двоеточия нужен блок с отступом. Добавьте четыре пробела или строку с pass."
    elif isinstance(error, IndentationError):
        hint = "Проверьте отступ. Выровняйте строку с остальными командами этого блока."
    elif "unterminated" in msg:
        hint = "Проверьте, где заканчивается строка. Возможно, не хватает кавычки."
    elif "never closed" in msg:
        hint = "Проверьте, где должна стоять закрывающая скобка."
    elif "outside function" in msg:
        hint = "Эту команду можно использовать только внутри функции."
    elif "outside loop" in msg or "not properly in loop" in msg:
        hint = "Эту команду можно использовать только внутри цикла."
    elif "invalid syntax" in msg:
        hint = "Проверьте выражение в этой и предыдущей строках."
    else:
        hint = "Проверьте синтаксис этой строки."
    return Note(error.lineno or 1, f"{hint} ({msg})")


def _bound_names(table: symtable.SymbolTable) -> set[str]:
    # Пропускаем имя во всём файле, даже если его определили в одной функции.
    names = {
        s.get_name() for s in table.get_symbols()
        if s.is_local() or s.is_imported() or s.is_assigned()
    }
    for child in table.get_children():
        names.update(_bound_names(child))
    return names


def _fix_names(code: str) -> tuple[str, list[Note]]:
    tree = ast.parse(code)
    nodes = list(ast.walk(tree))
    if any(isinstance(n, ast.alias) and n.name == "*" for n in nodes):
        return code, []
    bound = _bound_names(symtable.symtable(code, "<pyfix>", "exec"))
    calls = {n.func for n in nodes if isinstance(n, ast.Call)}
    edits = []
    for node in nodes:
        if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Load):
            continue
        replacement = CALLS.get(node.id) if node in calls else LITERALS.get(node.id)
        if replacement and node.id not in bound and replacement not in bound:
            edits.append((node.lineno, node.col_offset, node.id, replacement))

    # Позиции в AST измеряются в байтах UTF-8. Идём справа налево.
    lines = code.encode("utf-8").split(b"\n")
    notes = []
    for number, start, old, new in sorted(edits, reverse=True):
        line = lines[number - 1]
        end = start + len(old)
        if line[start:end] == old.encode():
            lines[number - 1] = line[:start] + new.encode() + line[end:]
            notes.append(Note(number, f"Возможная опечатка — {old} → {new}."))
    return b"\n".join(lines).decode("utf-8"), notes[::-1]


def _check(code: str) -> Result:
    lines = code.split("\n")
    changes = []
    for attempt in range(MAX_REPAIRS + 1):
        try:
            compile(code, "<pyfix>", "exec", dont_inherit=True)
        except SyntaxError as exc:
            number = exc.lineno or 1
            if attempt == MAX_REPAIRS or number > len(lines):
                return Result(code, tuple(changes), _explain(exc))
            repair = _repair(lines, number, exc)
            if not repair:
                return Result(code, tuple(changes), _explain(exc))
            lines[number - 1], message = repair
            changes.append(Note(number, message))
            code = "\n".join(lines)
        else:
            break

    candidate, names = _fix_names(code)
    if names:
        try:
            compile(candidate, "<pyfix>", "exec", dont_inherit=True)
        except SyntaxError:
            return Result(code, tuple(changes))
        code = candidate
        changes.extend(names)
    return Result(code, tuple(sorted(changes, key=lambda note: note.line)))


def fix(source: str) -> Result:
    """Проверить исходный текст без запуска программы. Частичный результат имеет error."""
    if "\x00" in source:
        return Result(source, (), Note(1, "В коде есть нулевой байт. Проверьте формат файла."))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return _check(source)
    except (RecursionError, OverflowError):
        return Result(source, (), Note(1, "Слишком сложное выражение. Проверьте его по частям."))
