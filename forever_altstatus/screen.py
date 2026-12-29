"""How large this screen shows everything. Distances are written as pixels of an ordinary screen, in windows and in the
pictures of maps, and go through dense()."""
import math

DENSITY = 1.0               # 1.5 where Windows shows everything at 150%. The theme sets it before anything is drawn.


def dense(n):
    """`n` pixels of an ordinary screen, on this one."""
    return math.floor(n * DENSITY + .5)


def ordinary(n):
    """The other way round. Sizes are saved like this, so that they are right on another screen as well."""
    return round(n / DENSITY)
