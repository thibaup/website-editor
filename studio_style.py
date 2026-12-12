"""Shared widget styles and palette for Thiberta Studio."""
import os
import tkinter as tk
from tkinter import font as tkfont, ttk
from PIL import Image, ImageDraw, ImageFont, ImageTk

PAPER = "#ffffff"
CLOUD = "#edf3f4"
INK = "#14323b"
MUTED = "#586f79"
LINE = "#dce5e8"
BRAND = "#00796e"
DARK = "#102931"
RAIL = "#bfd0d3"
MINT = "#9ce5d2"
LIME = "#d5f17e"
FONT = "Segoe UI"

# Segoe MDL2 ships with Windows 10 and 11. Render once per size and colour.
SYMBOLS = dict(home="E80F", news="E8FD", calendar="E787", records="E735",
               documents="E8A5", trainers="E716", bestuur_jury="E779", ages="E8EF",
               faq="E897", sponsors="E902", images="EB9F", media="E7B8", text_editor="E70F",
               preview="E890", publish="E898", search="E721", arrow="E76C", add="E710",
               sync="E72C", help="E897", folder="E8B7", menu="E700", download="E896",
               check="E73E", close="E711", go="E72A", list="EA37", pin="E707",
               date="E787", save="E74E", link="E71B", edit="E70F", info="E946")


def symbol(size):
    # A simple pencil for the application window.
    s = size*4
    image = Image.new("RGBA",(s,s))
    d = ImageDraw.Draw(image)
    def points(*coords):
        return [(int(x/100*s),int(y/100*s)) for x,y in coords]
    d.polygon(points((10,90),(16,65),(65,16),(84,35),(35,84)),fill=BRAND)
    d.polygon(points((71,10),(79,2),(98,21),(90,29)),fill=INK)
    d.line(points((41,93),(94,93)),fill=INK,width=max(2,s//14))
    return image.resize((size,size),Image.Resampling.LANCZOS)


class Theme:
    def __init__(self, root):
        self.root = root
        self.images = []
        self.icons = {}
        self.style = s = ttk.Style(root)
        s.theme_use("clam")
        root.configure(background=CLOUD)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family=FONT, size=10)
        root.option_add("*Font", (FONT, 10))
        for key, value in {"background": PAPER, "foreground": INK, "insertBackground": BRAND,
                           "highlightColor": BRAND, "highlightBackground": LINE,
                           "highlightThickness": 1, "relief": "flat", "borderWidth": 0,
                           "selectBackground": "#bce7df", "selectForeground": INK,
                           "padX": 8, "padY": 6}.items():
            root.option_add("*Text."+key, value)
        root.option_add("*TCombobox*Listbox.background", PAPER)
        root.option_add("*TCombobox*Listbox.selectBackground", BRAND)
        root.option_add("*TCombobox*Listbox.selectForeground", PAPER)
        root.option_add("*Toplevel.background", PAPER)
        self.logo = self.photo(symbol(48))
        root.iconphoto(True, self.logo)
        s.configure(".", font=(FONT,10), background=PAPER, foreground=INK, bordercolor=LINE,
                    darkcolor=LINE, lightcolor=PAPER, troughcolor=CLOUD, selectbackground=BRAND,
                    selectforeground=PAPER, focuscolor=BRAND)
        s.configure("TFrame", background=PAPER)
        s.configure("TLabel", background=PAPER, foreground=INK)
        s.configure("Desc.TLabel", foreground=MUTED, font=(FONT,9))
        s.configure("Bold.TLabel", font=(FONT,10,"bold"))
        s.configure("Title.TLabel", font=(FONT,14,"bold"))
        for name, color in (("Error", "#ae3745"), ("Warning", "#915619"), ("Notify", "#915619"), ("Link", BRAND)):
            s.configure(name+".TLabel", foreground=color)
        s.configure("TLabelframe", relief="solid", borderwidth=1, bordercolor=LINE, background=PAPER)
        s.configure("TLabelframe.Label", font=(FONT,10,"bold"), foreground=INK, background=PAPER)
        s.configure("TNotebook", tabmargins=(0,0,0,8), borderwidth=0, background=PAPER)
        s.configure("TNotebook.Tab", padding=(15,7), borderwidth=0, background=CLOUD, foreground=MUTED, font=(FONT,10,"bold"))
        s.map("TNotebook.Tab", background=[("selected","#d9f3eb"),("active","#e9f4f3")],
              foreground=[("selected","#006354")], expand=[("selected",(0,0,0,0)),("!selected",(0,0,0,0))])
        s.configure("TPanedwindow", background=LINE)
        s.configure("Sash", sashthickness=5, gripcount=0, background="#e8eef0")
        s.configure("TSeparator", background=LINE)
        for axis in ("Vertical","Horizontal"):
            s.configure(axis+".TScrollbar", arrowsize=11, width=11, bordercolor=CLOUD,
                        background="#cddade", lightcolor="#cddade", darkcolor="#cddade", troughcolor=CLOUD,
                        arrowcolor=MUTED, relief="flat", borderwidth=0)
        s.configure("Treeview", background=PAPER, fieldbackground=PAPER, foreground=INK, rowheight=32,
                    borderwidth=1, relief="solid", font=(FONT,10), bordercolor=LINE)
        s.configure("Treeview.Heading", padding=(5,8), font=(FONT,9,"bold"), relief="flat",
                    background="#e6f0f0", lightcolor="#e6f0f0", darkcolor="#e6f0f0", foreground="#405e68")
        s.map("Treeview.Heading", background=[("active","#dfefec")])
        s.map("Treeview", background=[("selected","#d4f1e9")], foreground=[("selected","#004f48")],
              bordercolor=[("focus","#91cabe")])
        for name in ("TEntry","TCombobox","TSpinbox"):
            s.configure(name, padding=(7,5), fieldbackground=PAPER, background=PAPER,
                        bordercolor="#c6d5d9", arrowcolor=BRAND, arrowsize=13, foreground=INK,
                        lightcolor=PAPER, darkcolor=PAPER, insertcolor=INK, relief="flat")
            s.map(name, fieldbackground=[("disabled",CLOUD),("invalid","#fff2ee"),("readonly",PAPER)],
                  bordercolor=[("focus",BRAND),("active","#67ac9e")], foreground=[("disabled","#799099")],
                  selectbackground=[("readonly","!focus",PAPER)], selectforeground=[("readonly","!focus",INK)])
        s.configure("Horizontal.TProgressbar", background=BRAND, borderwidth=0, troughcolor=CLOUD)
        self._button("TButton", PAPER, "#eaf5f3", INK, "#cbdadd")
        self._button("Primary.TButton", BRAND, "#00685d", PAPER, BRAND, bold=True)
        self._button("Danger.TButton", "#fff8f8", "#ffe4e4", "#ac3547", "#edd5d9")
        self._button("Quiet.TButton", PAPER, "#eaf5f3", BRAND, PAPER, bold=True)
        s.map("TNotebook.Tab",padding=[("selected",(15,7)),("!selected",(15,7))])
        s.configure("Desk.TFrame",background=CLOUD)
        s.configure("Desk.TLabel",background=CLOUD,foreground=MUTED,font=(FONT,9))
        self._button("Desk.TButton",PAPER,"#e1f3ee",INK,"#c4d6d8",canvas=CLOUD)
        self._button("Push.TButton",BRAND,"#00685d",PAPER,BRAND,bold=True,canvas=CLOUD)
        self._button("Draft.TButton",CLOUD,"#dbece8",BRAND,CLOUD,canvas=CLOUD)
        s.configure("Quiet.TButton",padding=(8,5))
        s.configure("Small.TButton", padding=(5,3), font=(FONT,9))
        s.configure("Toolbar.TButton", padding=(7,5), font=(FONT,9))


    def photo(self, img):
        result = ImageTk.PhotoImage(img, master=self.root)
        self.images.append(result)
        return result

    def icon(self, name, color=INK, size=16):
        key = (name, color, size)
        if key not in self.icons:
            path = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", "segmdl2.ttf")
            k = 4
            canvas = Image.new("RGBA", ((size+4)*k,)*2)
            draw = ImageDraw.Draw(canvas)
            try:
                face = ImageFont.truetype(path, size*k)
                glyph = chr(int(SYMBOLS[name],16))
                x0,y0,x1,y1 = draw.textbbox((0,0), glyph, font=face)
                draw.text(((canvas.width-x1-x0)//2, (canvas.height-y1-y0)//2), glyph, font=face, fill=color)
            except OSError:
                draw.ellipse((4*k,4*k,size*k,size*k), outline=color, width=k*2)
            self.icons[key] = self.photo(canvas.resize((size+4,)*2, Image.Resampling.LANCZOS))
        return self.icons[key]

    def _button(self, name, base, hover, ink, outline, bold=False, canvas=PAPER):
        def tile(fill, edge):
            im = Image.new("RGB",(84,84), canvas)
            ImageDraw.Draw(im).rounded_rectangle((1,1,82,82), radius=25, fill=fill, outline=edge, width=4)
            return self.photo(im.resize((21,21),Image.Resampling.LANCZOS))
        s = self.style
        element = "Studio"+name.split(".")[0]+".surface"
        if element not in s.element_names():
            s.element_create(element,"image",tile(base,outline),("disabled",tile("#f3f6f7","#e4ebed")),
                             ("pressed",tile(hover,"#4f9d90")),("focus",tile(hover,"#36aa99")),
                             ("active",tile(hover,hover if outline==base else "#6bb7aa")),
                             border=8, padding=1, sticky="nsew")
        s.layout(name, [(element, {"sticky":"nsew", "children":[
            ("Button.padding",{"sticky":"nsew","children":[("Button.label",{"sticky":"nsew"})]})]})])
        s.configure(name, anchor="center", padding=(11,6), foreground=ink,
                    background=base, font=(FONT,10,"bold" if bold else "normal"), width=0)
        s.map(name, foreground=[("disabled","#82979f"),("!disabled",ink)])
