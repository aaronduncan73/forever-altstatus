"""Market, **Sell or disenchant**: green and blue gear nobody wears, sold against taken apart."""
from forever_app.items import disenchant
from forever_app.saved import altdata
from forever_altstatus.market import salvage
from forever_altstatus.market.profit import net
from forever_altstatus.saved import endings
from forever_app.equipment import heldgear
from forever_app.saved import inventoryfacts

VIEW = "Sell or disenchant"
COLUMNS = (("Item", "Held by", "Sells for", "Disenchanted", "Gain each", "Most likely"),
           (250, 150, 95, 105, 95, 230), {"Sells for", "Disenchanted", "Gain each"})


class Salvage:
    """Fill the view. `tab` is the Market tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app

    def enchanters(self):
        return [w for w in self.tab.traders() if "Enchanting" in (self.app.prof_rows.get(w) or {})]

    def pieces(self):
        """(holder, slot, outcomes) for what an enchanter has, or could be sent, and nobody would rather wear."""
        wanted, enchanters = self.app.held.wanted(), self.enchanters()
        for who in self.tab.traders():
            for _where, slot in inventoryfacts.placed(self.app.bags.get(who) or {}):
                helped = who in enchanters or any(e in heldgear.family(self.app, who) for e in enchanters)
                found = disenchant.outcomes(slot, who not in enchanters) if helped and slot["id"] not in wanted else ()
                if found:
                    yield who, slot, found

    def beats(self, who, slot, family, sale):
        """What disenchanting this piece brings on average, and who would do it, when that is more than `sale`. Or None."""
        hands = [w for w in (who, *family) if "Enchanting" in (self.app.prof_rows.get(w) or {})]
        found = disenchant.outcomes(slot, who not in hands) if hands else ()
        result = salvage.expected(found, self.price({o[0] for o in found})) if found else None
        return (result.worth, hands[0]) if result and result.worth > sale else None

    def price(self, names):
        ids = {name: item for item, name in self.app.item_names.items() if name in names}

        def one(name):
            return self.app.auctions.usual(ids.get(name))
        return one

    def sells(self, slot):
        """-> (what selling one brings: at the auction house after its cut, or to a vendor. The mark for a doubtful price)"""
        usual, vendor = self.app.auctions.usual(endings.of(slot)), self.tab.sell_prices().get(slot["id"])
        asked = None if usual is None else net(usual)
        if asked is None or vendor is not None and vendor > asked:
            return vendor, ""
        return asked, self.app.auctions.doubt(endings.of(slot))

    def fill(self, needle):
        table, rows = self.tab.market_tab, self.tab.market_rows
        pieces = list(self.pieces())
        price, better, total = self.price({o[0] for _who, _slot, found in pieces for o in found}), 0, 0
        for who, slot, found in pieces:
            result = salvage.expected(found, price)
            total += result is not None
            if result is None or needle and not self.tab.matches(slot["name"], who):
                continue
            (sells, doubt), (material, chance, low, high) = self.sells(slot), result.likeliest
            gain = result.worth - (sells or 0)
            better += gain > 0
            likely = "%s %s, %d%%" % (low if low == high else "%d–%d" % (low, high), material, round(chance))
            rows[table.add((slot["name"], who, "?" if sells is None else altdata.price_text(sells) + doubt, altdata.price_text(result.worth),
                            ("-" if gain < 0 else "") + altdata.price_text(abs(gain)), likely),
                           {"Item": slot["name"].lower(), "Held by": who.lower(), "Sells for": sells or 0, "Disenchanted": result.worth,
                            "Gain each": gain, "Most likely": material.lower()}, ("gain",) if gain > 0 else ())] = endings.of(slot), None
        table.footer.configure(text=self.summary(len(rows), better))
        return total

    def summary(self, count, better):
        enchanters = self.enchanters()
        if not enchanters:
            return "None of the characters shown knows Enchanting."
        return ("%d of %d pieces bring more when %s disenchants them   ·   averages from Classic's odds, at the usual prices after the "
                "cut   ·   gear that somebody could wear, and soulbound gear of others, is left out" % (better, count, " or ".join(enchanters)))
