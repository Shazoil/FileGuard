import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from integrity import get_key, read_session
from monitor import export


def collect(folder):
    key = get_key()
    rows, errors = [], []
    for path in sorted(folder.glob("FileGuard-*.jsonl"), reverse=True):
        try:
            items = read_session(path, key)
        except (OSError, ValueError) as exc:
            errors.append(f"{path.name} | {exc}")
            continue
        header = items[0]
        for item in items[1:]:
            kind = item.get("change", "Scan error" if "error" in item else "Session closed")
            rows.append((path, (item["utc"], kind, item.get("path", ""),
                                " ".join((item.get("severity", ""), item.get("review", item.get("error", "")))), header["root"], path.name)))
    return rows, errors


def history(parent, initial):
    folder = filedialog.askdirectory(parent=parent, title="Choose your session log folder", initialdir=initial)
    if not folder:
        return
    win = tk.Toplevel(parent, bg="#0b1220", padx=16, pady=16)
    win.title("CipherVale FileGuard   /   Authenticated history")
    win.geometry("1100x530")
    from native import tk_title
    win.after(80, lambda:tk_title(win))
    status = tk.StringVar(value="Authenticating session records...")
    tk.Label(win, textvariable=status, bg="#0b1220", fg="#56e5be", anchor="w").pack(fill="x")
    query = tk.StringVar()
    entry = ttk.Entry(win, textvariable=query)
    entry.pack(fill="x", pady=10)
    entry.focus_set()
    bar = tk.Frame(win,bg="#0b1220")
    bar.pack(side="bottom", fill="x", pady=8)
    grid = ttk.Treeview(win, columns=("UTC","Event","Path","Review","Folder","Session"), show="headings")
    for name,width in zip(grid["columns"],(190,120,180,170,180,220)):
        grid.heading(name,text=name)
        grid.column(name,width=width)
    scroll = ttk.Scrollbar(win,command=grid.yview)
    grid.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    grid.pack(fill="both",expand=True)
    rows, errors = [], []

    def refresh(*args):
        grid.delete(*grid.get_children())
        terms = query.get().casefold().split()
        count = 0
        for i, (_, values) in enumerate(rows):
            text = " ".join(values).casefold()
            if all(term in text for term in terms):
                if count < 1000:
                    grid.insert("", "end", iid=str(i), values=values)
                count += 1
        status.set(f"{count} matches (first 1000 shown)   /   {len(errors)} sessions excluded   /   Search UTC, filename, folder or event")

    def save():
        if not grid.selection():
            return messagebox.showinfo("History","Select a row first.",parent=win)
        path = rows[int(grid.selection()[0])][0]
        dest = filedialog.asksaveasfilename(parent=win,defaultextension=".html",filetypes=[("HTML","*.html")])
        if dest:
            try:
                export(path,dest)
                messagebox.showinfo("Report saved",dest,parent=win)
            except Exception as exc:
                messagebox.showerror("Export failed",str(exc),parent=win)

    ttk.Button(bar,text="Export selected session",command=save).pack(side="left")
    ttk.Button(bar,text="Excluded sessions",command=lambda:messagebox.showinfo(
        "Unverified or incomplete", "\n".join(errors[:20]) or "None",parent=win)).pack(side="left")
    pool = ThreadPoolExecutor(1)
    task = pool.submit(collect,Path(folder))
    pool.shutdown(wait=False)

    def finish():
        nonlocal rows, errors
        if not task.done():
            win.after(100,finish)
            return
        try:
            rows, errors = task.result()
            query.trace_add("write", refresh)
            refresh()
        except Exception as exc:
            status.set(str(exc))
    finish()
