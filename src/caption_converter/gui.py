from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, font, messagebox

import customtkinter as ctk
from PIL import Image

from .core import convert_file


PAPER = "#f5eddc"
PANEL = "#fffbf3"
WELL = "#fff5e4"
INK = "#17120f"
MUTED = "#6f5d50"
LINE = "#e3d5c1"
ACCENT = "#d14f2f"
ACCENT_DARK = "#9f341a"


class CaptionConverterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Caption Converter")
        self._window_icon = tk.PhotoImage(master=root, file=str(Path(__file__).parent / "resources/app_icon.png"))
        self._apply_window_icon()
        # CTk schedules its Windows default icon after startup; apply ours afterward.
        self.root.after(300, self._apply_window_icon)
        self.root.geometry("1080x820")
        self.root.minsize(960, 780)
        self.files: list[Path] = []
        self.to_srt = tk.BooleanVar(master=root, value=True)
        self.to_vtt = tk.BooleanVar(master=root, value=True)
        self.to_ttml = tk.BooleanVar(master=root, value=True)
        self.status = tk.StringVar(master=root, value="Ready when you are.")
        self.queue_count = tk.StringVar(master=root, value="No files selected")
        self._build_styles()
        self._build_layout()

    def _apply_window_icon(self) -> None:
        self.root.iconphoto(True, self._window_icon)

    def _build_styles(self) -> None:
        ctk.set_appearance_mode("light")
        self.root.configure(fg_color=PAPER)
        available = set(font.families(self.root))
        self.serif = next((f for f in ("Georgia", "Times New Roman", "DejaVu Serif") if f in available), "Times")
        self.sans = "Helvetica" if sys.platform == "darwin" else "Arial"

    def label(self, parent, text="", *, size=14, color=INK, bold=False, serif=False, **kwargs):
        return ctk.CTkLabel(parent, text=text, text_color=color, anchor="w", height=0,
                            font=(self.serif if serif else self.sans, size, "bold" if bold else "normal"), **kwargs)

    def button(self, parent, text, command, *, primary=False, **kwargs):
        height = kwargs.pop("height", 42)
        return ctk.CTkButton(parent, text=text, command=command, height=height, corner_radius=21,
                             fg_color=ACCENT if primary else WELL,
                             hover_color=ACCENT_DARK if primary else "#f0e3cb",
                             text_color=PANEL if primary else INK, border_width=0 if primary else 1,
                             border_color=LINE, font=(self.sans, 13, "bold"), **kwargs)

    def _build_layout(self) -> None:
        shell = ctk.CTkFrame(self.root, fg_color=PAPER, corner_radius=0)
        shell.pack(fill="both", expand=True, padx=24, pady=22)
        shell.grid_columnconfigure(0, weight=1)
        shell.grid_rowconfigure(1, weight=1)

        hero = ctk.CTkFrame(shell, fg_color=PANEL, border_color=LINE, border_width=1, corner_radius=28)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        hero.grid_columnconfigure(0, weight=1)
        intro = ctk.CTkFrame(hero, fg_color="transparent")
        intro.grid(row=0, column=0, sticky="ew", padx=26, pady=18)
        self.label(intro, "CAPTIONS, MADE SIMPLE", size=11, color=ACCENT_DARK, bold=True).pack(anchor="w")
        self.label(intro, "Caption Converter", size=44, serif=True, bold=True).pack(anchor="w", pady=(4, 5))
        self.label(intro, "SRT, WebVTT & TTML. A little cleanup. A fresh format.", color=MUTED).pack(anchor="w")
        with Image.open(Path(__file__).parent / "resources/app_icon.png") as image:
            self._brand_image = ctk.CTkImage(light_image=image.copy(), dark_image=image.copy(), size=(86, 86))
        ctk.CTkLabel(hero, text="", image=self._brand_image).grid(row=0, column=1, padx=(12, 30), pady=18)

        workspace = ctk.CTkFrame(shell, fg_color="transparent")
        workspace.grid(row=1, column=0, sticky="nsew")
        workspace.grid_rowconfigure(0, weight=1)
        workspace.grid_columnconfigure((0, 1), weight=1, uniform="panels")
        source = ctk.CTkFrame(workspace, fg_color=PANEL, corner_radius=28, border_width=1, border_color=LINE)
        source.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        source.grid_columnconfigure(0, weight=1)
        source.grid_rowconfigure(3, weight=1)
        self._heading(source, "1. CHOOSE & CONVERT", "Your subtitle files")

        picker = ctk.CTkFrame(source, fg_color=WELL, border_color=LINE, border_width=1, corner_radius=20)
        picker.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 14))
        self.label(picker, "A new format starts here.", size=19, serif=True, bold=True).pack(padx=18, pady=(12, 0))
        self.label(picker, "Choose one or more .srt or .vtt files", size=13, color=MUTED).pack(padx=16, pady=(0, 8))
        self.button(picker, "Choose files…", self.add_files, width=160, height=34).pack(pady=(0, 12))

        queue_bar = ctk.CTkFrame(source, fg_color="transparent")
        queue_bar.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 6))
        self.label(queue_bar, textvariable=self.queue_count, size=12, color=MUTED).pack(side="left")
        queue_actions = ctk.CTkFrame(queue_bar, fg_color="transparent")
        queue_actions.pack(side="right")
        for text, action in [("Remove", self.remove_selected), ("Clear", self.clear_files)]:
            ctk.CTkButton(queue_actions, text=text, command=action, width=62, height=26, corner_radius=13,
                          fg_color="transparent", hover_color=WELL, text_color=ACCENT_DARK,
                          font=(self.sans, 12)).pack(side="left")

        queue = ctk.CTkFrame(source, fg_color=PANEL, corner_radius=14, border_width=1, border_color=LINE)
        queue.grid(row=3, column=0, sticky="nsew", padx=22)
        self.file_list = tk.Listbox(queue, height=3, bg=PANEL, fg=INK, borderwidth=0, relief="flat",
                                   activestyle="none", selectmode="extended", exportselection=False,
                                   selectbackground="#f4d9bd", selectforeground=INK, highlightthickness=0,
                                   font=(self.sans, 12))
        self.file_list.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=10)
        scroll = ctk.CTkScrollbar(queue, command=self.file_list.yview, width=12, fg_color=PANEL,
                                  button_color=LINE, button_hover_color=MUTED)
        scroll.pack(side="right", fill="y", padx=(0, 6), pady=10)
        self.file_list.configure(yscrollcommand=scroll.set)

        self.label(source, "OUTPUT FORMATS", size=11, color=ACCENT_DARK, bold=True).grid(
            row=4, column=0, sticky="w", padx=24, pady=(16, 9))
        formats = ctk.CTkFrame(source, fg_color="transparent")
        formats.grid(row=5, column=0, sticky="ew", padx=22)
        formats.grid_columnconfigure((0, 1, 2), weight=1, uniform="formats")
        for col, (name, var) in enumerate((("SRT", self.to_srt), ("WebVTT", self.to_vtt), ("TTML", self.to_ttml))):
            tile = ctk.CTkFrame(formats, fg_color=PANEL, corner_radius=14, border_width=1, border_color=LINE)
            tile.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 4, 0 if col == 2 else 4))
            ctk.CTkCheckBox(tile, text=name, variable=var, width=80, height=40, checkbox_width=18,
                            checkbox_height=18, corner_radius=5, border_width=2, border_color=LINE,
                            fg_color=ACCENT, hover_color=ACCENT_DARK, text_color=INK,
                            font=(self.sans, 12, "bold")).pack(padx=9, pady=3)
        self.button(source, "Convert files", self.convert, primary=True).grid(
            row=6, column=0, sticky="ew", padx=22, pady=(16, 10))
        self.label(source, "Files stay local. Outputs save beside the originals.", size=11, color=MUTED).grid(
            row=7, column=0, padx=16, pady=(0, 20))

        output = ctk.CTkFrame(workspace, fg_color=PANEL, corner_radius=28, border_width=1, border_color=LINE)
        output.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        output.grid_columnconfigure(0, weight=1)
        output.grid_rowconfigure(1, weight=1)
        self._heading(output, "2. READY TO USE", "Generated files")
        self.results = ctk.CTkScrollableFrame(output, fg_color=PANEL, corner_radius=18,
                                            scrollbar_button_color=LINE, scrollbar_button_hover_color=MUTED)
        self.results.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 12))
        self.results.grid_columnconfigure(0, weight=1)
        self.empty_state = ctk.CTkFrame(self.results, fg_color=WELL, corner_radius=20)
        self.empty_state.grid(row=0, column=0, sticky="ew", padx=6)
        self.label(self.empty_state, "A fresh start for your captions.", size=19, serif=True, bold=True).pack(padx=18, pady=(40, 8))
        self.label(self.empty_state, "Choose your files and output formats.\nConverted files will appear here.",
                   color=MUTED, justify="center").pack(padx=16, pady=(0, 40))
        self._result_row = 0
        self.log = ctk.CTkTextbox(output, height=78, fg_color=WELL, text_color=MUTED, corner_radius=14,
                                  border_width=0, font=(self.sans, 11), wrap="word")
        self.log.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 20))
        self.log.insert("1.0", "Ready. Conversion details will appear here.\n")
        self.log.configure(state="disabled")
        footer = ctk.CTkFrame(shell, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self.label(footer, textvariable=self.status, size=12, color=MUTED).pack(side="left")
        self.label(footer, "DESKTOP / LOCAL & PRIVATE", size=10, color=ACCENT_DARK, bold=True).pack(side="right")

    def _heading(self, parent, kicker, title):
        heading = ctk.CTkFrame(parent, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 12))
        self.label(heading, kicker, size=11, color=ACCENT_DARK, bold=True).pack(anchor="w")
        self.label(heading, title, size=29, serif=True, bold=True).pack(anchor="w", pady=(4, 0))

    def append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _sync_queue(self) -> None:
        count = len(self.files)
        self.queue_count.set(f"{count} file{'s' if count != 1 else ''} selected" if count else "No files selected")
        self.status.set(f"{count} file(s) queued." if count else "Ready when you are.")

    def add_files(self) -> None:
        paths = filedialog.askopenfilenames(title="Select subtitle files",
                    filetypes=[("Subtitle files", "*.srt *.vtt"), ("All files", "*.*")])
        for raw in paths:
            path = Path(raw)
            if path not in self.files:
                self.files.append(path)
                self.file_list.insert("end", path.name)
        self._sync_queue()

    def remove_selected(self) -> None:
        for idx in reversed(self.file_list.curselection()):
            self.file_list.delete(idx)
            self.files.pop(idx)
        self._sync_queue()

    def clear_files(self) -> None:
        self.files.clear()
        self.file_list.delete(0, "end")
        self._sync_queue()

    def _reset_results(self) -> None:
        for child in self.results.winfo_children():
            child.destroy()
        self._result_row = 0

    def _show_result(self, path: Path, outputs: list[Path], error: str = "") -> None:
        card = ctk.CTkFrame(self.results, fg_color=WELL, corner_radius=18, border_width=1,
                            border_color="#dfb5a6" if error else LINE)
        card.grid(row=self._result_row, column=0, sticky="ew", padx=6, pady=(0, 10))
        self._result_row += 1
        card.grid_columnconfigure(0, weight=1)
        title = self.label(card, "FAILED · NEEDS REVIEW" if error else "Converted", size=11,
                           color=ACCENT_DARK if error else "#45613a", bold=True)
        title.grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))
        name = self.label(card, path.name, size=14, bold=True, wraplength=330)
        name.grid(row=1, column=0, sticky="w", padx=16)
        detail = self.label(card, f"{path}\n\n{error}" if error else "\n".join(p.name for p in outputs),
                            size=12, color=MUTED, wraplength=330, justify="left")
        detail.grid(row=2, column=0, sticky="w", padx=16, pady=(6, 12))
        card.bind("<Configure>", lambda e: [label.configure(wraplength=max(180, e.width - 32)) for label in (name, detail)])
        if not error:
            self.button(card, "Open output folder", lambda p=path.parent: self.open_folder(p), height=32,
                         width=150).grid(row=3, column=0, sticky="w", padx=16, pady=(0, 14))

    def open_folder(self, path: Path) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(str(path))
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        except OSError as exc:
            messagebox.showwarning("Open output folder", f"Your files are saved in {path}\n\n{exc}")

    def convert(self) -> None:
        if not self.files:
            messagebox.showwarning("No files", "Add at least one .srt or .vtt file.")
            return
        if not any((self.to_srt.get(), self.to_vtt.get(), self.to_ttml.get())):
            messagebox.showwarning("No outputs selected", "Select at least one output format.")
            return
        success = failures = 0
        failed_paths: list[Path] = []
        self._reset_results()
        self.append_log("Starting conversion batch...")
        for path in self.files:
            try:
                outputs = convert_file(path, self.to_srt.get(), self.to_vtt.get(), self.to_ttml.get())
            except Exception as exc:
                self.append_log(f"Failed {path.name}: {exc}")
                self._show_result(path, [], str(exc))
                failures += 1
                failed_paths.append(path)
            else:
                names = ", ".join(output.name for output in outputs)
                self.append_log(f"Converted {path.name} -> {names}")
                self._show_result(path, outputs)
                success += 1
            self.root.update_idletasks()
        self.status.set(f"Finished. Success: {success}. Failed: {failures}.")
        if failures:
            messagebox.showwarning("Conversion finished",
                f"Converted {success} file(s). {failures} failed.\n\nFailed files:\n"
                + "\n".join(str(path) for path in failed_paths)
                + "\n\nSee the Failed cards for details. Original files are preserved.")
        else:
            messagebox.showinfo("Conversion finished", f"Converted {success} file(s).")


def launch_gui() -> None:
    ctk.set_appearance_mode("light")
    root = ctk.CTk(className="CaptionConverter")
    CaptionConverterApp(root)
    root.mainloop()
