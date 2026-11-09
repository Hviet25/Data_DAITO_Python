"""Shared by the UNEI tools (No6.Unei, No19.Unei): template lookup, card layout, background jobs."""
import gc
import os
import queue
import sys
import threading
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

_APP_ROOT = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
TEMPLATE_DIR = _APP_ROOT / "driver" / "unei_templates"
START_DIR = os.path.join(os.path.expanduser("~"), "Downloads")


def template_path(name):
    """Full path of a bundled template, or "" so the user is asked to choose one."""
    path = TEMPLATE_DIR / name
    return str(path) if path.is_file() else ""


def today_mmdd():
    """Run date in MMDD format"""
    return datetime.now().strftime("%m%d")


def surface():
    """Tab background as a (light, dark) pair. CTkTabview fixes "transparent" children to the colour
    of the theme active when they were created, so they would stay dark after switching to light."""
    return ctk.ThemeManager.theme["CTkFrame"]["fg_color"]


class JobWarning(Exception):
    """Nothing to do, such as no rows found: shown as a warning, not as a failure."""


class FileChecklist(ctk.CTkFrame):
    """A list of files where several can be ticked and removed. The caller owns the paths list."""

    def __init__(self, master, paths, **kwargs):
        super().__init__(master, fg_color=surface(), **kwargs)
        self.paths = paths
        self.boxes = []
        self.refresh()

    def refresh(self):
        for box in self.boxes:
            box.destroy()
        self.boxes = [ctk.CTkCheckBox(self, text=os.path.basename(path), height=22) for path in self.paths]
        for box in self.boxes:
            box.pack(anchor="w", pady=2)

    def add(self, paths):
        for path in paths:
            if path not in self.paths:
                self.paths.append(path)
        self.refresh()

    def remove_ticked(self):
        keep = [path for path, box in zip(self.paths, self.boxes) if not box.get()]
        self.paths[:] = keep
        self.refresh()

    def clear(self):
        self.paths.clear()
        self.refresh()


class UneiTool(ctk.CTkFrame):
    """A tool page: title on top, cards in the middle, status and progress at the bottom.

    Excel files can take minutes, so work runs in a thread. The thread never touches a widget: it
    posts to a queue that the UI thread polls, which keeps the whole app responsive.
    """

    def __init__(self, master, title, ready_text, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.running = False
        self.run_buttons = []
        self._events = queue.Queue()
        self._poll_job = None
        self._on_done = self._on_error = None

        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 6))
        self.title_label = ctk.CTkLabel(
            self.header_frame, text=title, font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")
        )
        self.title_label.pack(side="left")

        self.footer_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.footer_frame.grid(row=2, column=0, sticky="ew", padx=24, pady=(4, 16))
        self.footer_frame.grid_columnconfigure(0, weight=1)
        self.progress_bar = ctk.CTkProgressBar(self.footer_frame, height=10, corner_radius=5)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, sticky="ew")
        self.status = ctk.StringVar(value=ready_text)
        ctk.CTkLabel(
            self.footer_frame, textvariable=self.status, font=ctk.CTkFont(size=12), text_color="gray60", anchor="w"
        ).grid(row=1, column=0, sticky="ew")

    # --- layout ------------------------------------------------------------------------------

    def tabbed_body(self, tab_names):
        """Tabs that scroll, so every field stays reachable in the smallest window."""
        body = ctk.CTkTabview(self, corner_radius=12)
        body.grid(row=1, column=0, sticky="nsew", padx=24)
        for name in tab_names:
            body.add(name)
        return body, self.fresh_pages(body, tab_names)

    def fresh_pages(self, body, tab_names):
        """Empty the tabs, ready to be filled. Keeping the tabview also keeps the tab on show."""
        self.run_buttons = []
        pages = []
        for name in tab_names:
            for child in body.tab(name).winfo_children():
                child.destroy()
            # The run button stays outside the scrolling area, so it is always in view.
            action_bar = ctk.CTkFrame(body.tab(name), fg_color=surface())
            action_bar.pack(side="bottom", fill="x")
            page = ctk.CTkScrollableFrame(body.tab(name), fg_color=surface())
            page.pack(fill="both", expand=True)
            page.action_bar = action_bar
            pages.append(page)
        return pages

    @staticmethod
    def section(parent, title):
        card = ctk.CTkFrame(parent, fg_color=surface())
        card.pack(fill="x", padx=2, pady=2)
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(8, 2)
        )
        return card

    @staticmethod
    def file_row(card, row, label, variable, button_text, command):
        ctk.CTkLabel(card, text=label, font=ctk.CTkFont(size=12)).grid(row=row, column=0, sticky="w", padx=(14, 8), pady=4)
        ctk.CTkEntry(card, textvariable=variable, height=32, corner_radius=8).grid(row=row, column=1, sticky="ew", pady=4)
        ctk.CTkButton(card, text=button_text, width=90, height=32, corner_radius=8, command=command).grid(
            row=row, column=2, padx=(8, 14), pady=4
        )

    @staticmethod
    def value_row(card, row, label, variable, note="", width=80):
        ctk.CTkLabel(card, text=label, font=ctk.CTkFont(size=12)).grid(row=row, column=0, sticky="w", padx=(14, 8), pady=4)
        holder = ctk.CTkFrame(card, fg_color=surface())
        holder.grid(row=row, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=4)
        entry = ctk.CTkEntry(holder, textvariable=variable, height=32, corner_radius=8, width=width)
        if width:
            entry.pack(side="left")
        else:
            entry.pack(side="left", fill="x", expand=True)
        if note:
            ctk.CTkLabel(holder, text=note, font=ctk.CTkFont(size=12), text_color="gray60").pack(side="left", padx=8)

    @staticmethod
    def note(card, row, text):
        ctk.CTkLabel(card, text=text, justify="left", anchor="w", font=ctk.CTkFont(size=12)).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 8)
        )

    def run_button(self, page, text, command):
        button = ctk.CTkButton(
            page.action_bar, text=text, height=42, corner_radius=8, command=command,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"), fg_color="#10b981", hover_color="#059669",
            state="disabled" if self.running else "normal",
        )
        button.pack(fill="x", padx=8, pady=(6, 4))
        self.run_buttons.append(button)
        return button

    # --- background jobs ---------------------------------------------------------------------

    def run_job(self, work, on_done, on_error=None):
        """Run work(report) in a thread, then call on_done(result) on the UI thread."""
        if self.running:
            return
        self.running = True
        self._on_done, self._on_error = on_done, on_error
        self._events = events = queue.Queue()
        # Dead widgets must be cleaned up here. Collected on the worker, each Tk call has to wait for
        # the UI thread, which slowed a 3-second job to several minutes after a language switch.
        gc.collect()
        self._set_buttons("disabled")
        self.progress_bar.set(0)

        def report(status=None, progress=None):
            events.put(("update", status, progress))

        def target():
            try:
                events.put(("done", work(report)))
            except JobWarning as warning:
                events.put(("warning", warning))
            except Exception as error:  # includes a file left open in Excel
                events.put(("error", error))

        threading.Thread(target=target, daemon=True).start()
        self._poll_job = self.after(50, self._poll_events)

    def _poll_events(self):
        self._poll_job = None
        # Only the latest values are shown: a worker can post far more updates than are worth
        # drawing, and redrawing for each of them would itself freeze the window.
        status = progress = finished = None
        try:
            while finished is None:
                event = self._events.get_nowait()
                if event[0] == "update":
                    status = event[1] if event[1] is not None else status
                    progress = event[2] if event[2] is not None else progress
                else:
                    finished = event
        except queue.Empty:
            pass
        if status is not None:
            self.status.set(status)
        if progress is not None:
            self.progress_bar.set(progress / 100)
        if finished is not None:
            self._finish(finished)
        else:
            self._poll_job = self.after(50, self._poll_events)

    def _finish(self, event):
        self.running = False
        self._set_buttons("normal")
        kind, value = event
        if kind == "done":
            self._on_done(value)
        elif kind == "warning":
            self.show_warning(str(value))
        elif self._on_error:
            self._on_error(value)
        else:
            self.show_error(value)

    def _set_buttons(self, state):
        for button in self.run_buttons:
            button.configure(state=state)

    def show_warning(self, message):
        self.status.set(message.splitlines()[0])
        messagebox.showwarning(self.warning_title(), message)

    def show_error(self, error):
        self.status.set(self.error_status())
        messagebox.showerror(self.error_title(), str(error))

    def warning_title(self):
        return "Warning"

    def error_title(self):
        return "Error"

    def error_status(self):
        return "Error"

    def destroy(self):
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None
        super().destroy()
