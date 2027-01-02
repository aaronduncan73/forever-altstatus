# Forever Alt Status

See all your WoW Forever characters in one window, without logging in: levels, rested XP, gold, gear, professions,
reputations, bags, bank and mail. One to-do list covers them all, and says who to log in on next. It also plans where to
quest, finds better gear, and shows what you can craft or sell at a profit.

It's a free program for Windows and Mac. It reads what its own small addon saves when a character logs out, so the game
doesn't have to be running, and you need no other addon. The program never changes your characters, asks for no password,
and uploads nothing.

**[Download for Windows](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-Setup.exe)** ·
**[Download for Mac](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-Mac.dmg)** ·
[Getting started](#getting-started)

Curious first? **Look around first**, in its first window, opens the whole program with made-up characters.

Already have it? [What's new](CHANGELOG.md) · [Updating and backing up](#updating-and-backing-up) ·
[If something is wrong](#if-something-is-wrong)

![Characters tab: a table of all characters with level, class, rested XP, gold, where they are parked and what needs doing. Below it is one to-do list for all of them, such as quests to hand in, a trainer two minutes away and better gear waiting in a bank. It says to log in on Elsa next.](docs/characters.png)

**What next?** plans a route for the time you have: which quests, in which order, how to get there and what is still
missing. **Equipment** lists better gear, who drops it and how often.

<p>
<a href="docs/tabs.md#zones"><img src="docs/cut-route.png" width="400" alt="What next? for a level 14 rogue: a route of 12 stops. The first, in Westfall, has 7 quests and takes about 26 minutes. It gives 5,085 XP there, 1,250 XP for a quest that is handed in at the next stop, and about 5,510 XP from kills. Each quest says how far it is, and one says that another character has what is missing."></a>
<a href="docs/tabs.md#equipment"><img src="docs/cut-upgrades.png" width="400" alt="Equipment: upgrades for the same rogue. The best is Cruel Barb, which Edwin VanCleef in The Deadmines drops 21% of the time. Below are the places to go. Hall of Thanes comes first, with 4 upgrades to wear today."></a>
</p>

**Dungeons** and **Raids** have maps with a route, and strategies that you can make your own. **Bags & Mail** shows what
everyone carries, and **Make room** says what to sell, send or put in the bank.

<p>
<a href="docs/dungeons.md"><img src="docs/cut-dungeon.png" width="400" alt="Dungeons: a map of Shadowfang Keep, with a line from the entrance past the numbered bosses to the stairs."></a>
<a href="docs/tabs.md#bags--mail"><img src="docs/cut-bags.png" width="400" alt="Bags &amp; Mail: a row for each character with the size of every bag, free slots, free bank slots, letters waiting and what it is all worth."></a>
</p>

[More pictures, and all that each tab can do](docs/tabs.md). The characters in the pictures are made up.

## Download for Windows

[Download the installer](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-Setup.exe)
and run it. It installs just for you, so it needs no administrator rights.

Windows may say that it "protected your PC", because the program isn't signed. Click **More info**, then **Run anyway**.

Prefer no installer? Unzip the
[portable version](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-portable.zip)
anywhere you like, keep its files together, and run **Forever Alt Status.exe**.

All the files are on the [releases page](https://github.com/aaronduncan73/forever-altstatus/releases/latest) too. The
"Source code" ones there are for developers.

## Download for Mac

[Download the disk image](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-Mac.dmg),
for Apple silicon and Intel. Open it, and drag **Forever Alt Status** to **Applications**.

The program isn't registered with Apple, so your Mac may refuse to open it the first time. Choose **Done**, not **Move
to Trash**. Then open **System Settings > Privacy & Security**, scroll down and choose **Open Anyway**.
[More about the Mac version](README-mac.md).

## Getting started

1. Open **Forever Alt Status**. It finds the game by itself, or asks for your World of Warcraft folder.
2. Click **Add the addon**. It puts the program's own addon into the game. If the game is open, type `/reload` there.
3. Log each of your characters in and out once. The game saves at logout, and a moment later the program shows the
   character. While you're there, open each profession window, the bank, a mailbox, and a flight master's map on each
   continent.

If you use Altoholic or Alts Forever already, the characters they have seen show at once. Click **Install addon** in the
line at the top then, for finished quests, recipes and more.

## Addons

You only need the first one, and it comes with the program. The others each add something, and you can add them at any
time. **Help > Setup check** says which ones are missing, and what each is for.

| Addon | What it adds |
|:---|:---|
| **Forever Alt Status** | **The one you need**, also called the companion addon. It notes everything about your characters: levels, gold, gear, bags, bank, mail, quests, professions, reputations and more. It also records where your play goes: time, XP, gold, and how long each quest took. Type `/fas` for your [to-do list in the game](docs/addons.md#your-to-do-list-in-the-game). |
| [**Auctionator**](https://www.curseforge.com/wow/addons/auctionator) | Auction house prices, for **Market**, for what your things are worth, and for gear that is for sale. Do a full scan at the auction house, then log out. |
| [**Questie**](https://www.curseforge.com/wow/addons/questie) | More about each quest, and how long your quests took before the program's own addon began to time them. |
| [**Dungeon Journal**](https://www.curseforge.com/wow/addons/dungeonjournal) | More for **Dungeons** and **Raids**: what each boss does, more detailed maps, and the walking paths to entrances. |
| [**AtlasLoot Forever**](https://www.curseforge.com/wow/addons/atlasloot-forever) | What drops in dungeons and raids. The program has a list of its own, and reads this one when it is there, as it may be newer. |
| [**Altoholic**](https://www.curseforge.com/wow/addons/altoholic/files/all) | Characters that only Altoholic has seen show as well. |

[More about the addons](docs/addons.md) says what each one is used for, names a few more, and has the steps for
[installing the program's own addon by hand](docs/addons.md#installing-the-forever-alt-status-addon).

## What each tab is for

Choose a character at the top of the window. Most tabs follow your choice. **Items**, **Market** and **Legacy** show
everyone.

| Tab | What it's for |
|:---|:---|
| [Characters](docs/tabs.md#characters) | Everyone's level, rested XP and gold, and where the time, XP and gold of each one's **last session** went. The **to-do list** has quests to hand in, the next quests to do, training, mail that runs out, and what one character can send another. |
| [Equipment](docs/tabs.md#equipment) | What a character wears, and upgrades from quests, dungeons, crafting and the auction house. |
| [Zones](docs/tabs.md#zones) | Where to quest next, and **What next?** for a route of quest stops. Both count the XP and the time of the kills, and they learn from how long quests took you. |
| [Dungeons and Raids](docs/dungeons.md) | Bosses, loot, quests, and maps with routes. Strategies that you can make your own, what to bring, and whether a dungeon beats questing. |
| [Professions](docs/tabs.md#professions) | Everyone's professions and recipes, and the cheapest way to level one. |
| [Reputation & skills](docs/tabs.md#reputation--skills) | Standing with each faction, what it unlocks, and weapon skills. |
| [Bags & Mail](docs/tabs.md#bags--mail) | What a character holds, and which mail runs out soon. **Make room** says what to sell, bank or send when the bags fill up. |
| [Items](docs/tabs.md#items) | Every item on every character in one list, with what it is worth. |
| [Market](docs/tabs.md#market) | What to craft, sell or buy, from your auction house scans. |
| [Legacy](docs/tabs.md#legacy) | The account's Legacy challenges, and which give points soonest. |

On every tab:

- **F1** or **? Help** explains the page you're on, and lists the keys. **What's this?** (Shift+F1) explains any button,
  column or symbol you click.
- **Ctrl+K** searches everything as you type: items, quests, people, zones, characters, features and help.
- The window refreshes by itself when the game saves, at logout or `/reload`. **F5** does it now.
- **View > Settings...** has most settings in one window. **Ctrl+plus** and **Ctrl+minus** change the text size.
- **Share…** saves one file with what you recorded: how long quests and flights take, what kills give and where things drop.
  Send it to a friend, or import theirs. [What is in it, and what never is](docs/tabs.md#sharing-what-you-recorded).
- Right-click a tab that you never use to hide it. **View > Tabs** brings it back.

On a Mac, use Cmd for Ctrl.

More: [your to-do list in the game](docs/addons.md#your-to-do-list-in-the-game),
[your characters on your phone](docs/tabs.md#on-your-phone-or-for-a-friend),
[quest times to swap with friends on Discord](docs/tabs.md#zones), [maps and journeys](docs/maps.md), and
[your characters in a spreadsheet or a script](docs/command-line.md).

## Updating and backing up

When a new version is out, a line at the top of the window offers it. **Offer new versions**, under **View > Settings**,
says how often: each one, one a week at most, or only when you ask. Your settings and notes stay.

- **Installed on Windows, or in Applications on a Mac:** click **Update now**.
- **Portable version:** click **Open the download page**, close the program, and unzip the new version over the old
  folder.
- **Its addon:** click **Update addon** when the line offers it, then type `/reload` in the game.
- **Another computer, or another copy:** use **Data > Bring settings from another copy...** and choose the other copy's
  folder. [What else to bring](docs/internet-and-files.md#a-new-computer-or-a-second-one).

To back up your settings and notes, close the program and copy their folder:

- **Windows:** `%LOCALAPPDATA%\Programs\Forever Alt Status`
- **Mac:** `~/Library/Application Support/Forever Alt Status`
- **Portable version:** the folder that you unzipped it into

## Internet and privacy

The program uploads nothing. **Share…** only saves a file, and you decide who gets it. It downloads item names, icons, item stats, shared quest notes and character pictures when
it needs them. It asks for items by their number, and for pictures by your characters' names, from Blizzard's public
armory.

**Data > Work offline** stops every download. The program works without them, but finds upgrades only once it has the
item stats. [Which sites, when, and how to turn each one off](docs/internet-and-files.md#internet).

**Help > What it reads and changes** says all of this in the program, with the folders on your own computer. In the game's
folder it only writes its own addon and your to-do list.

## If something is wrong

- **It can't find the game or your characters:** click **Choose folder…** in the first window, and pick your World of
  Warcraft folder, the one with `_forever_` in it. After that, **Data > Choose WoW folder...** picks another.
  [Where it looks for your characters](docs/internet-and-files.md#where-it-looks-for-your-saved-data).
- **A character is missing:** log it in and out once, with **Forever Alt Status** ticked under **AddOns** on the character
  screen. For a second WoW account, choose **Data > Account > Combined (all accounts)**.
- **It offers quests you have done:** use **Data > Install companion addon**, then log that character in and out.
- **Auction prices are missing or old:** do a full scan with Auctionator, then log out or type `/reload`.
- **A tab is empty:** it says what fills it, and what to do in the game.
- **Something isn't recorded:** **Help > Setup check** lists what went wrong in the program's addon, and copies it for a report.
- **Two buttons on the Windows taskbar, or a blank one:** unpin the old one, open the program from the Start menu, and
  pin that.
- **Anything else:** use **Help > Report a problem...** to make a report without your account and character names, and to
  open the form for it. You need a free GitHub account.
  [Ideas](https://github.com/aaronduncan73/forever-altstatus/issues/new/choose) are welcome too.

## Uninstalling

- **Windows:** uninstall **Forever Alt Status** under **Settings > Apps > Installed apps**.
- **Mac:** move the program to the Trash.
- **Portable version:** delete its folder. Your settings and notes are in it.
- **Its addon:** in your World of Warcraft folder, open `_forever_\Interface\AddOns` and delete `ForeverAltStatus` and
  `ForeverAltStatus_List`. What it recorded is in
  `_forever_\WTF\Account\<your account>\SavedVariables\ForeverAltStatus.lua`.

On Windows and a Mac, your settings and notes stay until you delete [their folder](#updating-and-backing-up).

## Running from source

The source needs **Python 3.12**. [How to set it up](docs/source.md). To change the code, start with
[Working on Forever Alt Status](CONTRIBUTING.md).

## Licence

MIT: use, change and share it freely. See [LICENSE](LICENSE). The bundled map, quest, dungeon and travel data comes from
other projects under their own licences, some of them the GPL. [Licences and credits](docs/credits.md) names each one.
