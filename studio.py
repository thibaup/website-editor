"""Tab navigation, common actions and keyboard shortcuts."""
import datetime
import os
import tkinter as tk
from tkinter import font as tkfont, ttk, messagebox
from urllib.parse import quote
import config
from navigation import search, modal, parse_date
from studio_style import BRAND, CLOUD, INK, LINE, MUTED, FONT, PAPER, Theme, DARK, RAIL, MINT, LIME


class Studio:
    labels = dict(news="Nieuws",calendar="Kalender",text_editor="Webpagina’s",
                  faq="Veelgestelde vragen",records="Clubrecords",trainers="Trainingen",
                  bestuur_jury="Bestuur en jury",ages="Leeftijden",sponsors="Sponsors",
                  documents="Documenten",images="Fotoalbums",media="Mediabibliotheek")
    tips = dict(news="Kies een bericht of klik op + Nieuw artikel.",
                calendar="Klik op + bij een datum om een activiteit te plannen.",
                text_editor="Kies een pagina om de tekst en opmaak te bewerken.",
                faq="Vragen en antwoorden worden direct lokaal opgeslagen.",
                records="Kies links een categorie om de prestaties te bewerken.",
                trainers="Beheer trainingsgroepen, tijden en contactpersonen.",
                bestuur_jury="Sleep leden in de gewenste volgorde.",
                ages="Pas de introductie en geboortejaren per categorie aan.",
                sponsors="Kies een sponsorgroep om logo’s en links te wijzigen.",
                documents="Voeg een bestand toe of wijzig een bestaande downloadlink.",
                images="Sleep albums en foto’s in de gewenste volgorde.",
                media="Kopieer een link om het bestand op de website te gebruiken.")

    def _setup_styles(self):
        self.theme = Theme(self.root)
        self.default_font_family, self.default_font_size = FONT, 10
        self.desc_font_size, self.bold_font_weight = 9, "bold"
        for name, size, weight in (("default_font",10,"normal"),("desc_font",9,"normal"),
                                   ("bold_font",10,"bold"),("title_font",15,"bold")):
            setattr(self,name,tkfont.Font(family=FONT,size=size,weight=weight))
        self.link_font = tkfont.Font(family=FONT,size=10,underline=True)

    def _create_widgets(self):
        self.section = "news"
        self._changed = set()
        self.pages = {}
        self.main_frame = tk.Frame(self.root,bg=CLOUD)
        self.main_frame.pack(fill="both",expand=True)
        self.main_frame.rowconfigure(0,weight=1)
        self.main_frame.columnconfigure(1,weight=1)
        self.sidebar = tk.Frame(self.main_frame,bg=DARK,width=212)
        self.sidebar.grid(row=0,column=0,rowspan=2,sticky="nsew")
        self.sidebar.pack_propagate(False)
        self.content = tk.Frame(self.main_frame,bg=PAPER,highlightbackground=LINE,highlightthickness=1)
        self.content.grid(row=0,column=1,sticky="nsew",padx=16,pady=(16,0))
        self.notebook = ttk.Frame(self.content)
        self.notebook.pack(fill="both",expand=True)
        self.bottom_bar = ttk.Frame(self.main_frame,style="Desk.TFrame",padding=(17,12))
        self.bottom_bar.grid(row=1,column=1,sticky="ew")
        self.bottom_bar.columnconfigure(1,weight=1)
        self.status_var = tk.StringVar()
        self.status_icon = ttk.Label(self.bottom_bar,style="Desk.TLabel",image=self.theme.icon("check",BRAND,14))
        self.status_icon.grid(row=0,column=0,padx=(0,8))
        self.status_label = ttk.Label(self.bottom_bar,textvariable=self.status_var,width=1,style="Desk.TLabel")
        self.status_label.grid(row=0,column=1,sticky="ew")
        self.progress_bar = ttk.Progressbar(self.bottom_bar,mode="indeterminate",length=116)
        def button(col, label, cmd, icon=None, style="Desk.TButton"):
            b = ttk.Button(self.bottom_bar,text=("  " if icon else "")+label,style=style,command=cmd)
            if icon:
                b.configure(image=self.theme.icon(icon,BRAND if style!="Push.TButton" else PAPER,15),compound="left")
            b.grid(row=0,column=col,padx=(8,0))
            return b
        self.drafts_btn = button(3,"",self._first_draft,style="Draft.TButton")
        self.drafts_btn.grid_remove()
        self.menu_button = button(5,"Meer…",self._open_menu)
        self.preview_button = button(6,"Voorbeeld",self._open_preview_external,"preview")
        self.git_publish_button = button(7,"Publiceren",self._git_publish_click,"publish","Push.TButton")
        self.commands = tk.Menu(self.root,tearoff=False,font=(FONT,10))
        self.commands.add_command(label="Lokale bestanden herladen",accelerator="F5",command=self.reload)
        self.commands.add_command(label="Website bijwerken via Git",command=self.pull)
        self.commands.add_command(label="Websitemap openen",command=self._open_folder)
        self.commands.add_separator()
        self.commands.add_command(label="Controleren op editorupdates…",command=lambda:self._check_for_app_update(manual=True))
        self.commands.add_command(label="Hulp en sneltoetsen",accelerator="F1",command=self.help)
        for key,action in (("<Control-k>",self.search),("<Control-s>",self.save),
                           ("<Control-f>",self.filter),("<F5>",self.reload),
                           ("<Control-p>",self._open_preview_external),("<F1>",self.help),
                           ("<Control-Tab>",lambda:self._step(1)),
                           ("<Control-Shift-Tab>",lambda:self._step(-1))):
            self.root.bind(key,lambda e,fn=action:self._shortcut(fn))

    def _open_menu(self):
        b = self.menu_button
        try:
            self.commands.tk_popup(b.winfo_rootx(),b.winfo_rooty()-self.commands.winfo_reqheight()-4)
        finally:
            self.commands.grab_release()

    def _shortcut(self, action):
        if not self._busy and not self.root.grab_current():
            action()
        return "break"

    def _open_folder(self):
        try:
            os.startfile(config.APP_BASE_DIR)
        except OSError as err:
            self.set_status(str(err),is_error=True)

    def _finish_shell(self):
        self._sidebar_mode = None
        self._size_sidebar()
        self.root.bind("<Configure>",self._size_sidebar,add="+")
        self.go("news")
        m = self.tab_managers["news"]
        if m._news_loaded and m.news_data:
            first = m.news_data[0]["id"]
            m._news_load_selected_into_form(first,force=True)
            m.news_tree.selection_set(first)
            m.news_tree.focus(first)
        self.root.after(500,self._watch_drafts)

    def _size_sidebar(self,event=None):
        if event and (event.widget is not self.root or event.width<100):
            return
        w,h = (event.width,event.height) if event else (1380,886)
        mode = (w<1110, h<740, h<650)
        if self._sidebar_mode==mode:
            return
        self._sidebar_mode = mode
        slim,compact,small = mode
        self._hide_tip()
        for widget in self.sidebar.winfo_children():
            widget.destroy()
        self.sidebar.configure(width=66 if slim else 212)
        margin = 9 if slim or compact else 16
        self.content.grid_configure(padx=margin,pady=(margin,0))
        self.bottom_bar.configure(padding=(margin,8 if compact else 12))
        self.nav_rows = {}
        self.nav_items = {}
        height = 31 if small else 36 if compact else 41
        sections = (("INHOUD",("news","calendar","text_editor","faq")),
                    ("CLUB",("records","trainers","bestuur_jury","ages","sponsors")),
                    ("BESTANDEN",("documents","images","media")))
        for heading,keys in sections:
            if slim:
                tk.Frame(self.sidebar,height=1,bg="#29434b").pack(fill="x",padx=13,pady=7)
            else:
                tk.Label(self.sidebar,text=heading,font=(FONT,8,"bold"),anchor="w",
                         bg=DARK,fg="#86a9af").pack(fill="x",padx=23,pady=(8 if small else 12 if compact else 20,3 if compact else 6))
            for key in keys:
                self._side_tab(key,self.labels[key],height)
        self._side_tab("help","Hulp en sneltoetsen",height,self.help)
        self._side_tab("search","Zoeken",height,self.search)

    def _hide_tip(self):
        if hasattr(self,"nav_tip"):
            self.nav_tip.destroy()
            del self.nav_tip

    def _side_tab(self,key,label,height,callback=None):
        slim = self._sidebar_mode[0]
        item = tk.Frame(self.sidebar,bg=DARK,height=height,takefocus=True,cursor="hand2",
                        highlightthickness=1,highlightbackground=DARK,highlightcolor=MINT)
        item.pack(side="bottom" if callback else "top",fill="x",padx=8,pady=(0,8) if key=="help" else 0)
        item.pack_propagate(False)
        self.nav_items[key]=item
        marker = tk.Frame(item,width=3)
        marker.pack(side="left",fill="y",pady=4)
        icon = tk.Label(item,bd=0)
        icon.pack(side="left",padx=(10,10))
        text = tk.Label(item,text=label,anchor="w",padx=0)
        if not slim:
            text.pack(side="left")
        dot = tk.Label(item,font=(FONT,9),bd=0)
        dot.pack(side="right",padx=(0,8 if not slim else 1))
        def draw(hover=False):
            selected = self.section==key
            color = "#18534f" if selected else "#1c3b44" if hover else DARK
            fg = MINT if selected else PAPER if hover else RAIL
            item.config(bg=color,highlightbackground=color,highlightcolor=color if selected else MINT)
            marker.config(bg=MINT if selected else color)
            icon.config(bg=color,image=self.theme.icon(key,fg,17))
            text.config(bg=color,fg=fg,font=(FONT,10,"bold" if selected else "normal"))
            hint = "Ctrl+K" if key=="search" and not slim else ""
            dot.config(bg=color,text="•" if key in self._changed else hint,fg=LIME if key in self._changed else "#88acad")
            if slim and key in self._changed:
                marker.config(bg=LIME)
        def enter(event):
            draw(True)
            if slim:
                self._hide_tip()
                self.nav_tip = tk.Label(self.main_frame,text=label,bg=DARK,fg=PAPER,padx=10,pady=6)
                self.nav_tip.place(x=64,y=item.winfo_y())
                self.nav_tip.lift()
        def leave(event):
            draw()
            self._hide_tip()
        def invoke(event):
            leave(event)
            if not self._busy:
                if callback:
                    callback()
                else:
                    self.go(key)
            return "break"
        item.bind("<Enter>",enter)
        item.bind("<Leave>",leave)
        item.bind("<Return>",invoke)
        item.bind("<space>",invoke)
        for widget in (item,icon,text,dot,marker):
            widget.bind("<Button-1>",invoke)
        if not callback:
            item.bind("<Up>",lambda e:self._shortcut(lambda:self._step(-1)))
            item.bind("<Down>",lambda e:self._shortcut(lambda:self._step(1)))
        self.nav_rows[key]=draw
        draw()

    def _step(self,delta):
        keys = tuple(self.labels)
        self.go(keys[(keys.index(self.section)+delta)%len(keys)])

    def go(self, key):
        if self._busy or key not in self.labels:
            return
        old = self.section
        self.pages[old].place_forget()
        self.section = key
        self.nav_rows[old]()
        self.nav_rows[key]()
        self.pages[key].place(x=0,y=0,relwidth=1,relheight=1)
        self.pages[key].lift()
        self.nav_items[key].focus_set()
        self._clear_status()

    def _watch_drafts(self):
        if self._closing:
            return
        try:
            if not self._busy:
                dirty = set(self._unsaved_tab_keys())
                if self._changed!=dirty:
                    changed,self._changed = self._changed ^ dirty,dirty
                    for key in changed:
                        self.nav_rows[key]()
                    if dirty:
                        self.drafts_btn.config(text=f"Niet opgeslagen ({len(dirty)})")
                        self.drafts_btn.grid()
                    else:
                        self.drafts_btn.grid_remove()
        finally:
            if not self._closing:
                self.root.after(850,self._watch_drafts)


    def _first_draft(self):
        dirty = self._unsaved_tab_keys()
        if dirty:
            key = dirty[0]
            self.go(key)
            m = self.tab_managers[key]
            if key=="bestuur_jury":
                m.notebook.select(0 if m.bestuur.has_unsaved_changes() else 1)
            elif key=="documents":
                import utils
                m.notebook.select(0 if utils.editor_state_changed(m,m.reports_data,"_saved_reports") else 1)

    def search(self):
        if not self._busy:
            search(self)

    def filter(self):
        m = self.tab_managers.get(self.section)
        field = None
        if self.section=="news":
            field=m.news_search_entry
        if self.section=="calendar":
            field=m.event_search
        if self.section in ("faq","text_editor"):
            field=m.search_entry
        if self.section=="media":
            field=(m.img_filter,m.pdf_filter)[m.notebook.index("current")]
        if not field:
            self.search()
            return
        field.focus_set()
        field.selection_range(0,"end")

    def new_article(self):
        self.go("news")
        m = self.tab_managers["news"]
        m._news_clear_form()
        if m.currently_editing_id is None:
            m.news_entry_title.focus_set()

    def article(self, ident):
        self.go("news")
        m = self.tab_managers["news"]
        if not m._news_loaded:
            return
        if not m.news_tree.exists(ident):
            m.news_search_var.set("")
            m.news_category_var.set("Alle categorieën")
            m._news_populate_treeview()
        if m.news_tree.exists(ident):
            m.news_tree.selection_set(ident)
            m.news_tree.focus(ident)
            m.news_tree.see(ident)

    def new_event(self):
        self.go("calendar")
        self.tab_managers["calendar"]._add_event_for_date(datetime.date.today())

    def event(self,index):
        self.go("calendar")
        m = self.tab_managers["calendar"]
        if not m.calendar_file_loaded:
            return
        e = m.full_calendar_json_data["events"][index]
        d = parse_date(e.get("date"))
        if d:
            m.current_year, m.current_month = d.year, d.month
        m.event_search_var.set("")
        if m.event_tree.exists(str(index)):
            m.event_tree.selection_set(str(index))
            m.event_tree.see(str(index))
        m._calendar_edit_by_index(index)

    def question(self,index):
        self.go("faq")
        m = self.tab_managers["faq"]
        m.search_var.set("")
        m._refresh(index)

    def page(self, path):
        self.go("text_editor")
        m = self.tab_managers["text_editor"]
        m.search_var.set(os.path.relpath(path, config.APP_BASE_DIR))
        def find(parent=""):
            for iid in m.file_tree.get_children(parent):
                values = m.file_tree.item(iid,"values")
                if values and os.path.normcase(values[0])==os.path.normcase(path):
                    m.file_tree.selection_set(iid)
                    m.file_tree.see(iid)
                    return True
                if find(iid):
                    return True
            return False
        find()

    def save(self):
        key = self.section
        m = self.tab_managers.get(key)
        if not m or key in ("media","faq","images"):
            self.set_status("Dit onderdeel slaat wijzigingen direct lokaal op." if m else "Open een onderdeel om het te bewerken.",duration_ms=3800)
            return
        if key=="documents":
            button = (m.rep_save,m.dl_save)[m.notebook.index("current")]
        elif key=="bestuur_jury":
            button = (m.bestuur,m.jury)[m.notebook.index("current")].save_button
        else:
            name = {"news":"news_button_save_update","calendar":"calendar_save_button",
                    "records":"records_save_button"}.get(key,"save_button")
            button = getattr(m,name)
        if button.instate(["disabled"]) or not m.has_unsaved_changes():
            self.set_status("Geen wijzigingen om op te slaan in dit onderdeel.", duration_ms=3000)
        else:
            button.invoke()

    def reload(self):
        if self._busy:
            return
        self._reload_all_tabs()

    def pull(self):
        if self._busy:
            return
        if self._unsaved_tab_keys():
            self._first_draft()
            messagebox.showwarning("Eerst opslaan","Sla openstaande wijzigingen op voordat je updates ophaalt.",parent=self.root)
            return
        self._start_pull()

    def _preview_path(self):
        key = self.section
        m = self.tab_managers.get(key)
        path = {"news":config.NEWS_JSON_FILE_PATH.replace("nieuws-data.json","nieuws.html"),
                "calendar":os.path.join(config.APP_BASE_DIR,"html","wedstrijden","kalender.html"),
                "images":os.path.join(config.APP_BASE_DIR,"html","images","images.html"),
                "ages":config.AGES_HTML_FILE_PATH,
                "trainers":os.path.join(config.APP_BASE_DIR,"html","info","training.html"),
                "faq":os.path.join(config.APP_BASE_DIR,"html","(Nieuwe) leden","faq.html")}.get(key)
        if key=="text_editor":
            path=m.current_file_path
        elif key=="records":
            path=m.records_current_file_path
        elif key=="documents":
            path=(config.REPORTS_HTML_FILE_PATH,config.DOWNLOADS_HTML_FILE_PATH)[m.notebook.index("current")]
        elif key=="sponsors":
            path=config.SPONSOR_CATEGORIES.get(m.category_var.get(),{}).get("html_path_abs")
        elif key=="bestuur_jury":
            path=os.path.join(config.APP_BASE_DIR,"html","info",("bestuur.html","juryleden.html")[m.notebook.index("current")])
        if path and os.path.isfile(path):
            return quote(os.path.relpath(path,config.APP_BASE_DIR).replace("\\","/"),safe="/")
        return ""

    def _open_preview_external(self):
        if self._busy:
            return
        preview = self.tab_managers["preview"]
        try:
            if not preview.server:
                preview._start_server()
            import webbrowser
            if not webbrowser.open(preview._url(self._preview_path())):
                raise OSError("De browser kon niet worden geopend.")
            self.set_status("Voorbeeld van de opgeslagen versie geopend. Sla je wijzigingen op en vernieuw de browser." if self._unsaved_tab_keys() else "Lokaal voorbeeld geopend in de browser.",duration_ms=6000)
        except OSError as err:
            self.set_status(f"Voorbeeld niet beschikbaar. {err}",is_error=True)

    def help(self):
        win = modal(self.root,"Hulp en sneltoetsen",630,496)
        content = ttk.Frame(win,padding=24)
        content.pack(fill="both",expand=True)
        ttk.Label(content,text="De website bewerken",style="Title.TLabel").pack(anchor="w")
        ttk.Label(content,wraplength=550,justify="left",text="Je bewerkt een lokale kopie van Sparta Bornem. Sla wijzigingen eerst op en controleer ze via Voorbeeld. Publiceren toont de bestanden die naar de website gaan.").pack(anchor="w",pady=(10,14))
        ttk.Label(content,wraplength=550,justify="left",style="Desc.TLabel",text=f"Via Meer… kun je de website bijwerken via Git of de editor bijwerken via GitHub. Een stip bij een tabblad markeert onopgeslagen werk. Je gebruikt Thiberta Studio {config.APP_VERSION}.").pack(anchor="w",pady=(0,14))
        for keys, label in (("Ctrl + K","Zoeken in de hele website"),("Ctrl + F","Zoeken in dit onderdeel"),("Ctrl + S","Huidige onderdeel opslaan"),("Ctrl + P","Opgeslagen pagina bekijken"),("Ctrl + Tab","Naar het volgende tabblad"),("F5","Lokale gegevens opnieuw laden")):
            line = ttk.Frame(content)
            line.pack(fill="x",pady=3)
            ttk.Label(line,text=keys,width=17,style="Bold.TLabel").pack(side="left")
            ttk.Label(line,text=label).pack(side="left")
        ttk.Button(content,text="Sluiten",style="Primary.TButton",command=win.destroy).pack(side="bottom",anchor="e")
