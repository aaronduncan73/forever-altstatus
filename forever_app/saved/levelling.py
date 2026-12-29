"""Display companion level-ups. Durations are played time, never wall time."""
from datetime import datetime
from statistics import median


def remaining(history, level):
    rows = history.get("rows", {})
    elapsed = history.get("elapsed")
    times = [r["took"] for n, r in sorted(rows.items()) if n <= level and r["took"]]
    if (level >= 60 or history.get("level") != level or elapsed is None or
            len(times) < 2 or max(rows) > level):
        return None
    return max(0, round(median(times[-5:])) - elapsed)


def duration(value):
    if value is None:
        return "—"
    hours, rest = divmod(value, 3600)
    return f"{hours}:{rest//60:02}:{rest%60:02}"


def summary(history, level):
    if not history:
        return "No level-ups recorded yet."
    if level >= 60:
        return "Level cap reached."
    value = remaining(history, level)
    if value is None:
        return "Next level · not enough history yet or current time unavailable."
    if not value:
        return "At or beyond recent median · no estimate."
    return f"About {duration(value)} to level {level+1} · recent median"


def detail(history):
    return [("Level", "Reached", "Previous", "/played")] + [
        (str(n), datetime.fromtimestamp(r["at"]).strftime("%d %b %Y") if r["at"] else "—",
         duration(r["took"]), duration(r["played"]))
        for n, r in sorted(history["rows"].items(), reverse=True)]


def compare(series):
    levels = sorted({n for h in series.values() for n in h["rows"]}, reverse=True)
    return [("Level", *series)] + [
        (str(n), *(duration(h["rows"].get(n, {}).get("played")) for h in series.values()))
        for n in levels]


def grid(text, index, rows, limit=6):
    import tkinter as tk
    from tkinter import ttk, font
    from forever_app.window import theme

    frame = ttk.Frame(text)
    frame.copied_rows = rows  # pyright: ignore[reportAttributeAccessIssue]
    face = theme.font(0)
    bold = theme.font(0, True)
    measure = font.Font(font=bold)
    step = measure.metrics("linespace") + theme.dense(8)
    widths = [max(map(measure.measure, column)) + theme.dense(16) for column in zip(*rows)]
    width, height = sum(widths), len(rows)*step
    view = tk.Canvas(frame, bg=theme.BG, highlightthickness=0, height=min(height, limit*step),
                     width=1, scrollregion=(0, 0, width, height), yscrollincrement=step)
    view.grid(row=0, column=0, sticky="ew")
    frame.columnconfigure(0, weight=1)
    vertical = ttk.Scrollbar(frame, command=view.yview)
    if len(rows) > limit:
        vertical.grid(row=0, column=1, sticky="ns")
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=view.xview)
    view.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    for i, row in enumerate(rows):
        y = i * step
        if i % 2:
            view.create_rectangle(0, y, width, y+step, fill=theme.PANEL, outline="")
        x = theme.dense(8)
        for cell, size in zip(row, widths):
            view.create_text(x, y+step//2, anchor="w", text=cell, font=face if i else bold,
                             fill=theme.TEXT if i else theme.GOLD)
            x += size

    def resize(event=None):
        room = max(120, text.winfo_width() - theme.dense(42) - (vertical.winfo_reqwidth() if len(rows) > limit else 0))
        view.configure(width=min(room, width))
        if room < width:
            horizontal.grid(row=1, column=0, sticky="ew")
        else:
            view.xview_moveto(0)
            horizontal.grid_remove()

    binding = text.bind("<Configure>", resize, add="+")
    frame.bind("<Destroy>", lambda e: text.unbind("<Configure>", binding))
    resize()
    text.configure(state="normal")
    text.window_create(index, window=frame)
    text.configure(state="disabled")
    return frame
