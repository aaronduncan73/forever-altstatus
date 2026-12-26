"""What other addons know, as a test wants it."""
from referencedata import ReferenceData


def known(plan=None, zones=None):
    """The real service with nothing left to read: `plan` and `zones` are all there is."""
    found = unread()
    found.plan, found.zones = plan, zones
    found.failed = None if plan else LookupError("this test has no quest data")
    return found


def unread():
    """The real service before anything has asked for the quests."""
    found = ReferenceData.__new__(ReferenceData)
    found.plan = found.zones = found.drops = found.failed = None
    return found
