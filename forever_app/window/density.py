"""Screens that show everything larger. 125% and 150% are common on Windows.

Windows draws a program that says nothing about it as on an ordinary screen, and stretches the picture. That blurs all
text, so this program draws larger itself. Tk does that for text, which has its size in points. Distances are written as
pixels of an ordinary screen: gaps grow here, for every widget at once, and any other distance goes through screen.dense().
"""
import sys

from forever_app.program import errlog

GROW = """
namespace eval ::dense {
    variable factor %s
    namespace eval ttk {}
    proc grown {gap} {
        variable factor
        set sides {}
        foreach side $gap {
            lappend sides [expr {[string is integer -strict $side] ? round($side * $factor) : $side}]
        }
        return $sides
    }
    proc with_gaps {command args} {
        set last [llength $args]
        for {set i [lsearch -glob $args {-[a-z]*}]} {$i >= 0 && $i + 1 < $last} {incr i 2} {
            if {[lindex $args $i] in {-padx -pady -padding -tabmargins}} {
                lset args $i+1 [grown [lindex $args $i+1]]
            }
        }
        uplevel 1 [list $command {*}$args]
    }
    foreach command {pack grid label frame radiobutton text ttk::label ttk::frame ttk::button ttk::style} {
        if {[info commands ::dense::$command] eq ""} {
            rename ::$command ::dense::$command
            interp alias {} ::$command {} ::dense::with_gaps ::dense::$command
        }
    }
}
"""


def draw_sharply():
    """Tell Windows, before the first window, that this program draws as large as the screen needs."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):               # set already, or before Windows 8.1
        errlog.note()


def of(root):
    """How much larger this screen shows everything: 1.5 at 150%."""
    larger = round(float(root.tk.call("tk", "scaling")) * 72 / 96, 2)
    return larger if larger > 1.1 else 1.0          # Windows goes from 100% to 125%


def grow_gaps(root, density):
    """Every gap in and around a widget grows with the text. One that was measured is given as a float: it stays as it is."""
    root.tk.eval(GROW % density)
