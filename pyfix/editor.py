"""Поле кода с номерами строк и подсветкой изменений."""

import io
import keyword
import tkinter as tk
import tokenize
from tkinter import font, ttk

PANEL = "#192331"
EDITOR = "#101923"
TEXT = "#eef3fc"
MUTED = "#a0b0c6"
MINT = "#65e4c4"
RED = "#ff969f"


class Editor(tk.Frame):
    def __init__(self, parent, readonly=False):
        super().__init__(parent, bg=EDITOR)
        self.readonly = readonly
        mono = font.nametofont("TkFixedFont").copy()
        mono.configure(size=12)
        self.mono = mono
        self.numbers = tk.Canvas(
            self, width=mono.measure("00000"), bg=EDITOR, highlightthickness=0
        )
        self.numbers.grid(row=0, column=0, sticky="ns")
        self.text = tk.Text(
            self, width=1, height=1, font=mono, wrap="none", undo=not readonly,
            bg=EDITOR, fg=TEXT, insertbackground=MINT, selectbackground="#365788",
            selectforeground="white", relief="flat", borderwidth=0, padx=8, pady=14,
            spacing1=2, spacing3=2, tabs=(mono.measure("    "),), highlightthickness=0,
        )
        self.text.grid(row=0, column=1, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        vertical = ttk.Scrollbar(self, command=self.text.yview)
        horizontal = ttk.Scrollbar(self, command=self.text.xview, orient="horizontal")
        vertical.grid(row=0, column=2, sticky="ns")
        horizontal.grid(row=1, column=1, sticky="ew")

        def scroll(first, last):
            vertical.set(first, last)
            self._draw_numbers()

        self.text.configure(yscrollcommand=scroll, xscrollcommand=horizontal.set)
        self.text.bind("<Configure>", self._draw_numbers)
        self.text.bind("<Control-a>", self._select_all)
        for tag, color in {"change": "#163932" if readonly else "#372e24", "error": "#482834"}.items():
            self.text.tag_configure(tag, background=color)
        for tag, color in {
            "keyword": "#cbadff", "string": "#9fe1af", "number": "#ffca82",
            "comment": "#8496ae", "function": "#83caff",
        }.items():
            self.text.tag_configure(tag, foreground=color)
        self.text.tag_raise("sel")
        if readonly:
            self.text.configure(state="disabled")
        else:
            self.text.bind("<Tab>", self._tab)

    def _select_all(self, event):
        self.text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def _tab(self, event):
        self.text.insert("insert", "    ")
        return "break"

    def _draw_numbers(self, event=None):
        self.numbers.delete("all")
        line = int(self.text.index("@0,0").split(".")[0])
        last_line = int(self.text.index("end-1c").split(".")[0])
        while line <= last_line and (info := self.text.dlineinfo(f"{line}.0")):
            self.numbers.create_text(
                self.numbers.winfo_width() - 3, info[1] + info[3] / 2,
                anchor="e", text=str(line), font=self.mono, fill="#70859f",
            )
            line += 1

    def get(self):
        return self.text.get("1.0", "end-1c")

    def set(self, code):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", code)
        self.text.mark_set("insert", "1.0")
        self.text.edit_reset()
        self.text.edit_modified(False)
        if self.readonly:
            self.text.configure(state="disabled")

    def mark(self, line, tag):
        self.text.tag_add(tag, f"{line}.0", f"{line}.end+1c")

    def clear_tags(self):
        for tag in self.text.tag_names():
            if tag != "sel":
                self.text.tag_remove(tag, "1.0", "end")

    def highlight(self):
        self.clear_tags()
        try:
            for t in tokenize.generate_tokens(io.StringIO(self.get()).readline):
                tag = {
                    tokenize.COMMENT: "comment", tokenize.NUMBER: "number", tokenize.STRING: "string",
                }.get(t.type)
                if t.type == tokenize.NAME:
                    if keyword.iskeyword(t.string):
                        tag = "keyword"
                    elif t.string in {"print", "range", "len", "input", "str", "int", "float"}:
                        tag = "function"
                if tag:
                    self.text.tag_add(tag, "%d.%d" % t.start, "%d.%d" % t.end)
        except (tokenize.TokenError, IndentationError):
            pass
