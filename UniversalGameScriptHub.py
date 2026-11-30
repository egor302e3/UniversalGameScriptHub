from __future__ import annotations
import json, os, queue, shutil, subprocess, sys, threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

APP = "Universal Game Script Hub"
DATA = Path.home() / "UniversalGameScriptHub"
PROJECTS = DATA / "Projects"
PROFILES = DATA / "Profiles"
SETTINGS = DATA / "settings.json"
for d in (PROJECTS, PROFILES):
    d.mkdir(parents=True, exist_ok=True)

PY_TEMPLATE = '''"""
Game extension starter
Use the game's documented modding API / plugin SDK.
"""
def initialize():
    print("Extension initialized")

if __name__ == "__main__":
    initialize()
'''
LUA_TEMPLATE = '''-- Game extension starter
-- Connect this script to the game's supported Lua mod loader.
print("Extension initialized")
'''

class EditorTab:
    def __init__(self, app, path=None, content=None):
        self.app, self.path = app, Path(path) if path else None
        self.frame = ttk.Frame(app.notebook)
        self.text = tk.Text(self.frame, undo=True, wrap="none", font=("Consolas", 11),
            bg="#111827", fg="#e5edf8", insertbackground="#ffffff",
            selectbackground="#294b79", relief="flat", padx=14, pady=12)
        y = ttk.Scrollbar(self.frame, command=self.text.yview)
        x = ttk.Scrollbar(self.frame, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        self.frame.rowconfigure(0, weight=1); self.frame.columnconfigure(0, weight=1)
        if content is not None: self.text.insert("1.0", content)
        elif self.path and self.path.exists():
            self.text.insert("1.0", self.path.read_text(encoding="utf-8"))
        else: self.text.insert("1.0", PY_TEMPLATE)
        self.text.bind("<Control-s>", lambda e: (app.save_tab(self), "break")[1])
        self.text.bind("<KeyRelease>", lambda e: app.update_status())
        self.dirty = False
        self.text.edit_modified(False)
        self.text.bind("<<Modified>>", self._modified)

    def _modified(self, _):
        if self.text.edit_modified():
            self.dirty = True
            self.text.edit_modified(False)
            self.app.update_tab_title(self)

    @property
    def title(self):
        return self.path.name if self.path else "Untitled.py"

    def get(self):
        return self.text.get("1.0", "end-1c")


class Hub(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP)
        self.geometry("1280x820")
        self.minsize(980, 650)
        self.configure(bg="#0b1220")
        self.tabs = []
        self.queue = queue.Queue()
        self.process = None
        self.active_process_lock = threading.Lock()
        self.profiles = self.load_settings().get("profiles", [])
        self._style()
        self._ui()
        self.new_tab()
        self.refresh_projects()
        self.refresh_profiles()
        self.after(100, self.drain_output)
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _style(self):
        s = ttk.Style(self); s.theme_use("clam")
        s.configure(".", font=("Segoe UI", 10))
        s.configure("TFrame", background="#0b1220")
        s.configure("Panel.TFrame", background="#151f30")
        s.configure("TLabel", background="#0b1220", foreground="#e6edf7")
        s.configure("Panel.TLabel", background="#151f30", foreground="#e6edf7")
        s.configure("Title.TLabel", font=("Segoe UI Semibold", 18), foreground="#ffffff")
        s.configure("TButton", padding=(10, 7), background="#26364e", foreground="#f4f7fb", borderwidth=0)
        s.map("TButton", background=[("active", "#385477")])
        s.configure("Accent.TButton", background="#2869d8", foreground="white")
        s.map("Accent.TButton", background=[("active", "#4385f2")])
        s.configure("Treeview", background="#151f30", fieldbackground="#151f30",
                    foreground="#e6edf7", rowheight=27, borderwidth=0)
        s.configure("Treeview.Heading", background="#25334a", foreground="#dce7f5")
        s.configure("TNotebook", background="#0b1220", borderwidth=0)
        s.configure("TNotebook.Tab", padding=(12, 7), background="#1a2639", foreground="#dce7f5")
        s.map("TNotebook.Tab", background=[("selected", "#2869d8")])

    def _ui(self):
        top = ttk.Frame(self, padding=(18, 12)); top.pack(fill="x")
        ttk.Label(top, text="UNIVERSAL GAME SCRIPT HUB", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="   MODDING WORKSPACE", foreground="#8fa3bf").pack(side="left", pady=(6,0))
        for label, fn in [("New", self.new_tab), ("Open", self.open_file), ("Save", self.save_current)]:
            ttk.Button(top, text=label, command=fn).pack(side="right", padx=3)

        shell = ttk.Frame(self, padding=(14, 0, 14, 10)); shell.pack(fill="both", expand=True)
        sidebar = ttk.Frame(shell, style="Panel.TFrame", padding=12, width=245)
        sidebar.pack(side="left", fill="y", padx=(0,10)); sidebar.pack_propagate(False)
        ttk.Label(sidebar, text="GAME PROFILES", style="Panel.TLabel").pack(anchor="w")
        self.profile_tree = ttk.Treeview(sidebar, show="tree", height=7)
        self.profile_tree.pack(fill="x", pady=(8,5))
        pr = ttk.Frame(sidebar, style="Panel.TFrame"); pr.pack(fill="x")
        ttk.Button(pr, text="Add", command=self.add_profile).pack(side="left", expand=True, fill="x", padx=(0,3))
        ttk.Button(pr, text="Folder", command=self.open_profile_folder).pack(side="left", expand=True, fill="x", padx=(3,0))
        ttk.Button(sidebar, text="Export current file to selected mod folder",
                   command=self.export_current).pack(fill="x", pady=(7,12))
        ttk.Separator(sidebar).pack(fill="x", pady=6)
        ttk.Label(sidebar, text="SAVED PROJECTS", style="Panel.TLabel").pack(anchor="w")
        self.project_tree = ttk.Treeview(sidebar, show="tree")
        self.project_tree.pack(fill="both", expand=True, pady=8)
        self.project_tree.bind("<Double-1>", self.open_project)

        main = ttk.Frame(shell); main.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(main); bar.pack(fill="x", pady=(0,7))
        ttk.Button(bar, text="Run active script", style="Accent.TButton", command=self.run_current).pack(side="left")
        ttk.Button(bar, text="Stop", command=self.stop).pack(side="left", padx=5)
        ttk.Button(bar, text="Python template", command=lambda: self.insert_template("py")).pack(side="left", padx=(15,4))
        ttk.Button(bar, text="Lua template", command=lambda: self.insert_template("lua")).pack(side="left")
        self.status = ttk.Label(bar, text="Ready", foreground="#9aabc2")
        self.status.pack(side="right")
        self.notebook = ttk.Notebook(main); self.notebook.pack(fill="both", expand=True)
        console_bar = ttk.Frame(main); console_bar.pack(fill="x", pady=(10,4))
        ttk.Label(console_bar, text="OUTPUT / ERRORS", foreground="#9aabc2").pack(side="left")
        ttk.Button(console_bar, text="Clear", command=self.clear_console).pack(side="right")
        self.console = tk.Text(main, height=9, state="disabled", wrap="word",
            bg="#070d16", fg="#b9d8c0", insertbackground="white",
            font=("Consolas", 9), relief="flat", padx=10, pady=8)
        self.console.pack(fill="x")
        footer = ttk.Frame(self, padding=(16,5)); footer.pack(fill="x")
        ttk.Label(footer, text="Uses official mod loaders, plugin SDKs and documented APIs. No process injection or anti-cheat bypass.",
                  foreground="#8293aa").pack(side="left")

    def load_settings(self):
        try: return json.loads(SETTINGS.read_text(encoding="utf-8"))
        except Exception: return {}

    def save_settings(self):
        SETTINGS.write_text(json.dumps({"profiles": self.profiles}, indent=2), encoding="utf-8")

    def refresh_profiles(self):
        self.profile_tree.delete(*self.profile_tree.get_children())
        for p in self.profiles: self.profile_tree.insert("", "end", text=p["name"], values=(p["folder"],))

    def selected_profile(self):
        sel = self.profile_tree.selection()
        if not sel: return None
        name = self.profile_tree.item(sel[0], "text")
        return next((p for p in self.profiles if p["name"] == name), None)

    def add_profile(self):
        name = simpledialog.askstring("Add game profile", "Game name:", parent=self)
        if not name: return
        folder = filedialog.askdirectory(title="Choose the game's official Mods/Plugins folder")
        if not folder: return
        self.profiles.append({"name": name.strip(), "folder": folder})
        self.save_settings(); self.refresh_profiles()
        self.log(f"Profile added: {name}")

    def open_profile_folder(self):
        p = self.selected_profile()
        if not p: messagebox.showinfo("Select profile", "Choose a profile first."); return
        Path(p["folder"]).mkdir(parents=True, exist_ok=True)
        os.startfile(p["folder"])

    def refresh_projects(self):
        self.project_tree.delete(*self.project_tree.get_children())
        for f in sorted(PROJECTS.iterdir()):
            if f.is_file() and f.suffix.lower() in (".py", ".lua", ".txt"):
                self.project_tree.insert("", "end", text=f.name)

    def new_tab(self):
        tab = EditorTab(self)
        self.add_tab(tab)

    def add_tab(self, tab):
        self.tabs.append(tab)
        self.notebook.add(tab.frame, text=tab.title)
        self.notebook.select(tab.frame)
        self.update_status()

    def active_tab(self):
        selected = self.notebook.select()
        for tab in self.tabs:
            if str(tab.frame) == selected: return tab
        return None

    def update_tab_title(self, tab):
        title = tab.title + (" •" if tab.dirty else "")
        try: self.notebook.tab(tab.frame, text=title)
        except tk.TclError: pass

    def update_status(self):
        tab = self.active_tab()
        if tab:
            line = int(tab.text.index("insert").split(".")[0])
            self.status.configure(text=f"{tab.title}  |  Line {line}")

    def open_file(self):
        p = filedialog.askopenfilename(filetypes=[("Scripts", "*.py *.lua *.txt"), ("All files", "*.*")])
        if not p: return
        self.load_path(Path(p))

    def load_path(self, path):
        try:
            tab = EditorTab(self, path=path)
            self.add_tab(tab)
        except Exception as e: messagebox.showerror("Open error", str(e))

    def open_project(self, _=None):
        sel = self.project_tree.selection()
        if sel: self.load_path(PROJECTS / self.project_tree.item(sel[0], "text"))

    def save_current(self):
        tab = self.active_tab()
        if not tab: return
        if not tab.path:
            p = filedialog.asksaveasfilename(initialdir=PROJECTS, defaultextension=".py",
                filetypes=[("Python", "*.py"), ("Lua", "*.lua"), ("All files", "*.*")])
            if not p: return
            tab.path = Path(p)
        try:
            tab.path.parent.mkdir(parents=True, exist_ok=True)
            tab.path.write_text(tab.get(), encoding="utf-8")
            tab.dirty = False; self.update_tab_title(tab); self.refresh_projects()
            self.log(f"Saved {tab.path}")
        except Exception as e: messagebox.showerror("Save error", str(e))

    def insert_template(self, lang):
        tab = self.active_tab()
        if not tab: return
        if tab.dirty and not messagebox.askyesno("Replace editor", "Replace current editor contents?"): return
        tab.text.delete("1.0", "end")
        tab.text.insert("1.0", LUA_TEMPLATE if lang == "lua" else PY_TEMPLATE)
        tab.dirty = True; self.update_tab_title(tab)

    def export_current(self):
        tab = self.active_tab(); profile = self.selected_profile()
        if not tab: return
        if not profile:
            messagebox.showinfo("Select profile", "Create/select a game profile first."); return
        if not tab.path: self.save_current()
        if not tab.path: return
        dest = Path(profile["folder"]) / tab.path.name
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(tab.get(), encoding="utf-8")
            self.log(f"Exported {dest}")
            messagebox.showinfo("Export complete", f"File copied to:\n{dest}\n\nConfirm the game supports this language, extension and folder.")
        except Exception as e: messagebox.showerror("Export error", str(e))

    def run_current(self):
        tab = self.active_tab()
        if not tab: return
        if self.process and self.process.poll() is None:
            messagebox.showwarning("Busy", "Stop the current script before starting another."); return
        suffix = tab.path.suffix.lower() if tab.path else ".py"
        if suffix == ".lua":
            exe = shutil.which("lua") or shutil.which("lua.exe")
            if not exe:
                messagebox.showerror("Lua interpreter not found",
                    "Install Lua and add lua.exe to PATH, then restart the app. Lua scripts also need the target game's supported mod API.")
                return
            cmd_prefix = [exe]
        else:
            cmd_prefix = [sys.executable, "-u"]
        temp = DATA / ("_active_script" + (".lua" if suffix == ".lua" else ".py"))
        temp.write_text(tab.get(), encoding="utf-8")
        self.log(f"$ {' '.join(cmd_prefix)} {temp.name}")
        def worker():
            try:
                self.process = subprocess.Popen(cmd_prefix + [str(temp)], cwd=str(DATA),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace")
                for line in self.process.stdout:
                    self.queue.put(line.rstrip())
                code = self.process.wait()
                self.queue.put(f"[Process exited: {code}]")
            except Exception as e: self.queue.put(f"[Runner error] {e}")
        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate(); self.log("Stop requested.")
        else: self.log("No active process.")

    def log(self, msg): self.queue.put(str(msg))

    def drain_output(self):
        try:
            while True:
                line = self.queue.get_nowait()
                self.console.configure(state="normal")
                self.console.insert("end", line + "\n")
                self.console.see("end")
                self.console.configure(state="disabled")
        except queue.Empty: pass
        self.after(100, self.drain_output)

    def clear_console(self):
        self.console.configure(state="normal"); self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def close(self):
        if self.process and self.process.poll() is None:
            if not messagebox.askyesno("Script running", "A script is still running. Stop it and exit?"): return
            self.process.terminate()
        self.destroy()


if __name__ == "__main__":
    Hub().mainloop()
