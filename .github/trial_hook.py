import re
s=open('theme.py',encoding='utf-8').read(); s,n=re.subn(r'(?m)^VERSION = .*$','VERSION = "0.0.1"',s); assert n==1; open('theme.py','w',encoding='utf-8').write(s)
s=open('altgui.py',encoding='utf-8').read()
a='        callbacks.after_idle(_smoke_close, window, marker)\n'; assert a in s
s=s.replace(a,'        root.after(1500, _trial, root, marker)\n')
s+='''

def _trial(root, marker, turn=[0]):
    import gc, helpui, json, macupdate
    menu = next(o for o in gc.get_objects() if isinstance(o, helpui.HelpMenu))
    if not turn[0]:
        menu.check_updates()
    turn[0] += 1
    with open(marker + ".old", "w") as out:
        json.dump({"turn": turn[0], "installed": menu.INSTALLED, "app": str(macupdate.installed()), "update": {k: str(v) for k, v in menu.update.items()}, "bar": [w.cget("text") for r in menu.app.update_bar.winfo_children() for w in r.winfo_children() if "text" in w.keys()]}, out)
    if menu.update["setup"] and not menu.update.get("busy") and not menu.update.get("pressed"):
        menu.update["pressed"] = True
        menu.install_update()
    root.after(1000, _trial, root, marker)
'''
open('altgui.py','w',encoding='utf-8').write(s)
