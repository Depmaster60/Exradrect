"""The supplied Extrad mark, prepared on transparent surfaces at native UI sizes."""
from pathlib import Path
import tkinter as tk


def load_icons(root):
    assets = Path(__file__).with_name('assets')
    window_icon = tk.PhotoImage(master=root, file=str(assets/'extrad.png'))
    navigation_icon = tk.PhotoImage(master=root, file=str(assets/'extrad-40.png'))
    return window_icon, navigation_icon
