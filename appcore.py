"""What the screens of one main window share. Nothing else may be put on `App`.

A screen reaches the others through one of the services below, so the name says
who does the work: `app.panel.open_item(...)`, `app.who.visible()`. Loaded data
is replaced as a whole by `read_data`. tests/test_app_services.py checks every
use against these declarations and keeps the list from growing.
"""
from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

import charread

if TYPE_CHECKING:
    from collections.abc import Callable
    from tkinter import BooleanVar, Menu, Tk
    from tkinter.ttk import Frame

    from artworkui import ArtworkLoader
    from auctions import Auctions
    from characterchoice import CharacterChoice
    from commands import Registry
    from detailspanel import DetailsPanel
    from heldgear import HeldGear
    from helppanel import HelpPanel
    from inventoryfacts import InventoryFacts
    from itemlinks import ItemLinks
    from shoppinglist import ShoppingList
    from itemrefresh import ItemRefresh
    from navigation import Navigation
    from networkui import Internet
    from routepanel import RoutePanel
    from referencedata import ReferenceData
    from saving import Saving
    from snapshot import Callbacks, Snapshot
    from tab_bags import BagsTab
    from tab_characters import CharactersTab
    from tab_dungeons import DungeonTab
    from tab_equipment import EquipmentTab
    from tab_legacy import LegacyTab
    from tab_market import MarketTab
    from tab_professions import ProfessionsTab
    from tab_reputation import ReputationTab
    from tab_zones import ZonesTab
    from whatsnew import WhatsNew
    from tablinks import TabLinks
    from tabfills import TabFills
    from tabchoice import TabChoice
    from tabnotes import TabNotes
    from widgets import MenuBar, Tooltip, UpdateBar
    from windowlayout import WindowLayout


class App:
    # The session: set once by altgui before anything is drawn.
    root: Tk
    callbacks: Callbacks
    settings: dict
    session: dict | None
    scope: object
    sv_dir: str
    folders: list
    combined: bool
    show_account: bool
    game_addons: str | None
    inventory: InventoryFacts
    auctions: Auctions
    reference: ReferenceData

    # The window.
    who: CharacterChoice
    saving: Saving
    layout: WindowLayout
    commands: Registry
    internet: Internet
    downloads: ArtworkLoader
    fills: TabFills
    navigation: Navigation
    links: TabLinks
    item_links: ItemLinks
    shopping: ShoppingList
    item_refresh: ItemRefresh
    help: HelpPanel
    tab_notes: TabNotes
    tab_choice: TabChoice
    tooltip: Tooltip
    update_bar: UpdateBar
    toolbar: Frame
    menubar: MenuBar
    data_menu: Menu
    view_menu: Menu
    autorefresh_var: BooleanVar
    say: Callable           # one short line at the bottom
    reload: Callable
    apply: Callable         # show data that was read or changed
    toggle_autorefresh: Callable
    on_close: Callable
    local_names: Callable
    open_setup_check: Callable
    welcome: Callable

    # The details panel, the routes shown in it, and the tabs.
    panel: DetailsPanel
    routes: RoutePanel
    characters_tab: CharactersTab
    gear_tab: EquipmentTab
    held: HeldGear
    whats_new: WhatsNew
    zones_tab: ZonesTab
    dungeons_tab: DungeonTab
    professions_tab: ProfessionsTab
    reputation_tab: ReputationTab
    bags_tab: BagsTab
    market_tab: MarketTab
    legacy_tab: LegacyTab

    # Loaded data: every name `prepare` returns.
    snapshot: Snapshot
    loaded: dict
    characters: list
    by_name: dict
    order: list
    equipment: dict
    prof_names: list
    prof_rows: dict
    prof_from_skillet: object
    recipes: dict
    catalog: dict
    items: list
    item_names: dict
    skills: dict
    bags: dict
    quest_logs: dict
    quest_progress: dict
    quest_spots: dict
    mail: dict
    mail_gone: dict
    vendor_ids: dict
    vendor_prices: dict
    vendor_seen: dict
    factions: object
    reps: object
    faction_groups: object
    positions: dict
    taxi: dict
    journeys: dict
    legacy_state: dict
    trainer_data: object

    def __init__(self, snapshot):
        self.snapshot = snapshot

    @staticmethod
    def prepare(data):
        """Resolve every binding before invalidating the visible generation."""
        rows = data["characters"]
        shared = charread.shared_first_names(row["name"] for row in rows)
        names = {row.get("display") or charread.label(row["name"], shared): row for row in rows}
        if not names or len(names) != len(rows):
            raise ValueError("Empty or ambiguous character roster")
        order = sorted(names, key=lambda who: (-names[who]["level"], who.lower()))
        required = ("characters", "equipment", "prof_names", "prof_rows", "prof_from_skillet",
                    "recipes", "catalog", "items", "skills", "bags", "quest_logs", "mail")
        fields = {key: data[key] for key in required}
        for key in ("vendor_seen", "quest_progress", "quest_spots", "positions", "taxi", "journeys", "mail_gone"):
            fields[key] = data.get(key) or {}
        fields["vendor_ids"], fields["vendor_prices"] = data["vendor"]
        fields["factions"], fields["reps"], fields["faction_groups"] = data["reputation"]
        fields.update(loaded=data, by_name=names, order=order, legacy_state=data.get("legacy") or {},
                      item_names=dict(data["item_names"]))
        return fields

    def read_data(self, prepared=None):
        """Install the validated bindings together, without yielding to Tk."""
        fields = prepared if prepared is not None else self.prepare(self.snapshot.data)
        charread.set_roster(row["name"] for row in fields["characters"])
        self.__dict__.update(fields)

    def publish(self, prepared):
        # Snapshot.publish advances the epoch before running invalidations.
        # Even if a reset raises, never leave bindings on the previous epoch.
        try:
            self.snapshot.publish(prepared["loaded"])
        finally:
            self.read_data(prepared)

    def tab(self, notebook, page, fill, *, ahead=True, aliases=(), select=None):
        """Preserve Ctrl+1 through Ctrl+9 in the notebook's display order. For `ahead`, see tabfills."""
        self.fills.add(page, fill, ahead=ahead)
        label = notebook.tab(page, "text")
        index = notebook.index(page)
        self.commands.add("tab:" + label, label, select or partial(notebook.select, page), aliases=aliases,
                          shortcut="Ctrl+%d" % (index + 1) if index < 9 else "",
                          keys=("<Control-Key-%d>" % (index + 1),) if index < 9 else ())
