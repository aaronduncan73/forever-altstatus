"""Walking within sight of hostile creatures, and what that costs.

The quickest way can lead past creatures that nobody of the character's level would beat alone. So each yard within
sight of one is charged more, the stronger it is for the character. Like the prices of the player's own hazards, this is
weighed against time and never shown as time.
"""
TOP = 60                    # the highest character level
ELITE = 4                   # levels that an elite counts as stronger
STEPS = -5, 3, 6, 10        # levels above the character from which the next price counts
PRICES = 0, .4, 1, 3, 6     # extra yards for a yard within sight: below the first step, from the first on, and so on
NEAREST, EVEN, FARTHEST = 5, 20, 45     # yards at which it notices a character: at the least, at the same level, at the most


def noticed(level, elite, distance):
    """For each step, the highest character level that still counts as that much weaker and is noticed this far away.
    0 where there is none."""
    if distance > FARTHEST:
        return 0, 0, 0, 0
    seen = TOP if distance <= NEAREST else level + EVEN - distance      # one yard more for each level it is above
    strength = level + ELITE * elite
    return tuple(max(0, min(TOP, int(min(seen, strength - step)))) for step in STEPS)
