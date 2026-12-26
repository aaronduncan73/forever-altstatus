"""Account Legacy page shared by all characters."""
import re
import tkinter as tk
from tkinter import ttk

from findbox import FindBox
from forever_altstatus.wording import plural
import legacy
import outdoor
import theme
import widgets


def in_order(name):
    """Sorts 'Rank 3' before 'Rank 10'."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", name.casefold())]


class LegacyPage(ttk.Frame):
    def __init__(self, parent, follow):
        super().__init__(parent, padding=(8, 5))
        self.follow = follow
        self.rows, self.selected = {}, None
        self.sort, self.reverse = "#0", False
        self.expanded = True
        self.account = {}
        self.search = tk.StringVar()
        self.kind = tk.StringVar(value="All kinds")
        self.hide, self.show_unlisted = tk.BooleanVar(), tk.BooleanVar()
        self.targets, self.reasons = {}, {}         # text tag -> where its link goes, and why it is an estimate
        self._build_filters()
        self.split = ttk.Panedwindow(self, orient="horizontal")
        self.split.pack(fill="both", expand=True)
        left, self.right = ttk.Frame(self.split, width=1), ttk.Frame(self.split, width=1)
        # Split by the available width, not the tree's requested column widths.
        left.grid_propagate(False)
        self.right.pack_propagate(False)
        self.split.add(left, weight=55)
        self.split.add(self.right, weight=45)
        self._build_tree(left)
        self._build_details()
        for var in (self.search, self.kind, self.hide, self.show_unlisted, self.character):
            var.trace_add("write", self.redraw)

    def _build_filters(self):
        self.score = ttk.Label(self, foreground=theme.GOLD, font=theme.font(2, True))
        self.score.pack(fill="x")
        self.info = ttk.Label(self, foreground=theme.DIM, font=theme.font(-1))
        self.info.pack(fill="x", pady=(0, 6))
        for label in (self.score, self.info):
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(180, e.width - 8)))
        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 6))
        self.character = tk.StringVar(value="All characters")
        self.choice = ttk.Combobox(filters, textvariable=self.character, state="readonly", width=16)
        self.choice.pack(side="left", padx=(0, 10))
        ttk.Label(filters, text="Find").pack(side="left")
        ttk.Checkbutton(filters, text="Hide done", variable=self.hide).pack(side="right", padx=5)
        self.only = ttk.Checkbutton(filters, text="Show unlisted", variable=self.show_unlisted)
        self.pick_kind(filters)
        self.find = FindBox(filters, self.search, 8)
        self.find.pack(side="left", padx=6, fill="x", expand=True)

    def _build_tree(self, left):
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        tree = self.tree = ttk.Treeview(left, columns=("points", "progress", "status"),
                                        selectmode="browse", height=1)
        tree.grid(row=0, column=0, sticky="nsew")
        ybar = ttk.Scrollbar(left, command=tree.yview)
        ybar.grid(row=0, column=1, sticky="ns")
        xbar = ttk.Scrollbar(left, orient="horizontal", command=tree.xview)
        xbar.grid(row=1, column=0, sticky="ew")

        def scroll(first, last):
            xbar.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                xbar.grid_remove()
            else:
                xbar.grid()
        tree.configure(yscrollcommand=ybar.set, xscrollcommand=scroll)
        tree.tag_configure("group", background=theme.HEAD, foreground=theme.GOLD, font=theme.font(0, True))
        tree.tag_configure("done", foreground=theme.GOOD)
        tree.tag_configure("quiet", foreground=theme.DIM)
        tree.tag_configure("stripe", background=theme.STRIPE)
        tree.bind("<<TreeviewSelect>>", self.pick)
        tree.bind("<Return>", self.toggle_group)

    def _build_details(self):
        self.quick = ttk.Button(self.right, command=self.toggle_quick)
        self.quick.pack(fill="x")
        self.box = ttk.Frame(self.right)
        self.box.pack(fill="both", expand=True, pady=(5, 0))
        self.detail = tk.Text(self.box, width=1, height=1, padx=10, pady=6, wrap="word", takefocus=True,
                              bg=theme.PANEL, fg=theme.TEXT, font=theme.font(), cursor="arrow",
                              relief="flat", selectbackground=theme.SELECT)
        bar = ttk.Scrollbar(self.box, command=self.detail.yview)
        bar.pack(side="right", fill="y")
        self.detail.configure(yscrollcommand=bar.set)
        self.detail.pack(fill="both", expand=True)
        for tag, colour, font in (("title", theme.GOLD, theme.font(2, True)),
                                  ("head", theme.GOLD, theme.font(0, True)),
                                  ("done", theme.GOOD, theme.font()),
                                  ("dim", theme.DIM, theme.font(-1))):
            self.detail.tag_configure(tag, foreground=colour, font=font)
        self.detail.tag_configure("link", foreground=theme.LINK, underline=True)
        self.detail.tag_bind("link", "<Enter>", lambda e: self.detail.configure(cursor="hand2"))
        self.detail.tag_bind("link", "<Leave>", lambda e: self.detail.configure(cursor="arrow"))
        self.detail.tag_bind("link", "<Button-1>", self.activate)
        self.detail.bind("<Return>", self.activate)
        self.detail.bind("<Tab>", lambda e: self.step(1))
        self.detail.bind("<Shift-Tab>", lambda e: self.step(-1))
        self.detail.tag_configure("picked", background=theme.SELECT)
        self.tip = widgets.Tooltip(self.winfo_toplevel())
        self.detail.tag_bind("estimate", "<Enter>", self.explain)
        self.detail.tag_bind("estimate", "<Leave>", lambda e: self.tip.hide())

    def pick_kind(self, filters):
        self.kind_box = ttk.Combobox(filters, textvariable=self.kind, state="readonly", width=23,
                                     values=("All kinds", *legacy.GROUPS))
        self.kind_box.pack(side="right", padx=5)

    def load(self, rows, state, source, people=()):
        self.rows = {str(row.id): row for row in rows}
        self.account = state
        names = sorted(set(people) | {who for row in rows for who in row.contributors}
                       | set(legacy.table(state.get("allocations"))))
        self.choice.configure(values=["All characters", *names])
        if self.character.get() not in names and self.character.get() != "All characters":
            self.character.set("All characters")
        self.score.configure(text=legacy.totals(rows))
        if state.get("listed"):
            self.only.pack(side="right", padx=4)
        else:
            self.only.pack_forget()
        if not state.get("achievements"):
            line = "Install or update ForeverAltStatus to 1.8.0, log in, then log out or /reload and refresh here."
        else:
            line = "Last recorded " + legacy.recorded(state)
            hidden = sum(not r.listed for r in rows)
            if hidden:
                line += f"   ·   {hidden} unlisted IDs excluded from totals"
            if any(r.listed and (r.points is None or r.done is None or r.known < r.total) for r in rows):
                line += "   ·   + means incomplete"
        self.info.configure(text=line + "   ·   " + source)
        scale = theme.SIZE / 9
        for key, width in zip(("#0", "points", "progress", "status"), (214, 76, 86, 94)):
            n = int(width * scale)
            self.tree.column(key, width=n, minwidth=n, stretch=key == "#0",
                             anchor="w" if key in ("#0", "status") else "center")
        self.redraw()

    def sort_by(self, key):
        self.reverse = not self.reverse if key == self.sort else key != "#0"
        self.sort = key
        self.redraw()

    def toggle_group(self, _event):
        tag = self.tree.focus()
        if tag in legacy.GROUPS:
            self.tree.item(tag, open=not self.tree.item(tag, "open"))

    def redraw(self, *_args):
        tree = self.tree
        closed = {k for k in tree.get_children() if not tree.item(k, "open")}
        tree.delete(*tree.get_children())
        for key, title in (("#0", "Challenge"), ("points", "Points"), ("progress", "Progress")):
            arrow = (" ▼" if self.reverse else " ▲") if key == self.sort else ""
            tree.heading(key, text=title + arrow, command=lambda k=key: self.sort_by(k))
        tree.heading("status", text="Status")
        query = self.search.get().strip()
        who = self.character.get()
        chosen = [r for r in self.rows.values() if (not self.hide.get() or not r.done)
                  and (who == "All characters" or who in r.contributors)
                  and (self.show_unlisted.get() or r.listed) and self.kind.get() in ("All kinds", r.group)]
        rows = [r for r in chosen if not query or r.matches(query)]
        self.find.found(len(rows), len(chosen))
        self.picks = legacy.quickest(rows)

        def value(r):
            return {"#0": in_order(r.name), "points": r.points, "progress": r.fraction}[self.sort]
        visible = []
        for group in legacy.GROUPS:
            items = [r for r in rows if r.group == group]
            if not items:
                continue
            tree.insert("", "end", iid=group, text=f"{group}  ({len(items)})", tags=("group",),
                        open=bool(query) or group not in closed)
            known = [r for r in items if value(r) not in (None, -1)]
            unknown = [r for r in items if value(r) in (None, -1)]
            for i, row in enumerate(sorted(known, key=value, reverse=self.reverse) + unknown):
                tag = "quiet" if not row.listed else "done" if row.done else ""
                tree.insert(group, "end", iid=str(row.id), text=row.name,
                            values=(row.points or "—", row.progress, row.status),
                            tags=(tag, "stripe" if i % 2 else ""))
                visible.append(str(row.id))
        if self.selected not in visible:
            self.selected = str(self.picks[0].id) if self.picks else next(iter(visible), None)
        if self.selected:
            tree.selection_set(self.selected)
            tree.focus(self.selected)
            # Keep the group heading visible when selecting the first item.
            if tree.item(tree.parent(self.selected), "open"):
                tree.see(self.selected)
                if visible.index(self.selected) < 4:
                    tree.yview_moveto(0)
        self.render()

    def pick(self, _event):
        key = next(iter(self.tree.selection()), None)
        if key in self.rows and key != self.selected:
            self.selected = key
            self.render(show_detail=True)

    def toggle_quick(self):
        self.expanded = not self.expanded
        self.render()

    def step(self, direction):
        text = self.detail
        selected = text.tag_ranges("picked")
        tags = text.tag_names(selected[0]) if selected else ()
        index = next((i for i, tag in enumerate(self.targets) if tag in tags),
                     -1 if direction > 0 else len(self.targets)) + direction
        text.tag_remove("picked", "1.0", "end")
        if 0 <= index < len(self.targets):
            start, end = text.tag_ranges(f"target{index}")
            text.tag_add("picked", start, end)
            text.see(start)
        else:
            (text.tk_focusNext() if direction > 0 else text.tk_focusPrev()).focus_set()
        return "break"

    def activate(self, event):
        if event.keysym == "Return":
            selected = self.detail.tag_ranges("picked")
            if not selected:
                return "break"
            index = selected[0]
        else:
            index = f"@{event.x},{event.y}"
        for tag in self.detail.tag_names(index):
            if tag in self.targets:
                target = self.targets[tag]
                if target[0] == "pick":
                    self.selected = target[1]
                    self.tree.selection_set(self.selected)
                    self.tree.focus(self.selected)
                    self.tree.see(self.selected)
                    self.render(show_detail=True)
                else:
                    self.follow(target)
                break
        return "break"

    def explain(self, event):
        for tag in self.detail.tag_names(f"@{event.x},{event.y}"):
            if tag in self.reasons:
                self.tip.show(event, self.reasons[tag])
                break

    def put(self, message, style=""):
        self.detail.insert("end", message, (style,) if style else ())

    def link(self, label, target):
        tag = f"target{len(self.targets)}"
        self.targets[tag] = target
        self.detail.insert("end", label, ("link", tag))

    def evidence(self, label, reason):
        """Where a figure comes from. An estimate says why while the mouse is over it."""
        if reason:
            tag = f"why{len(self.reasons)}"
            self.reasons[tag] = reason
            self.detail.insert("end", label + "\n", ("dim", "estimate", tag))
        else:
            self.put(label + "\n", "done" if label.strip().startswith("Recorded") else "dim")

    def render(self, show_detail=False):
        text = self.detail
        self.targets.clear()
        self.tip.hide()
        self.reasons.clear()
        text.configure(state="normal", cursor="arrow")
        text.delete("1.0", "end")
        self.quick.configure(text=("▾  " if self.expanded else "▸  ") + "Quickest points next")
        if self.character.get() != "All characters":
            self._show_allocation(self.character.get())
        if self.expanded:
            self._show_quickest()
        text.mark_set("detail_start", "end-1c")
        text.mark_gravity("detail_start", "left")
        row = self.rows.get(self.selected)
        if row:
            self._show_challenge(row)
            self._show_criteria(row)
            self._show_places(row)
        else:
            self.put("No matches. Change the search or filters.", "dim")
        text.configure(state="disabled")
        text.yview("detail_start" if show_detail else "1.0")

    def _show_allocation(self, who):
        self.put(f"{who} · Legacy allocation\n", "head")
        for line in legacy.allocation(self.account, who):
            self.put(line + "\n")
        self.put("Includes probable contributions and area sightings. Totals are account-wide.\n\n", "dim")

    def _show_quickest(self):
        self.put("Closest to done first, then most points.\n", "dim")
        for r in self.picks:
            self.put(f"+{r.points}   ", "head")
            self.link(r.name, ("pick", str(r.id)))
            self.put(f"   {r.left}" + ("  ·  " + r.best if r.best else "") + "\n", "dim")
        if not self.picks:
            self.put("No open challenges with both points and complete progress data.\n", "dim")
        self.put("\n")

    def _show_challenge(self, row):
        """Its name, points and state, who is best placed, and the pages it leads to."""
        self.put(row.name + "\n", "title")
        self.put(f"{plural(row.points, 'point') if row.points else '— points'}   ·   {row.status}   ·   {row.progress}", "head")
        if row.date:
            self.put("   ·   " + row.date, "done")
        self.put(f"\n{row.group}  ·  #{row.id}\n", "dim")
        if row.description:
            self.put("\n" + row.description + "\n")
        if row.candidate and not row.done:
            self.put("\nBest placed   ", "head")
            self.link(row.best, ("character", row.candidate))
            self.put("\n")
        targets = [(label if target[0] != "plan" else "Profession plan", target)
                   for label, target in row.links if target[0] not in ("zone", "character")]
        if targets:
            self.put("\nWhere to go\n", "head")
            for i, (label, target) in enumerate(targets):
                if i:
                    self.put("   \u00b7   ", "dim")
                self.link(label, target)
            self.put("\n")

    def _show_criteria(self, row):
        self.put("\nCriteria\n", "head")
        for c in row.criteria:
            done = c.get("done")
            label = "Done" if done is True else "Left" if done is False else "Unknown"
            self.put(label + "    ", "done" if done is True else "dim")
            self.put(legacy.string(c.get("text")) or f"Criterion {c['index']}")
            self.put("  " + legacy.quantity(c) + "\n", "dim")
            if c.get("quantity") != 0 or done or c.get("evidence") != "unknown":
                self.evidence("      " + c.get("evidence", "unknown"), c.get("guess"))
        if not row.criteria and row.done:
            self.put("Completed · ", "done")
            self.evidence(row.evidence, row.guess)
        elif not row.criteria or row.total > len(row.criteria):
            self.put("No further criteria recorded.\n", "dim")

    def _show_places(self, row):
        if row.group == "Exploration" and row.places:
            self.put("\nExplore by zone\n", "head")
            self.put("Area sightings are per character. Only the game awards account credit.\n", "dim")
        elif row.places:
            self.put("\nLocations  ·  open outdoor map\n", "head")
        previous = None
        for p in row.places:
            zone = outdoor.ZONES.get(p["zone"], (None,))[0]
            if previous != zone and zone:
                self.put("\n")
                self.link(zone, ("zone", zone))
                self.put("\n")
            previous = zone
            self.put(p.get("name") or legacy.destination(p) or f"Criterion {p['id']}")
            if "x" in p and "y" in p:
                self.put("  %.1f, %.1f" % (100*p["x"], 100*p["y"]), "dim")
            seen = self._seen_by(p) if p["kind"] == "explore" else ()
            if seen:
                self.put("   Seen by " + ", ".join(seen), "done")
            self.put("\n")

    def _seen_by(self, place):
        """The characters who have set foot there."""
        return sorted(legacy.shown_name(self.account, name)
                      for name, ids in legacy.table(self.account.get("explored")).items()
                      if isinstance(name, str) and legacy.table(ids).get(place["id"]) is True)
