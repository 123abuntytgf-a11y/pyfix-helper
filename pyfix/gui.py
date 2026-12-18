"""Оконный интерфейс PyFix."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .ai import AIError, Review
from .core import fix
from .editor import MINT, MUTED, PANEL, RED, TEXT, Editor
from .files import read_source, save_copy

BG = "#0e1520"
BUTTON = "#2a384d"
SAMPLE = """def greet(name)
    return f"Привет, {name}!"

users = ["Маша", "Иван"]
for user in users:
    if user = "Маша":
        pritn(greet(user))
"""


def label(parent, title, size=11, color=TEXT, bold=False):
    return tk.Label(
        parent, text=title, bg=parent["bg"], fg=color, anchor="w",
        font=("Segoe UI", size, "bold" if bold else "normal"),
    )


def button(parent, title, action, primary=False):
    return tk.Button(
        parent, text=title, command=action, relief="flat", borderwidth=0,
        font=("Segoe UI", 10, "bold"), cursor="hand2", padx=14, pady=7,
        fg=BG if primary else TEXT, bg=MINT if primary else BUTTON,
        activebackground="#9af4da" if primary else "#394d68",
        activeforeground=BG if primary else TEXT, disabledforeground="#70829b",
        highlightthickness=0,
    )


class ReviewDialog(simpledialog.Dialog):
    """Запрос отправляется только по отдельному нажатию на кнопку отправки."""

    def body(self, master):
        self.configure(bg=BG)
        master.configure(bg=BG)
        label(master, "Что пошло не так?", 15, TEXT, True).pack(anchor="w", padx=12, pady=(8, 2))
        label(master, "Вставьте текст ошибки или опишите ожидаемый результат. Это необязательно.",
              10, MUTED).pack(anchor="w", padx=12)
        self.details = tk.Text(
            master, bg=PANEL, fg=TEXT, insertbackground=MINT, font="TkFixedFont",
            width=70, height=7, wrap="word", borderwidth=0, padx=10, pady=10,
        )
        self.details.pack(fill="both", expand=True, padx=12, pady=12)
        warning = label(master, "Весь код слева и описание будут отправлены в OpenAI через Codex.\n"
                        "Удалите пароли, ключи и личные данные перед отправкой.", 10, MUTED)
        warning.configure(justify="left")
        warning.pack(anchor="w", padx=12)
        return self.details

    def buttonbox(self):
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=16, pady=14)
        button(bar, "Отправить в Codex", self.ok, True).pack(side="right")
        button(bar, "Отмена", self.cancel).pack(side="right", padx=10)
        self.bind("<Escape>", self.cancel)

    def apply(self):
        self.result = self.details.get("1.0", "end-1c").strip()


class App:
    def __init__(self, root):
        self.root = root
        root.title("PyFix — помощник для Python")
        root.configure(bg=BG)
        root.geometry("1140x740")
        root.minsize(910, 610)
        self.path = None
        self.original = ""
        self.checked = None
        self.notes = []
        self.review = None

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            "TScrollbar", background="#324459", troughcolor=PANEL, bordercolor=PANEL,
            arrowcolor=MUTED, darkcolor=PANEL, lightcolor=PANEL, arrowsize=11,
        )
        style.map("TScrollbar", background=[("active", "#4c637e")])

        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=24, pady=(18, 16))
        label(top, "</>", 17, MINT, True).pack(side="left")
        label(top, "PyFix", 20, TEXT, True).pack(side="left", padx=(6, 14))
        button(top, "Новый", lambda: self.load("")).pack(side="left", padx=(10, 8))
        button(top, "Пример", self.example).pack(side="left")
        self.ai_button = button(top, "Разобрать с ИИ", self.ask_ai, True)
        self.ai_button.pack(side="right")
        button(top, "Проверить и исправить   Ctrl ↵", self.check).pack(side="right", padx=10)

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=24)
        body.columnconfigure((0, 1), weight=1, uniform="editors")
        body.rowconfigure(0, weight=1)
        for col in (0, 1):
            box = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground="#29384a")
            box.grid(row=0, column=col, sticky="nsew", padx=(8, 0) if col else (0, 8))
            bar = tk.Frame(box, bg=PANEL)
            bar.pack(fill="x", padx=14, pady=10)
            editor = Editor(box, readonly=bool(col))
            editor.pack(fill="both", expand=True)
            if col == 0:
                self.source = editor
                label(bar, "Исходный код", 12, TEXT, True).pack(side="left")
                button(bar, "Открыть .py", self.open_file).pack(side="right")
            else:
                self.output = editor
                self.output_title = label(bar, "Результат", 12, TEXT, True)
                self.output_title.pack(side="left")
                self.save_button = button(bar, "Сохранить как…", self.save)
                self.save_button.pack(side="right")
                self.copy_button = button(bar, "Копировать", self.copy)
                self.copy_button.pack(side="right", padx=(0, 8))

        bottom = tk.Frame(root, bg=PANEL)
        bottom.pack(fill="x", padx=24, pady=(16, 0))
        self.status = label(bottom, "", 11, MINT, True)
        self.status.pack(fill="x", padx=14, pady=(10, 4))
        self.log = tk.Listbox(
            bottom, font=("Segoe UI", 11), bg=PANEL, fg=TEXT, height=4,
            highlightthickness=0, relief="flat", selectbackground=BUTTON,
            selectforeground=TEXT, activestyle="none", borderwidth=0, exportselection=False,
        )
        scroll = ttk.Scrollbar(bottom, command=self.log.yview)
        scroll.pack(side="right", fill="y")
        horizontal = ttk.Scrollbar(bottom, orient="horizontal", command=self.log.xview)
        self.log.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.log.pack(fill="x", padx=(16, 0), pady=(0, 4))
        horizontal.pack(fill="x", padx=(16, 0), pady=(0, 6))
        self.log.bind("<<ListboxSelect>>", self.jump)
        footer = tk.Frame(root, bg=BG)
        footer.pack(fill="x", padx=24, pady=10)
        self.mode = label(footer, "Локальная проверка без запуска кода", 10, MUTED)
        self.mode.pack(side="right")
        self.info = label(footer, "", 10, MUTED)
        self.info.pack(side="left")

        self.source.text.bind("<<Modified>>", self.edited)
        root.bind("<Control-Return>", self.check)
        root.bind("<Control-o>", self.open_file)
        root.bind("<Control-s>", self.save)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.example()
        self.source.text.focus_set()

    def confirm_discard(self):
        return self.source.get() == self.original or messagebox.askyesno(
            "Несохранённый код", "Закрыть отредактированный исходник без сохранения?",
            parent=self.root,
        )

    def close(self):
        if self.confirm_discard():
            self.stop_review()
            self.root.destroy()

    def example(self):
        self.load(SAMPLE)

    def load(self, source, path=None):
        if not self.confirm_discard():
            return
        self.path = path
        self.original = source.replace("\r\n", "\n").replace("\r", "\n")
        self.source.set(self.original)
        name = path.name if path else "Пример" if source else "Новый файл"
        self.root.title(f"{name} — PyFix")
        self.check()
        self.source.text.focus_set()

    def open_file(self, event=None):
        name = filedialog.askopenfilename(
            parent=self.root, title="Открыть исходник",
            filetypes=[("Python", "*.py *.pyw"), ("Все файлы", "*.*")],
        )
        if name:
            try:
                self.load(read_source(Path(name)), Path(name))
            except (OSError, ValueError) as exc:
                messagebox.showerror("Не удалось открыть файл", str(exc), parent=self.root)

    def enable_actions(self, enabled):
        for widget in (self.copy_button, self.save_button):
            widget.configure(state="normal" if enabled else "disabled")

    def edited(self, event=None):
        if not self.source.text.edit_modified():
            return
        self.source.text.edit_modified(False)
        if self.checked is not None and self.source.get() != self.checked:
            self.reset()

    def reset(self):
        self.stop_review()
        self.checked = None
        self.notes = []
        self.log.delete(0, "end")
        self.output.set("")
        self.source.clear_tags()
        self.enable_actions(False)
        self.output_title.configure(text="Результат")
        self.status.configure(text="Вставьте код или откройте файл и нажмите Ctrl + Enter.", fg=MUTED)
        self.info.configure(text="Ожидает проверки")
        self.mode.configure(text="Локальная проверка без запуска кода")

    def ask_ai(self):
        if self.review:
            self.check()
            return
        source = self.source.get()
        if not source.strip():
            self.source.text.focus_set()
            self.status.configure(text="Сначала вставьте код слева или откройте файл.", fg=MUTED)
            return
        details = ReviewDialog(self.root, "Разобрать с ИИ").result
        if details is None or self.source.get() != source:
            return
        try:
            review = Review(source, details)
        except AIError as exc:
            messagebox.showwarning("Разбор с ИИ", str(exc), parent=self.root)
            return
        self.reset()
        self.review = review
        self.checked = source
        self.ai_button.configure(text="Отменить разбор")
        self.status.configure(text="Codex проверяет программу…", fg=MINT)
        self.mode.configure(text="Разбор с ИИ  ·  Codex")
        self.info.configure(text="Изменение исходника отменит ожидание ответа.")
        review.start()
        self.root.after(100, self.poll_review, review)

    def stop_review(self):
        if self.review:
            self.review.cancel()
            self.review = None
        self.ai_button.configure(text="Разобрать с ИИ")

    def poll_review(self, review):
        if self.review is not review:
            return
        if review.source != self.source.get():
            self.reset()
            return
        if review.is_alive():
            self.root.after(100, self.poll_review, review)
            return
        self.review = None
        self.ai_button.configure(text="Разобрать с ИИ")
        if review.result is None:
            self.check()
            messagebox.showwarning(
                "Показан результат локальной проверки",
                review.error or "Не удалось получить ответ Codex.", parent=self.root,
            )
            return
        self.show_result(review.source, review.result, ai=True)

    def check(self, event=None):
        source = self.source.get()
        self.reset()
        if not source.strip():
            return "break"
        self.show_result(source, fix(source))
        return "break"

    def show_result(self, source, result, ai=False):
        self.checked = source
        self.output.set(result.code)
        self.source.highlight()
        self.output.highlight()
        self.enable_actions(result.ok)
        self.notes = list(result.changes)
        if ai:
            self.mode.configure(text="Предложение ИИ  ·  Codex")
            self.output_title.configure(text="Вариант ИИ")
        if result.error:
            self.notes.insert(0, result.error)
            self.status.configure(text="Нужна ручная правка. Исправьте код слева и повторите проверку.", fg=RED)
            self.output_title.configure(text="Черновик")
        elif ai:
            summary = "ИИ предложил правки" if result.code != source else "ИИ оставил код без изменений"
            self.status.configure(text=f"{summary}. Синтаксис проверен. Проверьте логику.", fg=MINT)
        elif result.changes:
            self.status.configure(
                text=f"Синтаксис проверен  ·  Правок — {len(result.changes)}", fg=MINT,
            )
        else:
            self.status.configure(text="Синтаксис проверен. Правок нет.", fg=MINT)
            self.log.insert("end", "Логику программы и результат её работы проверьте отдельно.")
        for note in self.notes:
            is_error = note is result.error
            self.log.insert("end", f"Строка {note.line}     {note.text}")
            self.log.itemconfig("end", fg=RED if is_error else TEXT)
            if not ai or not is_error:
                self.source.mark(note.line, "error" if is_error else "change")
            if not ai or is_error:
                self.output.mark(note.line, "error" if is_error else "change")
        self.info.configure(text="Нажмите на пояснение, чтобы перейти к строке." if self.notes else "")
        if self.notes:
            self.show_line(self.notes[0].line)

    def show_line(self, number):
        for view in (self.source, self.output):
            view.text.see(f"{number}.0")

    def jump(self, event):
        selected = self.log.curselection()
        if selected and self.notes:
            self.show_line(self.notes[selected[0]].line)

    def copy(self):
        if self.copy_button["state"] == "normal" and self.checked == self.source.get():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.output.get())
            self.info.configure(text="Результат скопирован.")

    def save(self, event=None):
        if self.save_button["state"] != "normal" or self.checked != self.source.get():
            return
        stem = self.path.stem if self.path else "example"
        name = filedialog.asksaveasfilename(
            parent=self.root, title="Сохранить в новый файл", defaultextension=".py",
            initialfile=f"{stem}_fixed.py", filetypes=[("Python", "*.py")], confirmoverwrite=False,
        )
        if name:
            try:
                save_copy(Path(name), self.output.get())
            except OSError as exc:
                messagebox.showerror("Не удалось сохранить файл", str(exc), parent=self.root)
            else:
                self.info.configure(text=f"Сохранено — {Path(name).name}")


def launch():
    root = tk.Tk()
    App(root)
    root.mainloop()
