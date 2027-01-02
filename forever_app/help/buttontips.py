"""What each button does, shown when the mouse is over it. Words only, apart from the lookup.

One place holds them all, so a button made anywhere gets its tooltip from its label.
tests/test_button_tips.py fails for a button that has none. A label that means different
things in different places has an entry in PLACES, by the class of a frame around it or
the title of its window.
"""
import re
import tkinter as tk

WIDTH = 420         # pixels at text size 9
CLASSES = "TButton", "TMenubutton", "Radiobutton"

# Labels are written as label() leaves them: no arrows or dots at the ends, and # for a number.
TIPS = {
    # The top of the window
    "? Help": "What this page is for and what you can do here (F1).",
    "Refresh (F5)": "Read the game's saved files again, and what other addons know. The game saves on /reload and at logout.",
    "New data: Refresh (F5)": "The game has saved something new. Click to show it.",
    "Back to": "Return to the page you came from (Alt+Left).",
    "Errands": "One trip for everything this character has to train, sell or put in the bank.",
    "Bigger bags": "How many slots better bags would give each character, and the cheapest way to get them.",
    "What's new": "The change notes since the version you had.",
    "Copy the whole list": "Every row with its headings, ready to paste into a spreadsheet.",
    "Shopping list": "What you want to buy, with a line to paste into Auctionator.",
    "Make room": "What this character could sell, send or put in the bank, with the reasons. Nothing is changed.",
    "Fold the list": "Leave only the suggestion, and give the characters the room.",
    "Show the list": "Show what there is to do for every character.",
    "Hide this tab": "Take it out of the row of tabs. View > Tabs brings it back, and links and the search still open it.",
    "Save for everybody": "Save the file in Downloads. Others may pass it on, and it may come with the program.",
    "Save for one person": "Save the file in Downloads, only for whoever you send it to.",
    "See everything": "Read the whole file before you send it.",
    "Import a file": "Bring in the recordings that another player sent you. It shows what is new first.",
    "×": "Clear what you typed (Escape).",
    "Hidden (#)": "What you hid from the to-do list. Choose a line to bring it back.",
    "Retry save": "Try again to save the changes that couldn't be written.",
    "Discard and close": "Close the program without the changes that couldn't be saved.",
    "Install addon": "Copy the companion addon into the game's AddOns folder. Type /reload in game to start it.",
    "Update addon": "Replace the companion addon with the newer one. Type /reload in game to start it.",
    "Not now": "Hide this notice until the program is next opened.",
    "Retry": "Try that again.",
    "Update now": "Download the new version, check it and install it. The program closes and opens again.",
    "Open the download page": "Open the new version's page in your browser.",
    "Open download page": "Open the download page in your browser.",
    "Get": "Open the addon's download page in your browser.",
    "Skip this version": "Don't mention this version again. Help > Check for updates still offers it.",
    "Check again": "Look for it again, after you have installed it.",
    # Zones
    "Zone map": "The map of the zone selected in the list below.",
    "World map": "The continents, with each zone's quest levels. Click a zone to open its map.",
    "Inn map": "Where this inn is, on its zone's map.",
    "What next?": "A plan for the time you have, for any character. "
                  "It goes by the quest log, what they can take now, travel and XP per hour.",
    "More": "The quest log, saved journeys, a levelling route, checking upgrades again, and how hard the quests listed may be.",
    "Story and camps": "The selected zone's quest chains, and the places where several quests start close together.",
    # Maps
    "Enlarge map": "Open this map larger, to see more of it.",
    "Shrink map": "Put the map back to its normal size.",
    "Layers": "Choose what the map shows, such as routes, flight points and gathering spots.",
    "Hazards": "Show or hide the areas you want walking routes to avoid, and draw new ones.",
    "Fit": "Show the whole map.",
    "Fit to route": "Zoom to the part of the map the route crosses.",
    "Back": "Close this and go back (Escape).",
    "Add waypoint": "Then click the map, to make the walk pass through that place.",
    "Remove waypoint": "Take the selected waypoint out of the walk.",
    "Reset journey": "Drop your changes and go back to the suggested walk.",
    "Save journey": "Keep this walk under a name.",
    "Draw area": "Click the corners of an area that routes should avoid.",
    "Draw circle": "Mark a round area that routes should avoid.",
    "Draw barrier": "Draw a line that routes shouldn't cross.",
    # Dungeons and Raids
    "Entrance map": "Where the entrance is, with directions for the selected character.",
    "Import notes + route": "Bring in a file of notes and routes that someone sent you. You see it before anything is added.",
    "Export notes + route": "Save these notes and the route as a file, to send to someone.",
    "Edit on the Map page": "Go to the Map page, where the route can be changed.",
    "New route": "Start a route of your own for this map, under a name you choose.",
    "Import route": "Bring in a route from a file.",
    "Export route": "Save this route as a file, to send to someone.",
    "Copy to my routes": "Make your own copy of the suggested route, which you can change.",
    "Clear this floor": "Remove every stop you drew on this floor. It asks first.",
    "Use a picture": "Use a picture from your computer as the map of this place.",
    "Change picture": "Use another picture from your computer as the map of this place.",
    "Remove picture": "Stop using your own picture, and go back to the usual map.",
    "Run notes": "Read the notes for the whole run: the way through, and the trash.",
    "Add run notes": "Write notes for the whole run: the way through, and the trash.",
    "Map & bosses": "Show the map with the notes for each boss.",
    "Edit notes": "Change these notes.",
    "Copy to a new set": "The Default notes can't be changed. This makes a copy that can.",
    "Edit source": "Change the credit for whoever wrote these notes.",
    "Add source": "Credit whoever wrote these notes, with a link if there is one.",
    "Save source": "Keep this credit with the notes.",
    "Create set": "Start an empty set of notes under this name.",
    "Rename": "Give this set of notes the new name.",
    "Delete set": "Delete this set of notes. This can't be undone.",
    "Export": "Write the file.",
    "Export notes only": "Leave the route out of the file, and save the notes.",
    "Preview": "See what is in the file before anything is added.",
    "Browse": "Find the file, or the folder for it.",
    "Confirm overwrite": "Replace the file that is already there.",
    "Edit card": "Change this boss's notes and assignments.",
    "Add slot": "Add a job for someone in the group, such as an interrupt or a tank swap.",
    "Edit": "Change this job.",
    "Save slot": "Keep this job and who does it.",
    "Confirm removal": "Remove it. Click elsewhere to keep it.",
    "Author & source": "Credit whoever wrote these notes.",
    "Copy line # of #": "Copy one line at a time to paste into chat. Each click moves to the next line.",
    "Copy line": "There are no lines to copy yet.",
    "Select All": "Select all of the text.",
    "B": "Bold (Ctrl+B).",
    "I": "Italic (Ctrl+I).",
    "U": "Underline (Ctrl+U).",
    "Heading": "Make this line a heading.",
    "Small": "Make the selected text smaller.",
    "Link": "Turn the selected text into a link.",
    # Equipment
    "Find upgrades": "Search quest rewards and dungeon drops for gear better than what they wear.",
    "Back to defaults": "Put this role's weights back to how they came.",
    "Apply preferences": "Keep these choices and score the gear again.",
    "Only": "Show only the sets this character's class can use.",
    "All classes": "Show the sets for every class.",
    # Professions, Bags, Items, Legacy
    "Show plan": "What to craft to raise this profession, with the materials and what they cost.",
    "Fetch # icon": "Download the picture this item is missing, from Wowhead.",
    "Fetch # icons": "Download the pictures these items are missing, from Wowhead.",
    "Fetch icons": "Download the pictures these items are missing, from Wowhead.",
    "Auctionator help": "How to scan the auction house, so that prices show up here.",
    "Quickest points next": "The open challenges closest to done. Click to open or close the list.",
    # Quest notes
    "Full journey planner": "All of this quest's remaining stops in order. You can reorder them or leave some out.",
    "Use recommended order": "Go back to the suggested order of stops.",
    "Add spot": "Mark a place on the map for this quest.",
    "Add note": "Write your own note for this quest.",
    "Edit note": "Change your note for this quest.",
    "Save note": "Keep this note.",
    "Edit spot": "Change the selected place.",
    "Keep spot": "Add this place to the note. Save note keeps it for good.",
    "Cancel spot": "Leave this place as it was.",
    "Use last recorded position": "Fill in where this character was when the game last saved.",
    "Use": "Add this place to your own note.",
    "Confirm": "Delete it. This can't be undone.",
    "Save and copy": "Save the ticked notes as a file and copy them, ready to send.",
    "Stop updating it": "Leave the file as it is now. This program won't write it again.",
    "Open GitHub issue": "Open the page in your browser where you can send these notes in.",
    "Choose files": "Pick the files to look through.",
    "Choose folder": "Pick the folder to look in.",
    "Accept entry": "Replace the shared record with the proposed one.",
    "Add spots": "Add the proposed places and keep the shared text.",
    "Save working copy": "Save what you have accepted as a new file.",
    # Journeys, walks and flights
    "Save name and notes": "Keep the name and notes typed here.",
    "Open": "Show this journey on its map.",
    "Duplicate": "Make a copy, to change without losing this one.",
    "Turn off": "Keep it, but leave it out of directions.",
    "Turn on": "Use it in directions again.",
    "Quest": "Open the quest this journey is for.",
    "Share": "Save journeys and hazards as a file for other players.",
    "Copy text": "Copy what is ticked as text, ready to paste into Discord.",
    "Copy part # of #": "Copy the next part. Each one is a message of its own.",
    "Paste": "Read the text that you copied from Discord. Nothing is kept yet.",
    "All or none": "Tick everything in the list, or nothing.",
    "Recorded walks": "Walks the companion addon recorded in game, to check and keep.",
    "Update": "Save the changes to the journey you opened.",
    "Save as new": "Keep the journey you opened, and save this as another one.",
    "Save file": "Save this as a file.",
    "Choose file": "Pick a file that another player sent you.",
    "Change what to do": "Switch between the choices for the selected row, such as adding it or leaving it out.",
    "Import #": "Add the chosen journeys and hazards to yours.",
    "Undo import": "Take out what the last import added.",
    "Add paths only": "Use the ticked new paths in directions, without saving the walk as a journey.",
    "Both ways": "Let directions use this path in both directions.",
    "One way": "Let directions use this path only in the direction it was walked.",
    "Use or keep": "Switch the selected flight between your measured time and the time used now.",
    "Undo last save": "Put the flight times back to how they were before the last save.",
    # Help and Settings
    "More about this tab": "Show the longer description of this tab.",
    "Less about this tab": "Hide the longer description.",
    "What's this?": "Then click any button, column or symbol to see what it is (Shift+F1).",
    "Got it": "Close this line for good. View > Settings brings it back.",
    "Show the line about each tab again": "Bring back the lines you closed at the top of the tabs.",
    "Open Setup check": "See which addons and files were found, and what each one adds.",
    "Clear all": "Clear every choice on this page.",
    "Copy it and open the form": "Copy this report, and open the form in your browser to paste it into.",
    "Open the form without it": "Open the form with only your version and the newest error. What you copied last stays on the clipboard.",
    "Clear old versions": "Delete map pictures left from older versions of the game or other languages.",
    # The same everywhere
    "Save": "Keep your changes.",
    "Done": "Finish editing. Your changes are already saved.",
    "Apply": "Use these choices.",
    "Cancel": "Go back without changing anything.",
    "Close": "Close this.",
    "Copy": "Copy the text, ready to paste.",
    "Delete": "Delete this. It asks first.",
    "Remove": "Take this out.",
    "Undo": "Take back your last change.",
    "Reverse": "Turn it round to go the other way.",
    "Import": "Add what is in the file.",
}

PLACES = {
    ("ToolBar", "Share"): "Save one file with what was recorded while you played, to send to a friend. Or import theirs.",
    ("Import recordings", "Import"): "Keep everything that is new in the file.",
    ("StrategyBar", "Copy"): "Make the copy under this name.",
    ("UpgradeOptions", "More"): "A second role, how many levels ahead to look, gear sets, preferences and stat weights.",
    ("StrategyBar", "Apply"): "Take the parts you chose and keep the rest of yours.",
    ("StrategyBar", "Compare"): "See their notes beside yours, and choose boss by boss.",
    ("BossCard", "Remove"): "Remove this job. It asks once more.",
    ("BossCard", "Apply"): "Keep this credit with the notes.",
    ("HazardPanel", "Delete"): "Delete this hazard. Routes can cross here again.",
    ("HazardPanel", "Save"): "Keep this hazard. Routes follow it from now on.",
    ("HazardPanel", "Reverse"): "Let routes cross the barrier the other way instead.",
    ("Saved journeys", "Reverse"): "Make a journey that goes the other way.",
    ("Saved journeys", "Import"): "Bring in journeys and hazards from another player's file.",
    ("Settings", "Clear all"): "Delete every saved game map picture. They are made again when next needed.",
    ("Flight times", "Save"): "Use the times you chose in directions.",
    ("Flight times", "Share"): "Send your own flight times to other players, as text for Discord or as a file.",
    ("Flight times", "Import"): "Bring in the flight times that another player sent you, as text or as a file.",
    ("Flight times", "Remove"): "Take the selected flights of other players out.",
    ("Share flight times", "Save file"): "Save what is ticked as a file, to drop into a chat.",
    ("Import flight times", "Import"): "Keep the ticked flight times.",
    ("Quest times", "Share"): "Send your own quest times to other players, as text for Discord or as a file.",
    ("Quest times", "Import"): "Bring in the quest times that another player sent you, as text or as a file.",
    ("Quest times", "Remove"): "Take the selected player, or the selected quests, out again.",
    ("Share quest times", "Save file"): "Save what is ticked as a file, to drop into a chat.",
    ("Import quest times", "Import"): "Keep the ticked quest times.",
    ("Save as a web page", "Save"): "Choose where the file goes. It opens once it is written.",
}


def label(text):
    """A button's words without arrows, dots or numbers, so that "Fetch 12 icons" has one entry."""
    text = " ".join(re.sub(r"[‹▸▾…]|\.\.\.| \(\d+ on\)$", " ", str(text)).split())
    for start in ("Back to ", "Only ", "Get "):
        if text.startswith(start) and text not in TIPS:
            return start.strip()
    return re.sub(r"\d+", "#", text) if text not in TIPS else text


def around(widget):
    """The names a button can be known by: the frames around it, then its window's title."""
    names = []
    while widget is not None:
        names.append(type(widget).__name__)
        if isinstance(widget, (tk.Tk, tk.Toplevel)):
            return names + [widget.title().partition("  ·  ")[0]]          # without the program's name (child_window)
        widget = widget.master
    return names


def lines(widget):
    """[the button's label, what it does], or nothing for one that isn't listed."""
    name = label(widget.cget("text"))
    words = next((PLACES[place, name] for place in around(widget) if (place, name) in PLACES), TIPS.get(name))
    on = getattr(widget, "now", ())         # of a "More" button
    return [" ".join(str(widget.cget("text")).split()), words, *(["Now: %s." % ", ".join(on)] if on else ())] if words else []


def bind(root, tooltip):
    """Give every button in the program its tooltip, those not made yet included."""
    def enter(event):
        widget = event.widget
        if tooltip.controls and isinstance(widget, tk.Misc) and str(widget) not in tooltip.own:
            tooltip.show(event, lines(widget), wrap=WIDTH)

    for kind in CLASSES:
        root.bind_class(kind, "<Enter>", enter, add="+")
        for leaving in ("<Leave>", "<ButtonPress-1>", "<Destroy>"):
            root.bind_class(kind, leaving, tooltip.hide, add="+")
