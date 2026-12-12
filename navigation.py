"""Keyboard search and shared modal windows."""
import datetime as dt
import os
import tkinter as tk
from tkinter import ttk
import config
from studio_style import PAPER


def parse_date(value):
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        return None


def event_name(event):
    return str(event.get("name") or event.get("title") or "Zonder titel")


def modal(root, title, width, height):
    dialog = tk.Toplevel(root, bg=PAPER)
    dialog.withdraw()
    dialog.title(title)
    dialog.transient(root)
    width = min(width, root.winfo_screenwidth()-40)
    height = min(height, root.winfo_screenheight()-90)
    left = min(root.winfo_screenwidth()-width-12, root.winfo_rootx()+(root.winfo_width()-width)//2)
    top = min(root.winfo_screenheight()-height-75, root.winfo_rooty()+max(30,(root.winfo_height()-height)//3))
    dialog.geometry(f"{width}x{height}+{max(0,left)}+{max(0,top)}")
    dialog.minsize(min(460,width),min(330,height))
    dialog.bind("<Escape>",lambda event:dialog.destroy())
    dialog.deiconify()
    dialog.grab_set()
    return dialog


def search(app):
    dialog = modal(app.root,"Zoeken in de website",660,510)
    content = ttk.Frame(dialog,padding=20)
    content.pack(fill="both",expand=True)
    ttk.Label(content,text="Waar wil je naartoe?",style="Title.TLabel").pack(anchor="w")
    ttk.Label(content,text="Zoek een onderdeel, artikel, activiteit, vraag of webpagina.",style="Desc.TLabel").pack(anchor="w",pady=(3,12))
    value = tk.StringVar()
    entry = ttk.Entry(content,textvariable=value)
    entry.pack(fill="x")
    footer = ttk.Label(content,style="Desc.TLabel")
    footer.pack(side="bottom",anchor="w",pady=(10,0))
    tree = ttk.Treeview(content,columns=("name","type"),show="headings",selectmode="browse")
    tree.heading("name",text="Resultaat",anchor="w")
    tree.heading("type",text="Onderdeel",anchor="w")
    tree.column("type",width=144,stretch=False)
    scroll = ttk.Scrollbar(content,orient="vertical",command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(fill="y",side="right",pady=(12,0))
    tree.pack(fill="both",expand=True,pady=(12,0))
    entries = [(name,"Navigatie",lambda k=k:app.go(k)) for k,name in app.labels.items()]
    entries.extend([("Nieuw artikel","Nieuws",app.new_article),("Activiteit plannen","Kalender",app.new_event)])
    items = app.tab_managers
    for a in items["news"].news_data:
        entries.append((a.get("title") or "Zonder titel","Nieuws",lambda i=a["id"]:app.article(i)))
    for index,e in enumerate(items["calendar"].full_calendar_json_data.get("events",[])):
        entries.append((event_name(e)+"  ·  "+str(e.get("date","")),"Kalender",lambda i=index:app.event(i)))
    for index,q in enumerate(items["faq"].entries):
        entries.append((q["question"],"Veelgestelde vragen",lambda i=index:app.question(i)))
    for path in items["text_editor"].html_files:
        entries.append((os.path.relpath(path, config.APP_BASE_DIR).replace("\\","/"),"Webpagina",lambda p=path:app.page(p)))

    def refresh(*args):
        terms = value.get().casefold().split()
        tree.delete(*tree.get_children())
        for i,(name,section,_) in enumerate(entries):
            if all(word in (name+" "+section).casefold() for word in terms):
                tree.insert("", "end",iid=str(i),values=(name,section))
        rows = tree.get_children()
        footer.config(text=(f"{len(rows)} resultaten    ·    ↑ ↓   kiezen       Enter   openen       Esc   sluiten" if rows else "Geen resultaten. Probeer een andere zoekterm."))
        if rows:
            tree.selection_set(rows[0])
            tree.focus(rows[0])
            tree.see(rows[0])
    def choose(_event=None):
        selection = tree.selection()
        if selection:
            callback = entries[int(selection[0])][2]
            dialog.destroy()
            app.root.after_idle(callback)
        return "break"
    def step(amount):
        rows = tree.get_children()
        if rows:
            idx = max(0,min(len(rows)-1,tree.index(tree.focus())+amount))
            tree.selection_set(rows[idx])
            tree.focus(rows[idx])
            tree.see(rows[idx])
        return "break"
    entry.bind("<Down>",lambda e:step(1))
    entry.bind("<Up>",lambda e:step(-1))
    tree.bind("<Double-1>",lambda e:choose() if tree.identify_row(e.y) else None)
    dialog.bind("<Return>",choose)
    value.trace_add("write",refresh)
    refresh()
    entry.focus_set()
