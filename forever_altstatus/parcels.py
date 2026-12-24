"""Who should mail what to whom: things one character needs and another has to spare."""
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import NamedTuple


class Want(NamedTuple):
    """`count` is all that is still missing: less than that wouldn't finish the job."""
    who: str
    item: int
    count: int
    why: str


class Parcel(NamedTuple):
    """One thing for `sender` to put in the mail."""
    sender: str
    want: Want


def shared_out(wants: Iterable[Want], spare: Mapping[tuple[str, int], int]) -> list[Parcel]:
    """Each want goes to one sender who has all of it. `spare`: (character, item) -> how many they could send.

    A sender who can help the same character with more is asked first, so that fewer have to log in."""
    left, wants = Counter(spare), list(wants)
    helps = Counter((sender, want.who) for want in wants for sender, item in left
                    if item == want.item and left[sender, item] >= want.count and sender != want.who)
    out = []
    for want in wants:
        able = [sender for sender, item in left
                if item == want.item and sender != want.who and left[sender, item] >= want.count]
        if able:
            sender = max(sorted(able), key=lambda w: (helps[w, want.who], left[w, want.item]))
            left[sender, want.item] -= want.count
            out.append(Parcel(sender, want))
    return out
