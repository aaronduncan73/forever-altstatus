"""What other addons know, as a test wants it."""
from unittest.mock import Mock

from forever_app.quests.referencedata import Reading, ReferenceData


def known(plan=None, zones=None, loot=None):
    """The real service: `plan` and `zones` are all there is to know about quests, `loot` about drops."""
    failed = None if plan else LookupError("this test has no quest data")
    return ReferenceData(Mock(), Reading(plan, zones, loot or plan, None, failed, ()))
