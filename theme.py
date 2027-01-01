"""The look of Archipelago's client, for Tk.

The text colours are those of its data/client.kv. The others are what its toolkit works out from that
file's theme (Lightsteelblue, VIBRANT, dark), read from the toolkit itself. Roboto is its font.
"""
import ctypes
import os
from tkinter import ttk

TEXT = {"red": "#EE0000", "green": "#00FF7F", "yellow": "#FAFAD2", "blue": "#6495ED", "magenta": "#EE00EE", "cyan": "#00EEEE", "slateblue": "#6D8BE8",
        "plum": "#AF99EF", "salmon": "#FA8072", "white": "#FFFFFF", "orange": "#FF7700", "black": "#000000"}
BACK, LOG, LOW, HIGH, HIGHEST = "#000E25", "#000000", "#00132E", "#001F44", "#00254F"
PRIMARY, ON_PRIMARY, CHOSEN, SOFT, LINE, WHITE = "#65B3FF", "#003053", "#005DB6", "#96ACD4", "#33486B", "#FFFFFF"
FONT, BOLD, SMALL = ("Roboto", 11), ("Roboto", 11, "bold"), ("Roboto", 10)


def apply(root):
    for name in ("Roboto-Regular.ttf", "Roboto-Bold.ttf"):
        ctypes.windll.gdi32.AddFontResourceExW(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", name), 0x10, 0)     # for this program only
    root.iconbitmap(default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico"))
    root.configure(background=BACK)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BACK, foreground=WHITE, font=FONT, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, troughcolor=LOW,
                    fieldbackground=LOW, selectbackground=CHOSEN, selectforeground=WHITE, insertcolor=WHITE, arrowcolor=PRIMARY, focuscolor=PRIMARY)
    style.configure("TButton", background=HIGH, foreground=PRIMARY, padding=(10, 4), relief="flat", borderwidth=1)
    style.map("TButton", background=[("disabled", LOW), ("active", HIGHEST)], foreground=[("disabled", LINE)])
    style.configure("Go.TButton", background=PRIMARY, foreground=ON_PRIMARY, font=BOLD, padding=(18, 6))
    style.map("Go.TButton", background=[("disabled", LOW), ("active", "#8CC6FF")], foreground=[("disabled", LINE)])
    style.configure("TLabelframe", background=BACK, bordercolor=LINE)
    style.configure("TLabelframe.Label", background=BACK, foreground=PRIMARY, font=BOLD)
    style.configure("TCheckbutton", indicatorbackground=LOW, indicatorforeground=ON_PRIMARY, indicatorsize=18, indicatormargin=(2, 2, 8, 2), padding=3)
    style.map("TCheckbutton", background=[("active", BACK)], foreground=[("disabled", LINE)], indicatorbackground=[("disabled", BACK), ("selected", PRIMARY)])
    style.configure("TEntry", padding=4)
    style.configure("TCombobox", padding=3, background=HIGH)
    style.map("TCombobox", fieldbackground=[("readonly", LOW)], background=[("active", HIGHEST)])
    style.configure("TMenubutton", background=LOW, foreground=WHITE, padding=(6, 3), relief="solid", borderwidth=1)
    style.map("TMenubutton", background=[("active", HIGH)])
    style.configure("Vertical.TScrollbar", background=HIGH, arrowcolor=PRIMARY, borderwidth=0)
    style.map("Vertical.TScrollbar", background=[("active", HIGHEST), ("disabled", LOW)])
    for name, value in {"*TCombobox*Listbox.background": LOW, "*TCombobox*Listbox.foreground": WHITE, "*TCombobox*Listbox.selectBackground": CHOSEN,
                        "*TCombobox*Listbox.selectForeground": WHITE, "*Menu.background": LOW, "*Menu.foreground": WHITE, "*Menu.activeBackground": CHOSEN,
                        "*Menu.selectColor": PRIMARY}.items():
        root.option_add(name, value)
