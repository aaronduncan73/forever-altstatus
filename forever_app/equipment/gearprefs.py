"""Equipment preferences. Only store active rules, never defaults."""
from tkinter import ttk, BooleanVar

from forever_app.equipment import gearplan

MELEE = ("Sword", "Dagger", "Mace", "Axe", "Fist Weapon", "Staff", "Polearm")
RANGED = ("Bow", "Gun", "Crossbow", "Thrown", "Wand")
GROUPS = {
    "main": ("Main hand", {"": "Either", "one": "One-hand", "two": "Two-hand"}),
    "off": ("Off hand", {"": "Any", "shield": "Shield", "weapon": "Weapon", "held": "Held in off hand"}),
    "armour": ("Armour", {"": "Any", "heaviest": "Heaviest available"}),
    "ranged": ("Ranged", {"": "Any"}),
}


def describe(group, rule, cls, level):
    value = GROUPS[group][1].get(rule.get("hand"), "")
    if group == "armour":
        value = gearplan.heaviest(cls, level) or value
    types = rule.get("types", [])
    names = "/".join(types) if len(types) < 3 else "%d types" % len(types)
    return " ".join(filter(None, (value, names)))


def summary(prefs, cls, level):
    return " · ".join(group.title() + " " + describe(group, prefs[group], cls, level)
                      + (" (strict)" if prefs[group].get("mode") == "strict" else "")
                      for group in GROUPS if prefs.get(group))


def empty_hint(prefs, slot, rows, cls, level):
    slots = {"Main Hand": "main", "Off Hand": "off", "Ranged": "ranged"}
    slots.update({gearplan.SLOT_LABEL[s]: "armour" for s in gearplan.ARMOUR_SLOTS})
    for group, rule in prefs.items():
        if rule.get("mode") != "strict" or group not in GROUPS:
            continue
        if slot != "All slots" and slots.get(slot) != group:
            continue
        if not any(slots.get(r["slot"]) == group for r in rows):
            return "No matching %s upgrades (%s). Switch to Prefer to see alternatives. " % (
                GROUPS[group][0].lower(), describe(group, rule, cls, level))
    return ""


def panel(text, prefs, cls, level, apply):
    """Separate embedded rows keep the drawer scrollable at large font sizes."""
    readers = {}
    frames = []

    def frame():
        box = ttk.Frame(text)
        frames.append(box)
        text.window_create("end-1c", window=box)
        text.insert("end-1c", "\n")
        return box

    def group_controls(group, label, options):
        rule = prefs.get(group, {})
        box = frame()
        ttk.Label(box, text=label).pack(side="left", pady=(7, 2))
        mode = ttk.Combobox(box, state="readonly", width=7, values=("Prefer", "Strict"))
        mode.set("Strict" if rule.get("mode") == "strict" else "Prefer")
        mode.pack(side="left", padx=10)
        choice = ttk.Combobox(box, state="readonly", width=19, values=list(options.values()))
        choice.set(options.get(rule.get("hand"), options[""]))
        if len(options) > 1:
            choice.pack(side="left")
        if group == "armour":
            ttk.Label(frame(), text="At level %d · %s" % (level, gearplan.heaviest(cls, level))).pack()
        kinds = RANGED if group == "ranged" else MELEE if group != "armour" else ()
        selected = {}
        checks = {}
        for kind in kinds:
            if kind not in gearplan.USABLE.get(cls, {}):
                continue
            if group == "off" and (cls not in gearplan.DUAL_WIELD or kind in ("Staff", "Polearm")):
                continue
            if len(selected) % 3 == 0:
                line = frame()
            selected[kind] = BooleanVar(box, value=kind in rule.get("types", []))
            checks[kind] = ttk.Checkbutton(line, text=kind, variable=selected[kind])
            checks[kind].pack(side="left", padx=(0, 6))

        def refresh(_event=None):
            for kind, check in checks.items():
                allowed = (group != "off" or choice.get() == "Weapon") and (
                    choice.get() != "Two-hand" or kind in gearplan.TWO_HANDED.get(cls, ())) and (
                    choice.get() != "One-hand" or kind not in ("Staff", "Polearm"))
                check.state(["!disabled" if allowed else "disabled"])

        def read():
            hand = next(k for k, label in options.items() if label == choice.get())
            types = [kind for kind, flag in selected.items()
                     if flag.get() and not checks[kind].instate(["disabled"])]
            result = {}
            if hand:
                result["hand"] = hand
            if types:
                result["types"] = types
            if result:
                result["mode"] = mode.get().lower()
            return result

        choice.bind("<<ComboboxSelected>>", refresh)
        refresh()
        readers[group] = read

    text.configure(state="normal")
    for group, (label, options) in GROUPS.items():
        options = dict(options)
        if group == "main" and not gearplan.TWO_HANDED.get(cls):
            options.pop("two")
        if group == "off":
            if cls not in gearplan.DUAL_WIELD:
                options.pop("weapon")
            if "Shield" not in gearplan.USABLE.get(cls, {}):
                options.pop("shield")
        if group == "ranged" and not set(RANGED).intersection(gearplan.USABLE.get(cls, {})):
            continue
        group_controls(group, label, options)
    footer = frame()
    ttk.Button(footer, text="Apply preferences", style="Accent.TButton", command=lambda: apply(
        {k: rule for k, read in readers.items() if (rule := read())})).pack(side="left", pady=10)
    ttk.Button(footer, text="Clear all", command=lambda: apply({})).pack(side="left", padx=10)
    text.configure(state="disabled")
    return frames
