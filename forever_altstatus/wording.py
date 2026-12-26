"""How numbers and lists are written: money, times, counts and names. The same words everywhere in the window."""


def plural(number, one, many=None):
    """'1 stop', '3 stops', '2,400 crafts'. `many` is for words that don't just take an s."""
    return f"{number:,} {one if number == 1 else many or one + 's'}"


def part(some, every, one, many=None):
    """'7 of 651 stacks', or '651 stacks' when none is left out."""
    return ("" if some == every else f"{some:,} of ") + plural(every, one, many)


def listed(names):
    """'Ada', 'Ada and Bram', 'Ada, Bram and Cora'."""
    return " and ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


def spell(minutes):
    """'45 minutes', or '1.8 hours' from an hour and a half on."""
    return "%.1f hours" % (minutes / 60) if minutes >= 90 else plural(round(minutes), "minute")


def money(copper):
    """'1g 22s 82c', '48s 78c', '5c': no leading zero units."""
    copper = int(copper or 0)
    g, s, c = copper // 10000, copper // 100 % 100, copper % 100
    if g:
        return "%dg %02ds %02dc" % (g, s, c)
    if s:
        return "%ds %02dc" % (s, c)
    return "%dc" % c


def coin(copper):
    """Short price for reagents: 10c, 1s 25c, 2g 5s. Under 1c shows <1c."""
    copper = int(round(copper))
    if copper < 1:
        return "<1c"
    units = zip((copper // 10000, copper // 100 % 100, copper % 100), "gsc")
    return " ".join("%d%s" % (n, unit) for n, unit in units if n)
