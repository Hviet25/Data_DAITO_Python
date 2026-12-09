"""Look of the whole app (macOS-like, dark only): colours, customtkinter defaults, title bar, animation.

Change a colour here and every tool follows. Tools should not set their own button / panel colours:
a plain CTkButton is the grey secondary button, layout.widgets.PrimaryButton is the blue main action.
"""
import ctypes
import sys
import time

import customtkinter as ctk

# Surfaces, from back to front
WINDOW = "#1E1E1F"
SIDEBAR = "#29292B"
CARD = "#29292B"
TILE = "#353538"       # raised block on a card
FIELD = "#1C1C1E"      # entries, text boxes, tables
BORDER = "#48484B"
SEPARATOR = "#39393C"

# Controls
ACCENT, ACCENT_HOVER = "#0071E3", "#0A7CF0"
CONTROL, CONTROL_HOVER = "#454549", "#525257"
SELECTED = "#6A6A70"   # chosen segment
DISABLED = "#38383B"
NAV_HOVER = "#38383B"

# Text
TEXT = "#F2F2F4"
MUTED = "#A1A1A8"
TEXT_DISABLED = "#85858C"
OK_TEXT = "#32D158"
WARN_TEXT = "#FFB340"
ERROR_TEXT = "#FF6961"
BLUE_TEXT = "#5EB0FF"

FONT = "Segoe UI"


def apply_theme(root):
    """Set the defaults of every customtkinter widget. Call before creating any of them."""
    button = dict(fg_color=CONTROL, hover_color=CONTROL_HOVER, text_color=TEXT, text_color_disabled=TEXT_DISABLED)
    toggle = dict(fg_color=ACCENT, hover_color=ACCENT_HOVER, border_color="#7C7C82", text_color=TEXT,
                  text_color_disabled=TEXT_DISABLED)
    changes = {
        "CTk": dict(fg_color=WINDOW),
        "CTkToplevel": dict(fg_color=WINDOW),
        "CTkFrame": dict(corner_radius=10, fg_color=CARD, top_fg_color=TILE, border_color=BORDER),
        "CTkButton": dict(corner_radius=8, border_color=BORDER, **button),
        "CTkLabel": dict(text_color=TEXT),
        "CTkEntry": dict(corner_radius=8, border_width=1, fg_color=FIELD, border_color=BORDER, text_color=TEXT,
                         placeholder_text_color="#8A8A91"),
        "CTkCheckBox": dict(corner_radius=5, border_width=1, checkmark_color="#FFFFFF", **toggle),
        "CTkRadioButton": dict(border_width_checked=5, border_width_unchecked=1, **toggle),
        "CTkSwitch": dict(fg_color="#4A4A4E", progress_color=ACCENT, button_color="#FFFFFF", button_hover_color="#FFFFFF",
                          text_color=TEXT, text_color_disabled=TEXT_DISABLED),
        "CTkProgressBar": dict(fg_color="#3F3F43", progress_color=ACCENT),
        "CTkSlider": dict(fg_color="#3F3F43", progress_color=ACCENT, button_color="#FFFFFF", button_hover_color="#E5E5EA"),
        "CTkOptionMenu": dict(corner_radius=8, fg_color=CONTROL, button_color=CONTROL_HOVER, button_hover_color="#626268",
                              text_color=TEXT, text_color_disabled=TEXT_DISABLED),
        "CTkComboBox": dict(corner_radius=8, border_width=1, fg_color=FIELD, border_color=BORDER, button_color=BORDER,
                            button_hover_color="#626268", text_color=TEXT, text_color_disabled=TEXT_DISABLED),
        "CTkScrollbar": dict(border_spacing=5, button_color="#5C5C61", button_hover_color="#7C7C82"),
        "CTkSegmentedButton": dict(corner_radius=8, border_width=2, fg_color="#3A3A3D", unselected_color="#3A3A3D",
                                   unselected_hover_color="#48484C", selected_color=SELECTED, selected_hover_color=SELECTED,
                                   text_color=TEXT, text_color_disabled=TEXT_DISABLED),
        "CTkTextbox": dict(corner_radius=8, border_width=1, fg_color=FIELD, border_color=BORDER, text_color=TEXT,
                           scrollbar_button_color="#5C5C61", scrollbar_button_hover_color="#7C7C82"),
        "CTkScrollableFrame": dict(label_fg_color=TILE),
        "DropdownMenu": dict(fg_color="#323235", hover_color=ACCENT, text_color="#FFFFFF"),
        "CTkFont": dict(family=FONT),
    }
    for widget, values in changes.items():
        ctk.ThemeManager.theme[widget].update(values)
    root.configure(fg_color=WINDOW)
    # Class bindings, so the entries and text boxes of every tool get the blue focus ring
    for tk_class in ("Entry", "Text"):
        root.bind_class(tk_class, "<FocusIn>", _focus_in, add="+")
        root.bind_class(tk_class, "<FocusOut>", _focus_out, add="+")


def _focus_in(event):
    field = getattr(event.widget, "master", None)
    if isinstance(field, (ctk.CTkEntry, ctk.CTkTextbox, ctk.CTkComboBox)) and event.widget.cget("state") == "normal":
        if field.cget("border_color") != ACCENT:
            field.border_before_focus = field.cget("border_color")
            field.configure(border_color=ACCENT)


def _focus_out(event):
    field = getattr(event.widget, "master", None)
    before = getattr(field, "border_before_focus", None)
    if before is not None and field.cget("border_color") == ACCENT:
        field.configure(border_color=before)


def style_title_bar(window):
    """Paint the Windows title bar in the sidebar colour (Windows 11; older versions ignore it)."""
    if sys.platform != "win32":
        return
    window.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
    for attribute, color in ((35, SIDEBAR), (36, TEXT), (34, BORDER)):   # caption, caption text, window border
        red, green, blue = _rgb(color)
        value = ctypes.c_int(blue << 16 | green << 8 | red)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))


# ----------------------------------------------------------------------
# Animation
# ----------------------------------------------------------------------
def animate(widget, step, ms=160):
    """Call step(0..1, easing out) until ms have passed. A new animation on the same widget replaces the old one."""
    turn = widget.animation_turn = object()
    start = time.perf_counter()

    def tick():
        if widget.animation_turn is not turn or not widget.winfo_exists():
            return
        t = min(1.0, (time.perf_counter() - start) * 1000 / ms)
        step(1 - (1 - t) ** 3)
        if t < 1:
            widget.after(12, tick)
    tick()


def _rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(_rgb(a), _rgb(b)))
