"""Find a portable website, an existing v1 installation, or a chosen checkout."""
from hashlib import sha256
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

REPO_URL = "https://github.com/thibaup/sparta-bornem"
BRANCH = "main"
FROZEN = getattr(sys, "frozen", False)
HOME = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]
_selected = None


def is_site(path):
    return all((path / name).is_file() for name in (
        "index.html", "_header.html", "html/nieuws/nieuws-data.json",
        "html/wedstrijden/json/kalender.json"))


def settings_file(home):
    key = sha256(os.path.normcase(str(home)).encode()).hexdigest()[:20]
    return Path(os.getenv("LOCALAPPDATA") or Path.home()) / "Thiberta Studio" / f"website-{key}.txt"


def discover(home, saved=None):
    for path in (home / "Website", home):
        if is_site(path):
            return path
    if saved is not None:
        try:
            path = Path(saved.read_text(encoding="utf-8").strip())
            if path.is_absolute() and is_site(path):
                return path
        except (OSError, ValueError):
            pass
    return None


def site_root():
    return _selected or discover(HOME, settings_file(HOME)) or HOME / "Website"


def use_site(path):
    global _selected
    folder = Path(path).resolve()
    if not is_site(folder):
        raise ValueError(f"Geen volledige Sparta Bornem-website in {folder}")
    _selected = folder


def clone_site(destination):
    if destination.exists():
        raise FileExistsError("Kies een map waar nog geen map Website in staat.")
    try:
        result = subprocess.run(
            ["git", "clone", "--depth", "1", "--single-branch", "--branch", BRANCH,
             REPO_URL + ".git", str(destination)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=900,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError as error:
        raise RuntimeError("Installeer eerst Git voor Windows via git-scm.com en open de editor opnieuw.") from error
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Downloaden mislukt.")


def choose_site():
    """Called before importing config, which builds all the tab paths."""
    global _selected
    if is_site(site_root()):
        return True
    window = tk.Tk()
    window.title("Sparta Bornem   ·   Website openen")
    window.resizable(False, False)
    area = ttk.Frame(window, padding=24)
    area.pack(fill="both", expand=True)
    ttk.Label(area, text="Waar staat je website?", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(area, text="Kies de map met index.html om verder te werken met je eigen bestanden.\n"
              "Heb je nog geen kopie? Download de website via Git naar een nieuwe map.",
              justify="left").pack(anchor="w", pady=(8, 18))
    progress = ttk.Progressbar(area, mode="indeterminate")
    results = queue.SimpleQueue()

    def finish(folder):
        global _selected
        if not is_site(folder):
            messagebox.showwarning("Onvolledige website", "Kies de hoofdmap van Sparta Bornem met index.html, "
                                   "de nieuwsberichten en de kalender.", parent=window)
            return
        _selected = folder
        try:
            location = settings_file(HOME)
            location.parent.mkdir(parents=True, exist_ok=True)
            location.write_text(str(folder), encoding="utf-8")
        except OSError:
            messagebox.showwarning("Voorkeur niet bewaard", "Kies bij de volgende start opnieuw je websitemap.",
                                   parent=window)
        window.destroy()

    def pick():
        folder = filedialog.askdirectory(parent=window, title="Kies de bestaande websitemap", mustexist=True)
        if folder:
            finish(Path(folder))

    def download():
        parent = filedialog.askdirectory(parent=window, title="Waar wil je de map Website maken?", mustexist=True)
        if not parent:
            return
        folder = Path(parent) / "Website"
        if folder.exists():
            messagebox.showinfo("De map Website bestaat al",
                                "Open die map via ‘Bestaande website openen’ of kies een andere locatie.", parent=window)
            return
        for button in buttons:
            button.configure(state="disabled")
        window.protocol("WM_DELETE_WINDOW", window.bell)
        progress.pack(fill="x", pady=(14, 0))
        progress.start(15)

        def worker():
            try:
                clone_site(folder)
                results.put(None)
            except Exception as error:
                results.put(error)

        def poll():
            if results.empty():
                window.after(100, poll)
                return
            error = results.get_nowait()
            progress.stop()
            progress.pack_forget()
            window.protocol("WM_DELETE_WINDOW", window.destroy)
            for button in buttons:
                button.configure(state="normal")
            if error:
                messagebox.showerror("Downloaden mislukt", str(error), parent=window)
            else:
                finish(folder)

        threading.Thread(target=worker, daemon=True).start()
        window.after(100, poll)

    row = ttk.Frame(area)
    row.pack(fill="x")
    buttons = (ttk.Button(row, text="Bestaande website openen…", command=pick),
               ttk.Button(row, text="Nieuwe kopie downloaden…", command=download))
    for button in buttons:
        button.pack(side="left", padx=(0, 10), ipady=4)
    window.update_idletasks()
    x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
    y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 2)
    window.geometry(f"+{x}+{y}")
    window.mainloop()
    return _selected is not None
