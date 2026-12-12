"""Show what will be published, including the contents of a previously failed push."""
import tkinter as tk
from tkinter import ttk, messagebox
from navigation import modal
import config


STATUS = {"M":"Gewijzigd","D":"Verwijderd","A":"Toegevoegd","?":"Nieuw","T":"Type gewijzigd",
          "R":"Hernoemd","U":"Conflict","C":"Gekopieerd"}


def review_changes(run):
    def git(*args):
        p = run(["git",*args],"Controle vóór publicatie")
        if p.returncode:
            raise RuntimeError(p.stderr or p.stdout or "Git is niet beschikbaar.")
        return p.stdout

    if git("symbolic-ref","--quiet","--short","HEAD").strip()!=config.GIT_TARGET_BRANCH:
        raise RuntimeError("Schakel eerst terug naar de hoofdbranch.")
    dest = git("remote","get-url","--push","origin").strip()
    if dest.removesuffix(".git")!=config.REPO_URL:
        raise RuntimeError("De publicatiebestemming komt niet overeen met de ingestelde website.")
    if git("remote","get-url","origin").strip().removesuffix(".git") != config.REPO_URL:
        raise RuntimeError("De bron van de website komt niet overeen met Sparta Bornem.")
    rows = []
    uncommitted = git("status","--porcelain=v1","--no-renames","-z","-uall")
    for record in filter(None,uncommitted.split("\0")):
        state, path = record[:2],record[3:]
        if state in ("DD","AU","UD","UA","DU","AA","UU"):
            raise RuntimeError("Los eerst de conflicten op in "+path)
        rows.append((STATUS.get(state.strip()[-1],"Gewijzigd"),path))
    base = "origin/"+config.GIT_TARGET_BRANCH+"..HEAD"
    ahead = int(git("rev-list","--count",base).strip())
    if ahead:
        paths = git("log","--pretty=format:","--name-only","-z",base)
        for path in sorted(set(p for p in paths.split("\0") if p)):
            rows.append(("Lokale commit",path))
    for _,path in rows:
        if path not in ("index.html","_header.html","_footer.html") and path.split("/",1)[0] not in ("html","docs","images","css","js"):
            raise RuntimeError("Er staat een wijziging buiten de websitemappen. Controleer dit bestand vóór publicatie.\n\n"+path)
    return rows, ahead


def review_dialog(app, rows, ahead):
    win = modal(app.root,"Publicatie controleren",735,550)
    main = ttk.Frame(win,padding=24)
    main.pack(fill="both",expand=True)
    main.columnconfigure(0,weight=1)
    main.rowconfigure(2,weight=1)
    ttk.Label(main,text="Wijzigingen publiceren",style="Title.TLabel").grid(row=0,column=0,sticky="w")
    ttk.Label(main,text="Na bevestiging gaan alle onderstaande wijzigingen naar Sparta Bornem op GitHub (main).",
              wraplength=625).grid(row=1,column=0,sticky="w",pady=(8,14))
    frame = ttk.Frame(main)
    frame.grid(row=2,column=0,sticky="nsew")
    tree = ttk.Treeview(frame,columns=("status","path"),show="headings",height=6)
    tree.heading("status",text="Wijziging",anchor="w")
    tree.heading("path",text="Bestand",anchor="w")
    tree.column("status",width=140,stretch=False)
    tree.column("path",width=465,minwidth=435)
    bar = ttk.Scrollbar(frame,orient="vertical",command=tree.yview)
    wide = ttk.Scrollbar(frame,orient="horizontal",command=tree.xview)
    tree.config(yscrollcommand=bar.set,xscrollcommand=wide.set)
    frame.columnconfigure(0,weight=1)
    frame.rowconfigure(0,weight=1)
    tree.grid(row=0,column=0,sticky="nsew")
    bar.grid(row=0,column=1,sticky="ns")
    wide.grid(row=1,column=0,sticky="ew")
    import tkinter.font as tkfont
    font = tkfont.Font(font=("Segoe UI",10))
    tree.column("path",minwidth=max(435,max((font.measure(path)+20 for _,path in rows),default=0)))
    for row in rows:
        tree.insert("","end",values=row)
    label = "Beschrijf je wijzigingen" if not ahead else f"Ook {ahead} lokale commit(s) gaan mee. Beschrijf je wijzigingen."
    ttk.Label(main,text=label,style="Bold.TLabel").grid(row=3,column=0,sticky="w",pady=(14,6))
    value = tk.StringVar()
    entry = ttk.Entry(main,textvariable=value)
    entry.grid(row=4,column=0,sticky="ew")
    buttons = ttk.Frame(main)
    buttons.grid(row=5,column=0,sticky="ew",pady=(20,0))
    result = []
    def confirm():
        if value.get().strip():
            result.append(value.get().strip())
            win.destroy()
    action = ttk.Button(buttons,text="Nu publiceren",style="Primary.TButton",command=confirm,state="disabled")
    action.pack(side="right")
    value.trace_add("write",lambda *a:action.configure(state="normal" if value.get().strip() else "disabled"))
    ttk.Button(buttons,text="Annuleren",command=win.destroy).pack(side="right",padx=8)
    entry.focus_set()
    win.wait_window()
    return result[0] if result else None
