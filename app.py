"""Stock & Sell-out Urgency Planner - app desktop (avvio: python app.py).

Privacy by design: nessuna connessione di rete, nessun cloud. Il CSV viene letto
e analizzato solo su questo PC; gli output finiscono nella cartella ./output.
"""
import os, webbrowser, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import analyze


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Stock & Sell-out Urgency Planner - 100% offline")
        self.geometry("980x560")
        bar = ttk.Frame(self, padding=10); bar.pack(fill="x")
        ttk.Button(bar, text="Importa CSV...", command=self.import_csv).pack(side="left")
        ttk.Button(bar, text="Usa dati demo", command=lambda: self.load(None)).pack(side="left", padx=6)
        ttk.Button(bar, text="Apri dashboard", command=lambda: self.open("dashboard.html")).pack(side="left")
        ttk.Button(bar, text="Apri panel settimana", command=lambda: self.open("panel.html")).pack(side="left", padx=6)
        ttk.Button(bar, text="Cartella output", command=lambda: os.startfile(analyze.OUT)).pack(side="left")
        self.status = ttk.Label(self, text="Importa un CSV (o usa i dati demo). I dati non lasciano mai questo PC.", padding=(10, 0))
        self.status.pack(fill="x")
        cols = ("score", "pv", "zona", "azione", "motivi")
        self.tree = ttk.Treeview(self, columns=cols, show="headings")
        for c, w in zip(cols, (60, 70, 90, 220, 520)):
            self.tree.heading(c, text=c.capitalize()); self.tree.column(c, width=w, anchor="w")
        for tag, color in (("hi", "#fde2e1"), ("md", "#fff1dc"), ("lo", "#e3f8ee")):
            self.tree.tag_configure(tag, background=color)
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

    def import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if path: self.load(path)

    def load(self, path):
        try:
            stores, days, panel = analyze.run(path)
        except Exception as e:
            return messagebox.showerror("Errore import", str(e))
        self.tree.delete(*self.tree.get_children())
        for s in stores:
            tag = "hi" if s["score"] >= 60 else "md" if s["score"] >= 35 else "lo"
            self.tree.insert("", "end", values=(s["score"], s["store"], s["zone"], s["action"], " | ".join(s["reasons"])), tags=(tag,))
        planned = sum(len(v) for p in panel.values() for v in p.values())
        self.status.config(text=f"{len(stores)} PV analizzati - {planned} visite pianificate per {days[0]:%d/%m}-{days[-1]:%d/%m}. "
                                f"Fonte: {os.path.basename(path) if path else 'dati demo'}")

    def open(self, name):
        f = os.path.join(analyze.OUT, name)
        if not os.path.exists(f): return messagebox.showinfo("Info", "Esegui prima un'analisi.")
        webbrowser.open("file:///" + f.replace("\\", "/"))


if __name__ == "__main__":
    App().mainloop()
