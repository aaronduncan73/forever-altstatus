# What's new

## 1.101.0

Profession plans use up the materials you already have first.

The companion addon stays at version 1.26.0. If you skipped the last release, the program offers **Update addon** when it starts.

Nobody has followed one of the new profession plans in the game yet, and the addon's corrections in 1.26.0 for dungeon runs haven't been
tried in the game either, so please say if something looks wrong.

- **Profession plans can start with recipes you know and materials you already have.** An orange or yellow craft can
  shorten the guide without increasing shortages, transfers or the estimated cost where prices are known. Your chosen crafts come first.

## 1.100.0

The program says when an important class quest is open, and What next? picks up nearby quests before it leaves town.

Update the companion addon to version 1.26.0. The program offers **Update addon** when it starts.

The addon's corrections were tried with the recordings of real dungeon runs, but not in the game yet. Nobody has followed the class
quest lines or the new routes in the game yet either, so please say if something looks wrong.

- **The to-do list says when a class quest that unlocks something is open.** That is poisons for a rogue, a hunter's pet, a warrior's
  stances, a shaman's totems, a druid's Bear and Cat Form, a warlock's demons, a paladin's Redemption, the first spell of a priest's
  race, and the mounts at level 40. The line names the next step, who has it and how far that is. Click it for why it matters, what to
  have with you, every step and the way there. It goes when the spell is learned or the quest is done, or when you hide it.
- **Next levels names the class quests that come up, and what to have ready,** such as Lockpicking 80 for Poisons. Smaller ones, such as
  Aquatic Form or a Whirlwind weapon, are there too, without a line in the to-do list.
- **What next? can start with a class quest.** They give little XP and belong to no zone, so it left them out without saying so, even when
  you chose to follow one. Now it names the one that is open, and **Put it first** starts the route with it.
- **Spells to train leads to the quest for Poisons** wherever a spell needs it.
- **What next? picks up nearby quests before it leaves town.** It used to plan a quest that you don't have yet as one trip of its own, so it
  could send you out past a giver and back again. Now a stop can say **Pick up**, with the stop where you do that quest.
- **Picking up a quest no longer makes the route worse.** What next? could drop a good route on the way, because its XP only counts at the
  hand-in. Now it also tries changes to the finished route, one at a time, and keeps each one that gives more XP an hour.
- **Dungeon runs count a few more kills, and know which XP was rested.** Some kills give XP without the game saying that they were your
  party's, and it never says how much was the rested bonus. XP for discovering a dungeon is no longer part of the run.
- **The addon records a rogue's Lockpicking skill.** The program doesn't use it yet.

## 1.99.1

Corrections to how dungeon runs are recorded, from the first real run with the companion addon.

Update the companion addon to version 1.25.0. The program offers **Update addon** when it starts.

These corrections were tried with the recording of that run, but not in the game yet, so please say if something looks wrong. Runs that
were saved before keep their time and XP, but not the kills and bosses that they missed.

- **Dungeon runs now have their kills, kill XP and bosses.** Inside a dungeon the game hides from addons which creature died, so a run
  had only its time and its XP. Kills are counted without the creature's level, and bosses by their loot and the fights you won.
- **A dungeon run is no longer saved twice,** with a second-long one before it.

## 1.99.0

One button shares what you recorded with a friend, and the plans say more about trainers and a full quest log.

Update the companion addon to version 1.24.0. The program offers **Update addon** when it starts.

Dungeon recording and the addon's new options page have only been tried outside the game so far, so please say if something looks wrong.
The same goes for abandoning the quests that What next? names, and for the trainers that profession plans name.

- **Share… at the top of the window saves everything useful in one file.** It holds how long your quests and flights took, and your time,
  XP, kills, drops and loot by place. Click **Save for everybody** or **Save for one person**, and the file is in Downloads, ready to
  drop into Discord. Names of characters, guilds and accounts, your gear, bags, bank, mail and gold, and the day and hour stay out, and
  **See everything** shows the whole file first.
- **Import a file…, in the same window, brings in everything that a friend sent.** Their quest times count in What next? and Zones, and
  their flight times where there was only an estimate. Your own always come first. Their kills, drops and loot are kept for advice
  that is still to come.
- **The version is in the title bar,** so you can always see which one you have. **Help > About** also has the companion addon's.
- **Profession plans show the way to each lesson.** Under every recipe to learn and every rank to train, the plan names the nearest
  trainer who teaches it, with the place, the time and the main parts of the trip. **Directions** opens every step there.
  When one visit is enough for several lessons, the plan says so. It also says when a trainer will only teach it at a higher skill.
- **What next? says which quests to abandon when your quest log is nearly full.** With room for fewer than five more, it names the ones
  that lose you least, each with its reason: nobody has the goods it asks for, it's far from the route, or it's too hard for now. When
  a better route needs the room, it also says which quests you could take instead and how much more XP an hour that gives. It never names a
  quest that is on the route, ready to hand in, started from an item or needed for a profession rank, nor one you have worked on unless
  little is left to gain or it failed. The same list is under the character's quest log, as **Could be dropped**.
- **What next? no longer tells you to pick up a quest when your log has no room for it.** The next step of a chain then says "No room for it".
- **Setup check clears old addon errors after an update.** It shows the last date and count for each problem
  seen in the current version. If the problem persists, it appears again.
- **The companion now records dungeon runs.** It keeps time, XP, deaths, recognised bosses and party levels
  without player names. This prepares the comparison with questing for a later update.
- **The addon has its own page in the game's options.** Each part of what it records has a switch: where your play goes, bags,
  bank and mail, vendors and trainers, flights, places of quests, and mailboxes. Type `/fas options`, or right-click the addon in the
  menu beside the minimap. `/fas status` and Setup check name what is switched off.
- **`/fas help` lists what you can type**, and so does anything that the addon doesn't know.
- **The addon carries its licences and the address of this project**, for whoever finds it on its own.

## 1.98.1

Corrections to what the companion addon records, from a close look at the first evenings with it.

Update the companion addon to version 1.22.0. The program offers **Update addon** when it starts.

These corrections have only been tried outside the game so far. So have time away, creatures too low to give XP, and play in a group, so
please say if the numbers look wrong.

- **A short visit no longer replaces your last session.** Logging in for a moment used to push an evening's numbers off the page.
  The last session of at least five minutes stays now, with its date, and a line says when a shorter visit came after it.
- **Quest times are fairer.** When you took a new quest on the way, the travel before it was lost. It now goes to an older quest. Quests
  that you hand in at one stop share the way there, where the first one used to get all of it. Times that were saved before stay as
  they are.
- **Gold from the mailbox stays mail** when you take a step beside it. It could count as earned by play.
- **A session no longer stays "Unknown"** when the game is slow to name the zone after a login.
- **The addon's file stays smaller.** A character's recordings can take about a third of the room that they could before.

## 1.98.0

Your play now teaches the plan: the companion addon records where an evening goes.

Update the companion addon to version 1.21.0 to start recording. The program offers **Update addon** when it starts.

The recording is new. Time away, creatures too low to give XP, and play in a group have only been tried outside the game so far, so please
say if the numbers look wrong.

- **Last session shows where your time, XP and gold went.** Open a character and choose **Last session**, after a logout or `/reload`. It
  has the time spent fighting, travelling, standing, at services, flying and dead, the XP from quests and kills with the rested and group
  part, and the gold by where it came from, for each zone and level. A short visit replaces the session before it.
- **What next? learns how long quests really take you.** The addon times each quest from taking it to handing it in, also over several
  evenings, and leaves out breaks and flights. Only quests that it followed from the start count. Their times are used before Questie's,
  and sharing quest times with friends sends them too.
- **The addon also notes what you kill and loot,** with the time of some of the fights, for each part of a zone. The program doesn't use
  this yet: it is for plans by gold and by your own speed later.
- **The line above a stop says how you really get there.** "8 min by teleport to Duskwood" was the hearthstone to Lakeshire and a long walk.
  It now says "8 min by hearthstone to Lakeshire, then on foot". Astral Recall, a mage's teleport and an engineer's transporter are named
  too, and a walk is mentioned wherever it is at least half of the way. The to-do list and the dungeon advice say the same.
- **The window answers sooner while routes are planned.** On Windows it was about four times as slow as usual for as long as What next?
  or the to-do list worked out routes. Now it is two and a half times while you click without a pause, and the routes are ready
  about three times as soon as before. The routes stay the same.
- **Problems in the addon no longer stay hidden.** **Help > Setup check** lists what went wrong, with a link that copies a report, and
  `/fas status` says it in the game. An error stays on the list after it has been put right.
- **The addon does less work and keeps its file in check.** It looks at Legacy, recipes and spells less often, keeps the three cheapest
  vendors of an item, and has a limit for every list. The program says so when the file comes from a newer addon than it knows.

## 1.97.0

Better evenings from What next?, after a close look at a real one in Riverglades.

The companion addon is updated too, to version 1.20.0. The program offers **Update addon** when it starts.

- **What next? counts the walk inside a stop.** A stop shows one place, but its quests can be given all around it, and their work can be
  farther still. The way to everybody who gives a quest there wasn't counted, and the way to the work and back only by half. Now it is
  one round through all of them, so a scattered stop no longer looks quicker than it is, and a compact one is chosen more often.
- **What next? finds better places to start.** It could drop a good first stop too early, and send you north past a town full of quests
  only to come back for them later. Each likely start is now followed to the end of the evening.
- **What next? knows that the quest log holds 40.** A stop only has you take the quests there is room for by then, counting what you hand
  in on the way. When the log is nearly full the page says so, and names quests with little left to gain that you could drop.
- **What next? says where somebody is who isn't at the stop's own place,** such as "from Watcher Cornelius at 60,64". The same goes for
  hand-ins, and for the work of quests in your log.
- **Directions say where to cross the water into the next zone.** No road leads from Swamp of Sorrows to Riverglades: the one you are on
  turns off to Redridge Mountains. What next? now says "north-east to 74,3, north across the water to Riverglades, then north-east", and
  a quest's page and the maps name the place too. This uses the Dungeon Journal's map of the water.
- **Astral Recall counts as a second hearthstone.** It only has to save one minute, and What next? plans it again once it is ready, 15
  minutes further on. The hearthstone still has to save five minutes, so it comes second. The ways to a quest, a dungeon or a trainer
  go by the same rule.
- **After Done, the plan knows what you cast.** It doesn't count on your hearthstone for the next hour, or on Astral Recall for the next
  15 minutes, and the page says how long they still take.
- **Walks inside a zone go at your own speed.** The time between two stops in one zone left out Ghost Wolf, and took a mount for granted
  from level 40 on. A shaman's walks were shown up to 40% too long.
- **"Vendor" and "Sell on AH" are sections of their own** in Make room, each with its slots and its total. They used to be one, called
  Sell. Errands has a line for what goes to a vendor too, under **On the way**, as there is one in every town.
- **Make room keeps what a campfire takes.** It wanted to sell Flint and Tinder. That stays now, and so do up to 20 pieces of the wood
  that a character can light a fire with. A few tools that were missing from the list stay as well, such as the Gyromatic
  Micro-Adjustor and the Gnomish Army Knife.
- **Places inside Dalaran say so.** The city has no map of its own, so Errands, the training pages, What next? and the rest only named
  the zone. They now read "Dalaran, Alterac Mountains", and in Errands the city is a stop of its own. The search box finds who is there:
  try "alchemist dalaran".
- **The companion addon notes where a mailbox stands when you open it** (version 1.20.0). Errands then knows it for all your characters
  of that side, also when Questie doesn't have it or isn't installed. `/fas status` says how many there are.
- **Errands and the nearest trainers no longer count on a hearthstone that isn't worth its cooldown.** Errands could say 1 minute of
  travel for a walk of 5, and a trainer farther away could come first.

## 1.96.0

What one character has no use for, another can use:

- **Make room sends what a character has outgrown to one who can use it now.** Food, potions, scrolls and the like that were too weak
  for a character were always offered for sale. Now they go to a character at the right level, whose class and professions can use
  them, if they are worth the postage. When they would sell at the auction house, the line says for how much. **Worth keeping?** on an
  item's page names everyone who can use it.
- **Make room no longer sells what somebody needs to level a profession.** It knew only the recipes they have, so 35 Liferoot were for
  sale while another character's Alchemy will take them. Now it looks at the levelling route and the recipes up to the end of their
  next rank. A main profession also goes before cooking and first aid, even when that character's bags are full.
- **Errands stops at a mailbox,** to collect the letters and to send what Make room would send. The stop has its place on the map and
  counts in the travel time. The mailboxes come from Questie's data, Forever's new ones among them, and the other side's are left out.
  It takes the one that is least out of the way, after the bank and the auction house when your letters only fit then. A mailbox that
  would add more than five minutes stays a line under **On the way**, and so does everything without Questie's data.
- What is worth less than its postage is no reason to stop at a mailbox, unless a quest asks for it or somebody would wear it.

## 1.95.1

This is 1.95.0 with two small fixes. That version has no downloads, because its build stopped at a test.

Safer ways, and directions that say where they lead:

- **Walks keep away from danger.** The program now knows where creatures stand that are strong for your character, and the other side's
  guards. A yard within their sight counts as up to seven, so a safer way can win although it takes longer. The time shown is always
  the real one. At level 36 the way from Darkshire to Badlands used to lead past the elites of Twilight's Shroud. Now it is a flight
  to Thelsamar and a walk south-east. This goes for What next?, for the way to a quest and for the way to a dungeon.
- **Directions name the zones that a walk goes through,** such as "Head east through Deadwind Pass to Swamp of Sorrows, then
  north-east to Riverglades". It used to say only "Head east".
- **Walks on Kalimdor follow the paths again.** The newest Dungeon Journal writes them a little differently. The program could no
  longer read them, and took straight lines instead.
- **Un'Goro Crater and Shen'dralas have their map and their directions.** What next? could not say how to get to the 96 quests there.
- A short walk from one zone to the next no longer leads straight over the mountains. The time to where a quest chain leads on goes by
  the roads as well: from Badlands to Burning Steppes it said 2 minutes, and now it says 6.
- In Stormwind and Ironforge the walk between a flight master, the tram and the boats is measured along the streets. So the tram is
  taken only where it is quicker than the flight.

The to-do list on the Characters tab:

- A rare error is gone. It could happen when you left a character out while the list was being drawn again.
- With several accounts, the list shows the next stops of the account you picked when it has up to three characters. It used to count
  the characters of all your accounts.

## 1.94.0

Swap quest times with your friends:

- **Data > Quest times…** is new. **Share…** turns how long quests took your characters into a text to paste into Discord, or into a
  file. **Import…** reads what a friend sent you. What next? and Zones then know how long those quests take before any of your
  characters has done them. Where four characters did the same quest, the times of three foretold the fourth twice as well as counting
  what the quest asks for. Your friends need this version too.
- **You see everything before it leaves, and before you keep it.** The text holds the quest, your character's level, the seconds
  and the month, and no name of a character, guild or account. What a friend sent is checked, and the list says what is new, what
  you have already and what is unusual. The same text twice changes nothing.
- A long text comes in parts, one for each message. They can be copied back in any order, with the rest of the chat in between.
- **Flight times** can be sent as text as well, under **Data > Flight times > Other players**.
- A quest's page says how long it should take, and where that comes from: your characters, other players, or what the quest asks for.
- If you allow it, your times can come with later versions of the program. A quest's time does so once three players agree on it.

Auction prices:

- **Gear "of the Bear" has a price of its own.** Every ending of a green item shares one item number, and the program took the price
  of the cheapest one. Now a piece goes by its own ending, and shows the same price on every page: Items, Bags & Mail, Market,
  Make room and the item's own page. One player's seven such pieces sell for 7g 61s together, where the program said 2g 15s.
- Pieces with another ending are listed apart, in Market's price history as well, and Search finds them by their full name. When no
  scan has a price for an ending, the program shows the cheapest one's with a **?**.

Windows at 125%, 150% or more:

- **Text is sharp.** Many laptops and large screens show everything larger, and Windows did that for this program by stretching its
  picture. Now the program draws itself at the size of your screen.
- Rows, columns, buttons, icons, bags and the names on the maps grow with the text. At 100% nothing has changed, and your window
  opens at the size and place you left it. On a second screen with another setting Windows still stretches the window.
- When the program opens for the first time, its window leaves room for the taskbar, also on a small screen.

## 1.93.0

What next? and Zones count kills:

- **The XP of kills counts.** What next? used to weigh only what quests give when they are handed in, which is less than half of
  what a character earns. Now it plans with the kills as well, by the creature's level and the character's. At level 31 the first step
  of Tiger Mastery gives 1,250 XP, and its ten tigers about 1,890. For eleven characters with two hours each, that plans
  14% more XP an hour.
- **Times go by what a quest asks for:** the creatures to kill, the things to find and the way between them. A quest that nobody had
  done yet used to get an average of four or five minutes, so a long one looked like a bargain. On 48 hours of real play the times
  were 29% too long in all. Now it is 3%, and a single evening is off by a quarter instead of two fifths. How long a quest took your
  own characters still counts: the more of them did it, the more.
- **Two quests that want the same creature** share the kills. The second one says how many more it needs.
- The route says what comes from the quests, from the kills and from being rested, and how much that is an hour. What is done of a
  quest already isn't planned again.
- **Kill XP** is a new column on Zones, for each zone and for each quest, and **Hours** and **XP/hr** count the kills. A quest's own
  page says what its kills give.
- **After Done the rest of the route stays as it was planned,** unless another way gives a tenth more XP an hour. It used to change
  about one time in three, mostly for no gain.
- A route that gives the same in less time is always preferred, and an evening with time left over no longer beats a full one
  because of its first good minutes.
- Without Questie the program knows all this too, from a list of its own.

Lighter and safer:

- **Half the memory.** A finished route kept the road maps that it took to find the ways. With eleven characters planned, the program
  now uses 315 MB in place of 775.
- **Saving no longer fails because another program is reading the file.** Windows refuses to replace it at that moment, which happens
  with OneDrive and virus scanners, and the program gave up at once. Now it tries again. That goes for everything it saves: your
  settings, notes and strategies, the web page with your characters, pictures, and the companion addon when it is installed.

The companion addon:

- Version 1.19.2 is marked as made for the coming patch 1.60.2 too, so the game won't call it out of date. So is the to-do list in
  the game. A What's Training made for that patch is read as well.

## 1.92.0

What next?:

- **It weighs whole evenings.** It used to add the best next stop again and again, and the best stop now can lead away from better
  ones. Now it plans several routes side by side and keeps the one with the most XP an hour. For eleven characters with two hours
  each, that came to 23% more XP an hour.
- **Done remembers the XP of the stop.** The rest was planned as if the character hadn't earned it. A new character lost more
  than half of the evening's XP that way after three stops.
- A walk inside a zone counts with the zone's real size. The Barrens is three times as wide as Westfall, and a walk across took as long.
- Journeys can fly to Stormwind and take the boat from its harbour. From Lakeshire or Darkshire to Auberdine that saves three to
  four minutes.
- The line about the hearthstone, on Zones, no longer sends a new character to Silithus or to another race's starting zone. A
  hearthstone set in the inn at Kharanos is recognised.

Dungeons and Equipment:

- **One set of levels.** Equipment went by a list whose levels differ from the Dungeons tab's for 26 of 36 dungeons, so a dungeon
  could say that nothing in it beats what they wear while Equipment found upgrades there.
- **Loot** and **Upgrades** list every drop that the verdict counts. 112 of 1,600 pieces of gear were on no page. Drops of the
  Scourge Invasion's bosses no longer count, because that event isn't on.
- **Strategy** always shows the bosses and the floor of the dungeon you picked. One time in three it kept those of the one before.
- **Browse…** finds the file when you share dungeon notes, and a file for another dungeon opens that dungeon.

Characters, professions and zones:

- When a profession's next rank can be learned goes by that profession: gathering is taught at lower levels than crafts, and the
  Artisan quests for Cooking, First Aid and Fishing ask for skill 225.
- **Levels' worth** counts the rest of a level as a part of one. Most zones looked better than they are.
- How far to plan a profession that is already learned says nothing about whether to learn it.
- Somebody without a profession is told to learn one, and no longer to open its window.
- A faction that hates the character is no longer shown as Friendly when the standing comes from Altoholic.
- **Make room** no longer tells two characters to send each other the same thing.
- The Market reads the auction house of both sides when one account scans both. It used to read only the first.

Quicker:

- After a logout, Characters is up to date in half the time, and so is Zones. Auction prices are read again only when there was a
  scan, and the item cache is written only when it has something new.
- The window answers sooner after it opens and after F5, and Zones opens at once the first time.
- **Another account opens at once** while the first one's evenings are still being planned. That could stop the window for a minute.
- Zooming the enlarged map takes a third of the time, and the map half the memory. Quest pages no longer keep their road maps.
- Closing the window during a long download ends the program at once.
- The downloads are smaller: the portable one for Windows and the one for a Mac by 4 MB, the installer by 2 MB.

Easier to use:

- **Settings** scrolls on a small screen, and **Close** is always in sight. So are **Enlarge map** and **Layers** below a dungeon's map.
- A quest note that you are writing is still there after Escape, a click on an item or another character.
- Ctrl+K in a note goes to Search and leaves the rest of the line alone.
- **Enter in Search** opens what has exactly that name, or goes into the list.
- Tab goes on from a note to the next box, and tabs and links show when the keyboard is on them.
- The tabs stay where they are when you choose another one.
- Five sentences in the help said something else than the program does.

Your files:

- **The web page** that is kept up to date leaves out whoever you left out, also after the program was closed, and never names them.
- One of your own files that can't be read is kept beside the new one, with `.damaged` in its name, and a line at the top says so.
  A file that is only locked for a moment loses nothing, and a setting of the wrong kind no longer keeps the window shut.
- A new item list from foreverbuilds.io is checked before it takes the place of the one that works.
- The companion addon is updated as a whole or not at all, such as when the disk is full.
- When another addon has changed the layout of its files, the error log says which one.

## 1.91.0

What next?:

- **It says what to do with a quest chain.** A stop used to say only what a quest "leads on to". Now it says **Carry on**, with the
  stop where the chain goes on, **Pick it up, do it later** or **Leave it for now**. Below that is why: where it leads and how
  long that takes, what the steps that are left give, and from which level a step can join the route.
- **Follow this chain** puts its steps first, for when you would rather finish it. **Back to the suggested route** undoes that.
- The to-do list says which quest to pick up for later.
- Frostmane Hold, Trek to Ashenvale and The Thandol Span are no longer held back by a wrong rule.

Characters:

- **The right level after levelling up.** A character who gained a level and logged out was noted one level too low until the next
  login. That also took away the estimate for the next level. The program puts right what was saved that way, and the
  companion addon (version 1.19.1) no longer does it.

Equipment:

- Upgrades that wait at the end of a long quest chain, with five or more quests to do first, come last in the list. Click
  **Gain** to go by that alone.

Flight times:

- **Swap flight times with other players.** The new page **Other players** in Data > Flight times saves the flights you tick as a
  file for guildmates, and adds the ones in theirs. The file names no character. Their times are offered where you haven't
  flown yourself, your own always come first, and the same file twice counts once.

Market:

- **How to sell it**, when you click a craft in Crafting profit, says what to do with it in four short lines: the price to list at,
  the lowest price that still covers the reagents and the auction house's cut, how many to start with, and what each takes. A link
  puts those materials on the shopping list.

## 1.90.0

What next?:

- Quests in Dun Morogh have their places back when Questie is installed. Every stop there was the middle of the map.
- XP counts where a quest is handed in. A stop for the work alone no longer promises it, and the hand-in is a stop of its own
  when the time allows, so a delivery counts with its journey.
- A hand-in nearby no longer brings a batch of quests with it that hardly give anything.
- The character's level rises as the planned XP adds up, so quests that open on the way are planned in. That helps new
  characters most.
- A hearthstone or a teleport is used only when it saves five minutes or more.
- Quests that ask for an ordinary item send you to a vendor who sells it, or else to the nearest source.
- Three quests that could only be done in the hours after the gates of Ahn'Qiraj opened are left out.

Dungeons and zones:

- Quests in Forever's new dungeons count with their XP. Where only an estimate is possible, the advice says so.
- A dungeon that needs a key says **Get the Scarlet Key first** instead of Go now, and **Overview** says how long the way there
  takes.
- Loot is judged at the level the advice says to wait for. "Nothing in there beats what they wear" could be wrong before.
- The best zone to quest in takes the journey into account, and another race's starting zone comes last. Quests without any XP
  are no longer counted in a zone.

Equipment:

- **Where to go** has a **Now** column and is sorted by it: what the character can wear and get today.
- A quest reward behind other quests says so, such as **after 9 quests**.
- Where a quest lets you choose one reward, only the best counts. Quests that share a name are listed apart, and
  rewards for the other faction are left out.
- Drops from the creatures between the bosses count as rare when nobody has recorded how often they drop.

Professions and Market:

- Levelling plans take herbs, leather and dust from the auction house, with its price. Some vendors sell a few of them, and
  plans used to rely on that.
- Cooking and First Aid plans compare whole ways up instead of one point at a time, so they need fewer crafts. They also say that
  Expert can be learned from 125.
- **Crafting profit** has a **Selling?** column, because profits go by what sellers ask.
- **Hide plain gear**, in Above vendor price, replaces Hide white items and is ticked at first. It leaves out white weapons and
  armour, and those whose quality isn't known yet.

## 1.89.0

Getting started:

- **No other addon is needed any more.** The program's own addon (version 1.19.0) notes everything that the window shows
  of a character, with gold, gear, bags, bank, mail, reputations and spells. Altoholic used to be required. Keep it or
  Alts Forever if you like them: for each character, whichever of them saw the character last counts.
- The first window is three steps that tick themselves off, and **Add the addon** puts it in the game with one click.
  Characters that Altoholic or Alts Forever has already saved are there straight away.
- **Look around first** opens the whole program with five made-up characters, before you set anything up. Nothing that
  you change there is kept.
- **What it reads and changes** says in plain words what the program reads, which two folders it writes in the game,
  what it asks the internet for and what it keeps. It is in the first window and under **Help**.
- You decide how often new versions are offered: each one, one a week at most, or only when you ask. It is **Offer new
  versions**, under **View > Settings**. If you use the program already, nothing changes. Whoever starts now is told
  once a week at most.
- The addon can also be downloaded by itself, for anybody who puts addons in the game by hand.

Your to-do list in the game:

- Type **`/fas`** in the game to see what the character you are on can do next, and what waits for the others. Click a
  line to tick it off. A reminder that you tick off there is done here as well.
- **Show in the game**, under your characters, puts the list there. With the program open it stays up to date while you
  play, and `/reload` fetches the newest one.
- One line in the chat says at login how much there is to do. `/fas quiet` turns that off. What the addon has recorded
  is under `/fas status` now.

The first page:

- The to-do list has a character's next quest stops, with where they are and how far away. Right-click one for **Done, on
  to the next stop** or **Skip this stop for a week**. With more than three characters, choose **Only** that character
  above the list to see them. The **What next?** button opens the whole route.
- With one character, the page leaves out what only makes sense for several.
- Hide the tabs that you never use: right-click one, or untick it under **View > Tabs**. A link or the search still
  opens it.
- **Characters > Remove a character** takes out somebody whom you have deleted or don't play. They come back when you
  play them again, or with **Bring back** in the same menu.
- When the next rank of a profession comes from a book, the to-do list says to buy it. That line gave no place to go to.

Dungeons and raids:

- **Both tabs work without another addon.** Levels, bosses, drops, quests and strategies come with the program, and so
  do maps with the bosses on them. What AtlasLoot or the Dungeon Journal has is still used where they are installed.
- Characters who are too low for any dungeon see which ones open first, and at what level. The tab was empty for them.

Your characters on your phone:

- **Data > Save as a web page…** puts your characters in one file, with their pictures, gear, professions and what there
  is to do. It opens on a phone or any other computer, without the internet, and nobody sees it unless you give it to
  them. If you like, the program writes it again whenever the game has saved something new.

Clearer words:

- A page that doesn't know something says so. When a character's gear hasn't been recorded, or the items' stats couldn't
  be downloaded, Equipment and Dungeons claimed that nothing better was to be found. **What next?** and Zones say when a
  character's finished quests are missing, instead of sending them to those quests again.
- **Zones** puts the zone that a new character is in first. The others are a long way off without a mount.
- The factions on **Reputation** can be reached with Tab and the arrow keys, and Enter opens one.
- The buttons in small windows, such as **Flight times**, say what they do when the pointer rests on them.

## 1.88.0

Dungeons and raids:

- **Strategy** opens on **Map & bosses**, with **Run notes** one click away. The strategy you pick stays picked in the next
  dungeon or raid, and an empty Personal strategy is no longer shown first.
- **Preparation** finds keys on the keyring. When you don't have the Scarlet Key, it says where it comes from: Doan's
  Strongbox, behind Arcanist Doan in the Library. The key is listed for Stratholme: Living too, where it opens the Scarlet
  Bastion.
- An item that isn't found says "not found at last logout" instead of "not confirmed".
- **Drop chances are Forever's own**, as Wowhead has counted them. They came from Classic, where many bosses had fewer
  things to drop, so an 89% could really be 28%, and Forever's own items had none.

Quests:

- **What next?**, the to-do list and the quest log now offer quests that only have to be handed in, such as a letter to
  deliver. They were always "not finished yet". A quest whose items are all in the bags counts as ready too.
- A finished quest stays finished when you log out, with companion addon 1.18.0. The game forgets its objectives at that
  moment, so every quest was saved as unfinished.
- **What next?** starts from the zone a character is in. It found no zone for a place such as "Thunderbrew Distillery", and
  then counted every zone as eight minutes away. Below level 10, a character stays in their own zone while there is enough
  to do.
- Nobody is sent to an elite on their own any more. Those quests are under **Worth a group** until the character is four
  levels above the elite, and a **+** after the level marks them in the quest log and in Zones.
- **Zones** could stay empty when it was opened for the first time after Equipment. It also names one inn for your
  hearthstone and what moving there saves. It used to recommend one and then say that yours was fine.
- When Questie's quests can't be read, such as after an update that keeps them in another way, the quests that come with the
  program take their place, and a line at the top says so. Every page about quests was simply empty.

Training and gold:

- Class trainers include the ones that Forever added. An Alliance shaman had none at all, and a druid on Zephras Isle was
  sent to Stormwind, past three trainers on the isle. With Questie, the inns, banks and profession trainers of Zephras Isle
  and the Riverglades are there too.
- Towns near a border get the right zone and map. Darkshire's innkeeper was given in Deadwind Pass, and Auberdine's in
  Felwood.
- The to-do list promises each coin once. One character's gold could be offered on seven lines at the same time. Everyone
  pays for their own training first, and what they put by in **Saving up** stays with them.
- **Errands**, the to-do list and the alerts know how far you are with a quest that earns a profession's rank, such as
  Artisan Fishing: "1 of 4 items", and where the other fish are. You were sent across the sea to take a quest that was
  already in the log.
- **Saving up** takes "90 for a mount" as 90 gold. It was 90 silver, and announced as there at once.

Bags, mail and prices:

- **Make room** keeps what a character uses up, such as Runes of Teleportation and ammunition for the weapon they carry. It
  told a hunter to sell all of their shot. A locked box goes to the rogue who can open it, and a recipe to whoever can
  still learn it.
- Free slots in an ammo pouch, soul bag or herb bag are counted apart, so full bags are noticed in time.
- Every page says the same about a mailbox: what is in it at the newest reading. Characters and Errands could count dozens
  of letters that had been collected long before. A letter that ran out says where it went.
- **Errands** says to empty the bags before the mailbox when the letters don't fit, and how many slots that gives.
- One price everywhere: the **usual price** of the week, with a **?** where it may be far out. The same item could be worth
  eight times as much on another tab. Price watches and the vendor bargains still go by the last listing.
- Market, Items and Bags & Mail say when the whole auction house was **last scanned**. Looking up one item in game made
  every price look new.
- Alliance and Horde characters each get the prices of their own auction house.

Equipment and talents:

- **Worth keeping?** on an item's page answers for all your characters at once: which quest or recipe needs it, who would
  wear it and how much they gain, or what it sells for when no use was found.
- The **Role** that Equipment scores for follows the character's talents, once one kind is five points ahead. It was a guess
  by class, so a Protection warrior was offered gear for damage. A role that you picked never changes.
- **Points to spend** is a line in the to-do list, for talent points and Legacy points that nobody has used yet. Click it for
  everyone's. It reads Alts Forever, or the companion addon from this version on.
- In a small window, the upgrades get most of the room. The less used choices are under **More**, and the gear moves closer
  together, or scrolls. **Where to go** shows its **Type** and **Levels** in full.
- A mage's staff isn't marked **low skill** any more: weapon skill is only mentioned to those who hit with the weapon.

Less waiting:

- The window opens straight away and says that it is reading your characters. Nothing showed for about two seconds before,
  and for longer while the game was saving.
- It no longer stops for a second or two when the game has saved. The tab you are looking at is drawn first.
- What QuestieDB, AtlasLoot and the Dungeon Journal know is kept, and read again when one of them was updated or when you
  press **Refresh**.
- The to-do list is there at once, and lists answer much faster while a search is running in the background.

Nothing gets lost:

- Starting the program again brings its open window forward. Two open copies used to undo each other's reminders, notes and
  settings. If two are open after all, each saves only what you changed in it.
- On a Mac, **Update now** keeps the old app until the new one has opened, and puts it back if it doesn't. **Quit** in the
  app's own menu still works after you choose another account.
- A new version is offered once its download is there. For the first quarter of an hour after a release, you were sent to a
  page with nothing to download yet.
- **Report a problem** shows the report that goes with it, copies it, and opens the project's form with your version and the
  newest error filled in. It opened a blank page.

Easier every day:

- The to-do list can show **Only** the character you picked. For everyone, full rested XP is one line.
- A click on the name in **Log in on** shows what that character has to do. What they could send to others counts once there,
  so a bank character no longer comes before one with quests to hand in.
- Every list works from the keyboard. Enter opens the row, Shift+F10 or the menu key opens its menu, and Page Up, Page Down,
  Home and End move through it. A blue ring shows which list you are in.
- **F6** goes into the details panel and back. The arrow keys go from link to link, and Enter follows the marked one.
- Every **Find** box says how much of the list is left, such as "23 of 651", and has a **×** that clears it. Escape clears it
  too, and Down goes to the first row it found.
- **Back** returns to the line you left on a long page, such as What next?, instead of its top.
- Dividers stay where you put them, and the picked character stays in view in a small window.
- A right-click on a character picks them, as a click does, so what you open from that menu is theirs on every tab.
- **Progress this week** says what everyone gained together from before its own first record, if you have Alts Forever.
- Double-click a zone on **Zones**, or press Enter, for its map. The lists on **Dungeons** have a right-click menu too.
- An item's page shows its picture as soon as that has been downloaded, without being opened again.
- A choice between several, such as the text size, has a clear mark. The ones that were off looked as if they were on.

For new players:

- The first window has three steps that tick themselves off: find the game, install Altoholic, log in and out. It looks again
  every few seconds and opens your characters by itself.
- It says what is wrong with a folder, such as no WoW Forever in it or a drive that isn't connected, and what went wrong with
  a download, such as a zip file that is still packed or folders that are one too deep.
- An empty page says which addon fills it and what to do in the game. When the addon is missing or too old, the page has a
  button that installs it or opens its download page.
- **Setup check** starts with what to do. Each missing addon is there once, with a link and everything it is for.
- The download page for AtlasLoot is the one for Forever. It was the one for Classic, whose last version is from 2023.
- The Read Me links to every addon, starts with the same three steps as the first window, and says how to remove the program
  and what stays behind.

## 1.87.0

Finding things:

- **Search** answers as you type. It also finds zones, factions, and people and monsters, with where they are and a map.
- A spelling mistake no longer finds nothing: Search offers what you probably meant.

Keeping your place:

- A refresh keeps the picked row and how far down each list you were, and says what changed, such as a new level or gold
  gained.
- Equipment and Zones keep the order you sorted them in when you change character or role.
- Zones, Equipment, Market and Items remember their filters when you close the app.
- The details panel keeps the width you drag it to.

Less waiting:

- **What next?** no longer holds up the window for a few seconds. It plans the route while you carry on.
- The dungeon journal is read ahead, so Dungeons opens sooner.

Easier to read:

- Items are listed in their quality colour.
- Parked, on Characters, adds the zone, such as "Scarlet Raven Tavern, Duskwood".
- Objectives and progress read better, such as "no Troll Tusks yet" and "1 point".
- Legacy lists its challenges in number order, so Rank 10 comes after Rank 7.
- In the details panel, a link's underline stops at its words.
- At a larger text size or in a small window, the buttons on Items, Market and Bags & Mail move to a second line instead of
  being cut off. The dungeon page tabs and the level bar's numbers fit too, and dungeon names have more room.
- **Back**, **Copy** and **✕** on the details panel can be reached and pressed from the keyboard.

## 1.86.0

- A quest in the log opens with a checklist: how many objectives are done, a tick for each finished one, then what is left
  in the order to do it, with the travel time and where each one comes from, and the hand-in last. **Copy** includes it.
- The next step, its map and the Full journey planner no longer send a character back for something they already have,
  such as one of the four fish for Nat Pagle.
- Quests that list what to bring one per line, such as Nat Pagle's, now know they need one of each.
- Companion addon 1.17.0: the game's own objective counts could be saved as empty. They are now kept.
- The Mac app updates itself. **Update now** downloads and checks the new version, puts it in place of the old one and opens
  it again, as on Windows. Install this version by hand, in Applications. Later ones can then update themselves.

## 1.85.0

- **Can learn now** on Professions lists the recipes a character has the skill for and doesn't know yet, with the nearest
  trainer or vendor, the auction price, or what drops it. It says so when one of your characters already holds the recipe.
- **Progress this week**, below the characters, shows the gold, levels, skills and time played gained today, in 7 days or
  in 30, for each character and together. Counting starts when you first open this version. Levels go further back.
- One nearest trainer everywhere. Alerts, the to-do list, Errands and the levelling plan could each name a different one
  for the same rank. They now all name the nearest who teaches it, with the travel time.
- Legacy shows how close each level challenge is, such as 23/25 for "Reach level 25 on a Mage". **Quickest points next**
  now puts the challenges closest to done first.
- **Copy**, at the top of the details panel, copies the whole page as text, such as a trip or a shopping list. Long lines
  in the panel now continue below the words they belong to.
- Equipment has a new source, **Auction house**: gear in this week's Auctionator scans that beats what the character wears,
  at a price your characters can pay. It is a list of its own, so it doesn't crowd out what you can earn.
- Market shows how many sales earn back a recipe your characters could learn (**Repaid after**). Crafts whose recipe has no
  known source are grey and come after the rest, instead of leading the list.
- Zones leaves out zones where every quest is so low that it gives half its XP, unless one has an upgrade. It says how
  many, and **More > Show easy zones** brings them back.
- Your own reminders in the to-do list. **Add a reminder**, below the characters, or right-click a line. Click the reminder
  to mark it done or change it.
- The quest log is sorted: what to hand in now, what is left to do by zone, then low quests with little left to gain, which
  are the first to drop when the log is full. Each quest says how much XP it gives, and whether it gives an upgrade.
- The to-do list says what training costs. When a character can't pay, it says how much is missing and which of your
  characters could send it.
- **From everyone**, beside Can make on Professions, counts what a character could make with materials from all your
  characters. Click a recipe to see who has what.
- **Next levels**, on a character's page, shows what the next ten levels bring: spells and what they cost, dungeons,
  profession ranks, and better gear waiting for a level.
- Equipment names the three worn pieces that are furthest behind the character's level, empty slots included. Click one for
  the upgrades for that slot.
- Reputation shows what a faction's vendors sell at the next standing. Tick **Closest to the next standing first** to see
  what is nearly there.
- The to-do list says what your characters could send each other: items missing from a quest, when somebody can spare all of
  them, and recipes another character can learn now.
- It also says when a character is short of something: the runes, seeds, Ankhs and other reagents their spells use, ammunition
  for a hunter, or the tool for mining, skinning or blacksmithing.
- **Bigger bags** on Bags & Mail shows how many slots each character would gain from better bags: ones you have, ones a
  character can make, or the cheapest at the last auction scan.
- Equipment shows the weapon skill below each weapon, in yellow when it is far behind.
- **Flight points to pick up**, on a character's page and under **More** on Zones, lists those they haven't learned, with the
  zones where they have quests first.
- Watch a price: on an item's page, say what you would buy or sell it for. The to-do list tells you when it was listed at
  that price.
- Items can show one character's things. **Spread out** lists what is kept in several places, and the slots that one place
  for each would free. Dates read as "yesterday" or "6 days ago".
- **Help > What's new** has these notes in the program, and the first start after an update offers them.
- The to-do list says which quests are ready to hand in, to whom, and the XP they give, with a note when that is enough for the
  next level. It also names items in a character's bags that start a quest they haven't had, and locked boxes that one of your
  rogues could open.
- **Shopping list** on Market. Add things from an item's page, a recipe or a levelling plan, then copy the list and paste it into
  Auctionator.
- **Cooking** and **First Aid** have a levelling plan: the cheapest things to make for each stretch of skill, using what your
  characters have first.
- **Saving up**, below the characters, keeps count of the gold for something you want, such as a mount, and says about how long
  the rest will take.
- Professions opens on a profession the character has, instead of an empty list. **Find** looks for a recipe by its name or a
  material.
- **Sell or disenchant** on Market compares what spare green and blue gear sells for with the worth of its materials.
- Search with nothing typed lists the pages you looked at last.
- Lists remember how you sorted them. **Copy the whole list**, with a right-click, copies every row for a spreadsheet.
- In a narrow window the alerts wrap instead of being cut off, and the wings of Scarlet Monastery and Dire Maul can be told
  apart in the list of dungeons.

## 1.84.0

- One to-do list for all your characters, below the table on Characters. The most pressing comes first: mail running out,
  full bags, ranks to learn, items you pinned as a goal, spells to train, then full rested XP. Each line says who, what
  and where, with the nearest trainer. It also suggests who to log in on next, and why. Right-click a line to hide it for
  a week or for good, such as training on a character that only keeps a bank.
- What next? fits the time you have: 30 minutes, 1, 2 or 4 hours. Press **Done** or **Skip** at a stop and the rest is
  planned again. Your place is kept when the program closes. Quests that share a name now say which part of the chain
  they are, and quests that open up later are listed below the route.
- Bags & Mail has a **Make room** button. It sorts what a character carries into sell, send, bank and keep, with the
  reason for each and how many slots it frees. It is advice only.
- On a poor connection, saved results are shown at once, and new details are added as they arrive. After three failures
  in a row the program leaves a website alone for five minutes, and says "Can't reach Wowhead. Showing the details saved
  before."
- Smaller windows: the dividers keep their share of the window instead of a fixed distance, so no list is squeezed out of
  sight on a laptop. In a narrow window, Characters leaves out less useful columns before it cuts the alerts short.
- **Errands**, above the to-do list, plans one trip for everything a character has to train, sell at the auction house or
  put in the bank. It picks trainers that are close together, and gives the travel time and a map link for each stop.
- Gear you already have: the to-do list says when something in your characters' bags, banks or mail is better than what
  one of them wears. Each piece goes to whoever gains most from it, and Make room says to send it there. In Equipment it
  is the source "Already yours".
- Upgrades: a recipe no longer counts as the gear it makes, and Equipment now knows the same new dungeon drops as Dungeons,
  including those well below the character's level.
- Market: a question mark shows a price that may be far out, because the item was seen on one day only, moved a lot this
  week, or hasn't been listed lately. Profits at such a price are listed after the sound ones, and the item's details say
  why. A recipe's price now comes with how many crafts pay it back.
- Equipment on a laptop: item names are shown in full on two lines, and the character's picture makes way for them when
  there is no room. The lists keep their width when the details panel opens.
- The nearest trainer is found for a character who logged out in an inn too.
- Upgrades that were being looked for when item pictures arrived are no longer lost.

## 1.83.1

- Dungeons and Raids: the Strategy page no longer stays empty when it opens while another window covers the app.
- One damaged character record no longer stops the program opening. Everyone else is shown, and the message bar says what couldn't be read.
- The same goes for one character's bags, quests, gear, professions or standings: only theirs are missing, not everyone's.
- Opening the program just as a character logs out no longer fails. It waits for the game to finish saving.
- A damaged Questie entry, or a damaged file of saved item details, no longer stops a page from opening.
- The progress of an item download counts items that Wowhead doesn't know.
- Saved files and auction prices are read about a third faster.

## 1.83.0

- Dungeon or questing: Dungeons now has an **Advice** column that says whether a run is worth more to the character than
  questing: **Go now**, **With quests**, **At 24** (wait until that level) or **Quest instead**. Overview gives the
  reasons: the upgrades in there and how likely they are, its quests and the levels they are worth, and the best zone
  to quest in. **What next?** compares its route with the best dungeons. A dungeon below its recommended level is never
  "Go now", and XP from kills is left out because runs differ too much.
- Profession plans: choose the crafts you would rather level with, such as bags. Right-click a recipe, or press
  **Choose crafts** in the plan. The plan uses them for as long as you say, and shows how the number of crafts and the
  cost compare with the usual route. **Prefer bags** picks the ordinary bags for a tailor in one click. A star marks a
  preferred recipe in the list, and **Use the usual route** turns your choices off without forgetting them.
- Dungeon maps: the suggested routes for Alcaz Prison and Blackrock Depths follow the corridors instead of cutting
  through rock and lava. On the Atlas map of Blackrock Depths the route now starts with Overmaster Pyron, takes
  Ambassador Flamelash before Panzor, and ends at the Emperor.
- Help is easier to find. **What's this?** (Shift+F1, or Help > What's this?) turns the pointer into a question: click a
  button, a list, a column heading or a symbol and the app explains it without pressing it. **Search** (Ctrl+K) now also
  finds the help topics and buttons, and takes you to them. Each tab says once, in one line, what it is for; close the
  line and it stays closed. Settings can show them all again.
- City street maps can now be built from walks recorded with the companion addon, so mapping a capital no longer needs a
  second addon. This is for people who add street maps to the project: see `tools/citystreets.md`.
- The Read Me is short now: installing, the addons and what each tab is for. The details moved to pages of their own in
  `docs`, linked from it.
- Characters: **slow** beside the rested XP marks a character who logged out away from an inn or city, where rested XP
  builds at a quarter of the speed. Their summary says so too.
- Mac: bringing settings from another copy, or changing account or WoW folder, no longer ends with "The window could not
  open". The app opens again by itself, as it does on Windows.
- Text keeps its font and size when the app opens again for another account or folder.

## 1.82.1

- Trainers: the app no longer sends a character to a trainer who will turn them away. An Artisan trainer has nothing
  for a skill below 125, and a Master nothing below 200, not even simple recipes, so recipes and the next rank now point
  to one who will teach at the character's skill. The trainer's page says from which skill they train.
- Profession plans: "Nearest trainer" is now one who teaches the character's own rank, not the nearest beginners' trainer.

## 1.82.0

- Choose a character once, with the new picker at the top of the window. Every tab follows it, so the separate
  lists on Equipment, Zones, Dungeons, Raids, Professions and Reputation are gone and their tables have more room.
  Alt+Page Up and Alt+Page Down step through your characters.
- Dungeons, Raids and Reputation: tick **Compare everyone shown** to see all your characters together.
- Equipment: **Gear sets** is now beside Compare.
- Equipment and Zones look for upgrades by themselves when item details may be downloaded or are already saved. It works
  offline too, from what is saved, and says how many items it had to leave out.
- Zones: the maps and What next? stay in view, and the rest of that row is under **More**, including how many levels above
  the character quests may be.
- Zones: columns with nothing in them are hidden until there is something to show.
- Dungeon maps and bags work from the keyboard. Press Tab until a blue ring shows, use the arrow keys to move between
  bosses or items, and Enter to open one. In the bags, Shift+F10 or the menu key opens the right-click menu.
- A search page in the side panel no longer closes when the saved files are read again.
- There is a Mac version now: ForeverAltStatus-Mac.dmg, for Apple silicon and Intel.

## 1.81.0

- Every button says what it does when the mouse is over it. To turn this off, open **View > Settings** and
  clear the first tick under **Tooltips**.
- What next: a quest in the log no longer comes up when its mobs are too far above the character. It goes by the
  mobs' own levels, and by the quest's level when those aren't known. These quests are listed under the route as
  "too hard for now", and "harder" quests now show the mobs' level.

## 1.80.0

- Ticked boxes now show a tick instead of a cross.
- Upgrades: "Within gear horizon" is now "Now" when the character can already wear the item, or the level they need.
- Characters: the alerts above the table are for the character you pick. The Alerts column still has everyone's.
- Wide windows: spare width is shared between a table's columns, so numbers sit closer to the names they belong to.
- Hints, greyed-out buttons and epic item names are easier to read.
- Notices at the top of the window take one row. Click "2 notices" or "Details" for the rest.
- Market chart: a key says what the line, the band and the bars are, and no label covers the last bar.
- Hover over a name that is cut short to see all of it.

## 1.79.1

- Walking directions in Ironforge follow its streets, as they already did in Stormwind. The gates, the
  Commons, the Great Forge, the High Seat, all the wards, the Forlorn Cavern, the Hall of Explorers and
  Tinker Town up to the tram are covered. Corners in a few rooms are still rough.
- Stormwind has another way from the canal into the Trade District, and one across Cathedral Square.
- What next, dungeon preparation and Levelling route: the way to each stop now follows the roads. It was a
  straight line, which could cross mountains and made the journey look shorter than it is.
- The star on a stop's map now sits on one of its quests and names it. It was the middle of the group, where
  there could be nothing.

## 1.79.0

- One damaged addon file no longer stops the program opening. Its previous save is used if there is one, a
  line at the top names the file, and everything else is shown as usual.
- Items: details from Wowhead are read again once they are a month old, up to 100 each time you open the
  program. An item's window says when they were read, with Read again beside it.
- Items: details are kept when an icon can't be saved, and a picture cut short by a lost connection is
  downloaded again.
- Refresh: an open item, recipe, market or other window at the side now shows the new figures. One that
  comes from an earlier Find upgrades says so.
- Reputation: the sideways scrollbar no longer disappears when the window is short.
- Training alerts: the trainer named can teach the rank you need. Trainers' titles are one rank above what
  they teach, so Expert Alchemy is no longer said to be taught by Ironforge's Expert Alchemist.

## 1.78.1

- Fixed: clicking an item did nothing when its Wowhead tooltip has a sell price, most often on
  Dungeons > Upgrades. This had been wrong since 1.67.0.
- Fixed: on Legacy, a zone exploration challenge stopped part way down its list when one of your characters
  had explored an area.
- When a click fails, the bottom of the window now says so and the details go in the error log. Before, it
  failed without a word.
- Zones: Levelling route is greyed out for a character who has none, instead of opening What next?. Hover
  over it to see why. The routes cover Orc, Troll, Tauren and Undead characters below level 60.
- Zones: What next? and Levelling route have tooltips that say what each is for.

## 1.78.0

- Help: the yellow ? is now a **? Help** button, and F1 opens it too. It explains the page you're on, such
  as Dungeons > Loot, instead of the whole tab at once.
- Help: each page lists a few things you can do there. Press one and it opens, or a gold outline shows you
  the control to use.
- Help: while it is open, it changes as you move between tabs and pages.
- Help: the full description of each tab is still there under More about this tab, and so are the keyboard
  shortcuts.

## 1.77.0

- Links: an item's window now shows its usual auction price and who can make it. It links to the Market,
  to each maker's recipe, and to the bags, bank or mail that hold it, with the item framed in gold.
- Links: under How to get it, sellers and quest givers open the map, quests open their window, and a
  dungeon enemy opens its dungeon.
- Links: a recipe shows what it sells for and its profit, with links to the Market and to that
  character's recipes. On the Market tab, who makes something opens their recipes.
- Links: a character's summary and right-click menu now lead to Dungeons, Professions and Reputation too.
- Links: on Dungeons > Quests, who starts and ends a quest opens the map.
- Links: right-click an item on the Items tab, or in Bags & Mail, for Show in Market. The Items tab also
  has Show in Bags & Mail.
- Links: all of these have a Back button, and none of them change your filters.
- Search: a recipe opens the recipe of a character who knows it, not just the item it makes.
- Buttons: all buttons are lighter with a clear border, so they stand out from the window. A button you
  can't use at the moment is flat and grey.
- Buttons: the main button on a page is gold: What next?, Find upgrades and Show plan.
- Buttons: every button that opens a map is blue with a small map picture, and Map links in the side
  panel have the same picture.
- Buttons: the map buttons now come first, at the left, on Zones, Dungeons and Raids. Import and Export
  stay at the right.
- Buttons: Outdoor map is now Zone map, the inn's Map button is now Inn map, and Large map and Expand map
  are now both Enlarge map. Hover over one to see what it opens.

## 1.76.0

- Links: dungeon and raid names now open the dungeon. That includes Equipment's Upgrades and Where to go,
  worn items, item details, quests, recipe sources and the entrances on a zone's map.
- Links: a dungeon link opens the right page: the boss's loot, the quest, or the upgrades for the
  character you were looking at.
- Links: a Back button takes you to the tab you came from, with the panel you had open.
- Links: a dungeon link no longer clears your search or the In range or can enter filter.
- Links: zone names in Where to go and in quests select that zone on the Zones tab. A zone's map has a
  link to Quests in this zone.
- Equipment: double-click a row in Where to go to open the dungeon, zone or quest.
- Quests: What next, the quest log, the quest window and Dungeons > Quests now say how far a quest is, such
  as "2 of 4 items", instead of telling you to hand in a quest that isn't finished.
- Quests: items are counted in bags and the bank. You also see what is in the mail, and which of your other
  characters on the same side can send you what is missing. Soulbound items aren't counted for them.
- Quests: an item made by another quest shows that quest's items too, such as the pages for each chapter of
  The Green Hills of Stranglethorn.
- Quests: if everything is held but some of it is in the bank, What next says so.
- What next: an unfinished quest with no known place to work on it is listed below the route, not sent
  to its hand-in.
- Companion addon 1.16.0: records the game's own count for each objective in your quest log, such as 3 of 8,
  so kills are shown too. Without it, amounts come from the quest's text where it gives them.

## 1.75.0

- Quests: Questie is now optional. The program comes with VoidQuest's quest data (about 6,500 quests), so
  Zones, What next, quest windows and quest rewards in Upgrades work without it.
- Quests: if you have Questie, its quest data is still used first. It also knows quest texts, who sells an
  item, and monster levels, which the bundled data doesn't. Quest times still come from Questie's journey.
- Setup check: What next and Upgrades no longer ask you to install QuestieDB.
- Maps: in the Game style, Mount Hyjal, Riverglades and Shen'dralas now show their own map when you look at a
  zone beside them. Mount Hyjal was a blank red patch on Winterspring's map.
- Walks: the companion addon can record a walk. Type /fas walk start, walk, then /fas walk stop. Pause
  and resume leave a part out, and discard forgets it. Flights, boats, teleports and loading screens
  are left out by themselves. Nothing is recorded unless you ask.
- Walks: Saved journeys > Recorded walks shows each walk on a map beside the way the directions would
  take. Trim its ends, leave out loops, then save it as a journey that follows your walk.
- Walks: where you walked and the program knew no path, keep it as a new path. All directions then use
  it, the way you walked it. Switch paths off, open them both ways or delete them under Paths in use.
- Sharing: walked paths can be shared and imported like journeys. Walks from players that have been
  checked can now come with the program, and you can switch each one off.
- Flights: the companion addon (1.15.0) times every flight you take, from take-off to landing. A flight you
  end early, or that a loading screen, a summons or a reload breaks, is left out. Type /fas flights
  off to stop it.
- Flights: Data > Flight times has a new page, What to time next. It lists the routes that only have an
  estimate and that your character can fly, with your own flights, their usual time and spread.
- Flights: your own times appear on the Times to use page, ahead of InFlight's, and the planner uses
  them once you press Save. InFlight is no longer needed for this. The Frequent Flier perk is allowed for.

## 1.74.0

- Maps: outdoor maps grey out the areas the character hasn't explored, and a line above the map says how
  many they have, such as 7 of 12, and names the last few. It uses what the companion addon records.
  Turn it off with Layers > Unexplored areas.
- Maps: Share, in Saved journeys, puts the journeys and hazards you tick in a file for another
  player. You read exactly what will be sent first. Your account, character and realm names are taken
  out. You can add a credit, and choose whether others may share it on.
- Maps: Import shows each journey and hazard in a file on a map beside what you have. Nothing changes
  until you press Import, and Undo import puts everything back. The author's credit stays with it.
- Quest notes: the shared notes are now under CC BY 4.0, so anyone may reuse them with credit. Notes
  you send are credited to the public credit you put on them.
- Internet: Data > Work offline stops every download until you untick it. Settings has a new Internet
  section, which can also switch off item names and icons, item stats or shared quest notes on their own.
- Help: Diagnostic report lists your version, addons, download switches and newest errors, ready to
  copy or save for a problem report. Folders and your account, character and realm names are taken
  out. Report a problem now takes them out too.

## 1.73.0

- Maps: Hazards, next to Large map, lets you mark ground to stay away from. Draw an area, a circle or
  a barrier and choose Prefer to avoid, Strongly avoid or Do not cross. A barrier can close one
  direction only, for a cliff you can jump down but not climb. Give a hazard a level range and it
  applies only to characters in it. Directions, entrances and quest trips all keep to your hazards.
- Maps: if a closed area surrounds the start or destination, the map says so and offers to let you
  walk out this time or to stop at its edge.
- Maps: Save journey keeps a walk with its waypoints, notes and quest number. Saved journeys, on the
  Zones tab, opens it for any character, with the way to its start. You can also reverse, copy,
  rename, switch off or delete it.
- Zones: the line above a zone's quests says why the zone fits the character, such as a story they
  have begun, quests about to lose XP, or several quests that start close together.
- Zones: Story and camps lists the zone's quest chains with the chapter the character has reached,
  and the monsters their quests need with levels, elites, and a Map link to where most of them are.
- Quests: monsters to kill show their level and whether they are elite.
- Flights: Data > Flight times compares the flights the planner uses with an installed InFlight,
  including flights you timed yourself. Times that replace an estimate are used once you save. Odd
  ones are listed for you to decide. The result stays on your computer and InFlight stays optional.
- Flights: journeys are 20% faster in the air for characters who bought the Frequent Flier Legacy
  perk. Directions say so when a character's Legacy points haven't been recorded.

## 1.72.0

- Maps: drag the cyan walk to another path or road and the rest of it is worked out again, with the
  new distance and time and how much longer or shorter it is. Works on the zone map and in Large map.
  Add, move and remove as many waypoints as you like, or use Undo and Reset journey.
- Maps: Prefer roads keeps a walk to the roads, unless a shortcut across country is much shorter.
- Large map: hold Space and drag to move the map from anywhere. Escape gives up a drag before it
  closes the map.

## 1.71.1

- Directions in Stormwind now follow the real streets out through the Valley of Heroes to the main
  gate. They also cover more of the Trade District and the Mage Quarter, including the mage tower,
  more shops and the canal paths, and lead inside the cathedral.
- Directions to the Auberdine boat now follow the real way down through Stormwind Harbor. The other
  piers, the harbour walls and the waterfront are covered too.

## 1.71.0

- Quests: the next step is now chosen to make the whole rest of the quest quickest, hand-in
  included, rather than just the closest stop. The quest panel shows the total travel time, and
  says when going to the closest stop first would cost you time.
- Quests: Full journey planner now lists every remaining stop with its directions, times and maps.
  Move a stop earlier or later, use another known spot, or leave one out of this trip, and the rest
  is planned again around your choices. "Use recommended order" goes back to the quickest one.
- Zone maps, Game style: each zone now shows its own detailed map right up to its border. Before, one
  zone's map covered part of its neighbours with blank parchment (Deadwind Pass hid half of Duskwood
  and the Swamp of Sorrows). A place looks the same whichever way you travel.
- Zone maps: a thin line shows where zones meet. Turn it off under Layers > Zone borders.
- Large map: Fit to route and Fit to zone when there's a walk to show. Your own zoom and position
  are kept if the window changes size.
- Directions in Stormwind follow the real streets, recorded on foot in the game, instead of cutting
  through buildings. They cover the Trade District, the canals, Cathedral Square, Old Town, the Keep,
  the Park, the Dwarven District and the tram, the Mage Quarter and the way to the harbour.
- Quests: a Hearthstone or similar is only counted on once per trip, and a trip with a stop that
  can't be placed or timed is marked as partial.
- Directions across a whole continent are worked out faster.
- Directions: flying on through a flight point is no longer missed when you could also have walked
  to it. Some journeys are a few seconds quicker.
- Dungeon maps, Game style: Scholomance now shows the original school's four floors, with its bosses
  and suggested routes. Before, it showed the later redesign, where nothing lined up.
- Dungeon maps, Game style: Sunken Temple, Upper Blackrock Spire and Urok's floor in Lower Blackrock
  Spire now have their bosses and suggested routes. In Upper Blackrock Spire, Pyroguard Emberseer and
  Solakar Flamewreath are on a floor the game's map doesn't show; the Journal's map still has them.
- Suggested dungeon routes visit a boss once, even if it can appear in several places (Lady Anacondra
  in Wailing Caverns). The other places are shown as smaller, dimmer pins.
- Suggested dungeon routes: two bosses standing together, such as Chief Ukorz Sandscalp and Ruuzlu
  in Zul'Farrak, no longer get a dashed "no way found" line between them.

## 1.70.0

- Dungeon and raid maps: a slow map or suggested route can no longer appear on a floor you've
  moved away from, and drawing, Undo and Clear only ever change the floor you can see.
- Zone maps redraw faster when you switch layers or characters, because the background
  picture is reused.
- Importing a route or strategy: if your notes can't be saved (a full or locked disk, for
  example), the window says so and lets you try again. Your own routes, sets and notes stay as
  they were. A file that isn't valid gets its own message.
- A map picture that changes on disk is picked up without restarting.

## 1.69.0

- Dungeons and Raids: boss loot and upgrades now work with AtlasLoot alone, without QuestieDB.
  Quest rewards and quest notes still need QuestieDB, and the window says so when it's missing.
- Automatic refresh notices every change to the saved-data files, including deleted files and
  edits that keep the same time.
- Bags: a new "Safe to destroy only" filter and a green Safe badge mark quest items whose
  quests are all finished or unavailable to that character. Hover the badge for the quests
  and reasons. Item data from VoidQuest (GPL-3.0).
- Strategies: each boss card can show its author (Edit card > Author & source). Importing a
  shared set can compare it with yours boss by boss, with Keep mine or Take theirs for each.
  "For older versions (omit boss authors)" exports a file older app versions can read.
- Enchanting plan: an optional disenchanting estimate (off by default) shows the range of
  dusts, essences and shards your unbound spare green and blue items could give, and how much
  of the current step they would cover. Disenchant tables from CMaNGOS ClassicDB (GPL-3.0).
- Behind the scenes: each tab now looks after its own controls, and slow jobs (upgrade
  searches, loot and artwork downloads, map drawing) can no longer show a result for a character
  you've moved away from or leave buttons greyed out.
- Closing the app, switching account or restarting saves pending notes and settings first. If
  a save fails, the window stays open with your edits and offers Retry save or Discard and
  close.

## 1.68.0

- Dungeon maps: the estimated route for Excavation Site: Wetlands follows the recorded walk
  again with Dungeon Journal 3.0.14, which moved the Relic Guardian marker (no more detour back
  to the portal).
- Dungeon maps: your own routes draw as one continuous line per floor, with arrows only at
  bosses and the end and small direction marks along the way. A new Smooth option rounds the
  corners while still passing through every stop.
- Dungeon maps: a Recommended route ships with the app for Excavation Site: Wetlands. It is
  read-only and shows only when the map matches the one it was drawn on; "Copy to my routes"
  makes an editable copy.
- Travel: walking inside capital cities can follow recorded street maps
  (data/citystreets, built with tools/make_citystreets.py from Polestar Recorder trails). No
  city street maps ship yet, so cities use the Dungeon Journal's paths as before.
- Levelling route: What next has a new Levelling route view that follows a quest-by-quest
  path for the character's race, class and role. It shows the current step and the next few,
  with a Full route view, Map links and the reasons a quest isn't available yet. It moves on as
  quests are handed in and the character levels up. Open it from What next, the Zones tab or
  Ctrl+K.
- Levelling route: paths currently cover Orc, Troll, Tauren and Undead characters (damage and
  tank). Other races keep the usual What next suggestions. A Role picker chooses damage or tank
  for the route without changing Equipment scoring; healers follow the damage path.
- Zones: the upcoming zones on the route are numbered in visit order.
- Route data from VoidQuest (GPL-3.0), credited in data/voidquest/NOTICE.txt.

## 1.67.0

- Behind the scenes: quest eligibility, route grouping and equipment scoring now each have one owner. Routes, XP figures, blocked reasons and upgrade results are unchanged. Changing a weight or hand preference while Equipment or dungeon loot is still scoring can no longer leave an older result on screen.
- Dungeon maps: maps from Dungeon Journal 3.0.13 and later show again (they were blank, e.g. Excavation Site). If the Journal lists a map whose picture is missing, the Atlas map is used instead.
- Quests: opening a quest now shows the next place to go straight under the title: who to see, where, and why (pick up, objective or hand in). The map, travel time and directions follow. When an optional hand-in is ready at the same spot, both are done in one visit.
- Quests: for an accepted quest you can pick a different objective spot, including your own saved spots, and go back to the suggested one. The Full journey planner shows every leg to that spot.
- Tables: Fit, Req and Gain columns stay wide enough to read at every text size, including 14.
- Characters: View > Character columns > Compact hides the less-used columns. All columns brings them back. Both are in Ctrl+K.
- Faster refresh with more than one account: auction data is read once per account (it was read twice), the recipe list is built once per refresh, and Syndicator links are read once.
- If part of the Auctionator data is damaged, the rest is still used and the window says "Auctionator data incomplete. Some prices may be missing." (hover shows which account).
- Behind the scenes: recipe, stock, price and profit rules each live in one place, and the window no longer depends on the price command's code. Prices, profits and the price command's output are unchanged.
- Brief: a new "Copy line 1 of N" button copies the Brief one chat-sized message at a time (at most 255 bytes, split at word boundaries, with the boss name repeated on continuations), so it pastes into game chat intact. Copy and Select All still copy the whole Brief.
- Ctrl+K now finds Gear sets, Preferences, What next (also "route", "levelling"), World map ("map"), Legacy, Raids ("lockout"), Preparation and Large map. A raid such as Barrow Deeps opens the same raid from either the Commands or the Dungeons result, and the Raids list's first column now says Raid.
- Each account's saved files are now read by their own reader, so Combined view can no longer mix up characters between accounts, and a refresh that finds a broken or half-written file keeps the previous data on screen instead of showing a partial roster.
- If the window can't redraw after a refresh, it says so in the window with an F5 retry.
- Fixed: changing stat weights while an upgrade search was running could change that search's results, and a finished older search could unlock the buttons or overwrite the note of a newer one.
- Fixed: item names fetched for an older refresh could leak into the current one.
- The README now says Python 3.12 (the version the app is built and tested with).
- Every release build now starts the packaged app and the command-line tool on sample data before publishing, and every push runs the full test suite.

## 1.66.1

- Behind the scenes: quest routing, equipment upgrades, map drawing and journey planning
  moved into small, tested packages. Journey planning is about twice as fast. Empty routes
  and some map layer choices no longer cause errors.

## 1.66.0

- Behind the scenes: each tab now has its own controller, and no window function is longer
  than 100 lines. A new automatic check stops functions and files from growing past their
  current size. Nothing should look different.
- Behind the scenes: the main window code is split into one file per tab, with one owner
  for refreshes and timers. Nothing should look different.
- Ctrl+K search also finds menu commands, tabs, What next and the raids.

## 1.65.0

- What next shows your route as numbered stops in travel order, with up to 10 ranked
  alternative starts you can expand, and "Start the route here" to rebuild the trip from one.
- New Preparation view on Dungeons and Raids: each quest's prerequisite chain, what's done,
  where to pick up the next step, keys and items to bring, and a prep trip. What next offers
  "Prepare for" dungeons near your level.
- Zones shows a recommended hearth for each character, chosen by the most quest XP nearby,
  and says whether moving your hearth saves time.
- Quest rewards that need a raid no longer count as upgrades until the character has access.
- Companion addon 1.13.0 records active raid lockouts at level 60.

## 1.64.0

- Equipment > Preferences: set upgrade preferences for each character and slot. Main hand one-hand or two-hand and weapon types, off hand shield, weapon or held item, armour "heaviest available" (mail from 40 for shamans and hunters, plate from 40 for warriors and paladins), and ranged types. Each is Prefer (non-matching upgrades count for less but still show when clearly better) or Strict (non-matching upgrades are hidden). Upgrades, Where to go, Dungeons, Raids and quest rewards all use them.
- When Altoholic's data is missing, the start window says whether Altoholic is missing, partly installed (naming the missing modules) or has no saves yet, with Open download page and Check again.
- Help > Setup check now starts with "What you can do now": each feature's state, where its data comes from and how to fill any gap, with per-character details.
- Update now checks the downloaded installer against the release's SHA256SUMS before closing the app, and falls back to the download page if anything doesn't match or the installer can't start. Releases now include SHA256SUMS.
- Recipes from different addons are combined per profession, so one addon's list no longer hides another profession's recipes. Crafting profit no longer depends on which character is listed first.
- Items and Market say "no price" instead of 0c, and the Items total shows how many stacks are priced.
- Companion addon 1.12.0: lighter vendor scans while you shop.

## 1.63.0

- Settings, roles, profession plans, stat weights and personal notes now save safely. A failed save no longer wipes the file: your change stays in the window with a warning and a Retry save button, and closing asks before discarding it. A damaged settings file falls back to its last good copy.
- Pressing F5 with What next open now refreshes it with the new data (for example a new level).
- A failed read of one account no longer leaves wrong character names behind.
- Companion addon 1.11.0:
  - An incomplete quest log read no longer clears "done, hand in"; What next says "probably done" until the next full read.
  - Saves your position after a hearth or teleport, when you move between subzones, and when the logout countdown starts, so What next starts where you logged out.
  - Records each character's full completed-quest history from the game, plus each hand-in as it happens. The app uses it alongside Questie's history, so finished quests stay hidden even without Questie's saved file.

## 1.62.1

- Re-release of 1.62.0, whose installer build stopped on a test, with all of
  its changes:
- The app checks the Altoholic install (Altoholic, DataStore and its modules) on
  start and F5, names common mistakes such as nested folders or unextracted zips,
  and offers to open the download page (Data > Check Altoholic installation).
- What next uses Forever's own quest rules from VoidQuest, drops quests that
  can't be taken yet or compete with ones already taken, and links upcoming
  quests to what unlocks them.
- Equipment > Gear sets lists each set's pieces, which ones the character owns
  (equipped, bags, bank or mail) and where the rest come from.
- Maps show live cursor coordinates, and a Large map button opens a zoomable,
  pannable view in the window (right-click drops a pin, click copies coordinates).
- Profession plan steps show each batch's full ingredient needs, use what the
  crafter has in bags, bank and mail first, then say what to mail from alts and
  what to buy, with the nearest seller and cost for vendor items.
- "Learn" lines in profession plans open the trainer (location, Map, fee and
  what they teach) or the recipe's sellers, drops and quests.
- The Gathering map layer can be filtered by Herbs, Ore, Skinning and Lumber,
  following the character's gathering professions by default.
- Links in the details drawer now open from the text under the click, so the
  first click after opening a drawer always works.

## 1.62.0

- The app checks the Altoholic install (Altoholic, DataStore and its modules) on
  start and F5, names common mistakes such as nested folders or unextracted zips,
  and offers to open the download page (Data > Check Altoholic installation).
- What next uses Forever's own quest rules from VoidQuest, drops quests that
  can't be taken yet or compete with ones already taken, and links upcoming
  quests to what unlocks them.
- Equipment > Gear sets lists each set's pieces, which ones the character owns
  (equipped, bags, bank or mail) and where the rest come from.
- Maps show live cursor coordinates, and a Large map button opens a zoomable,
  pannable view in the window (right-click drops a pin, click copies coordinates).
- Profession plan steps show each batch's full ingredient needs, use what the
  crafter has in bags, bank and mail first, then say what to mail from alts and
  what to buy, with the nearest seller and cost for vendor items.
- "Learn" lines in profession plans open the trainer (location, Map, fee and
  what they teach) or the recipe's sellers, drops and quests.
- The Gathering map layer can be filtered by Herbs, Ore, Skinning and Lumber,
  following the character's gathering professions by default.

## 1.61.1

- What next puts finished quests first when their hand-in is a few minutes
  away, instead of leaving them out behind richer stops elsewhere.

## 1.61.0

- Gathering data can grow: tools/make_voidgather.py reviews your own VoidGather gathers and
  guildmates' exported spots, and adds approved ones to the bundled map data
  (docs/voidgather-maintainer.md). Guildmates use the kit in kits/Forever-Gather-Exporter.zip (docs/voidgather-export.md).
- Characters: Parked shows the zone (and town when known), e.g. "Lion's Pride Inn, Goldshire,
  Elwynn Forest"; sorts by zone; hover shows the full place when the column is clipped.
- Legacy: unlisted copies of each challenge are hidden by default ("Show unlisted" brings them back);
  dungeon progress with no recorded credit shows "probably <character>" from dungeon quests, with a reason on hover.
- Maps: your characters appear at their last recorded position on the World map and outdoor maps
  (estimates drawn hollow, "approx."); click a name to select that character.
- Maps: a Layers menu under every map to show or hide labels, level bands, flight points, entrances,
  boats, routes, characters, quest notes and gathering, remembered per map kind.
- Gathering layer: herb and ore spots from VoidGather (MIT), coloured for the selected character's
  Herbalism/Mining, plus your own VoidGather spots if it's installed.
- Levelling history per character: time per level, an estimate to the next level, and Compare alts.

## 1.60.3

- Re-release of 1.60.1, which had no installer because its build stopped on a test. Clicking a link in the details panel now always opens the link under the pointer.

## 1.60.1

- New setting: show the account even when there is only one (View > Settings). It adds the Account column and filter on the Characters tab and the Data > Account menu.

## 1.60.0

- Data > Account now offers Combined (all accounts), which shows every account on this WoW install in one window. The Characters tab gets an Account column and filter, and characters with the same name in two accounts are labelled with their account.
- In Combined, the Legacy tab shows one account at a time, Auctionator prices use the newest scan from any account, and Refresh reloads every account.

## 1.59.0

- Directions no longer suggest hearthing or recalling to the inn a character is already standing in.
- Quest details now show shared tips, checked dates, sources and map links. Personal and shared coordinates improve route planning, starting with Anything of Value.
- Add, edit and remove personal notes and spots in quest details. Use typed coordinates or your last outdoor position.
- Companion addon 1.10.0 records outdoor quest observations for review. Accept individual suggestions into personal notes.
- Share selected notes and review incoming files side by side. Shared notes refresh during update checks when automatic downloads are enabled.

## 1.58.1

- Companion addon 1.9.1: known flight points now keep only the ones a character has learned. Earlier versions saved every flight point on the flight master's map; talk to a flight master on each continent to correct the list.

## 1.58.0

- Click an alert in the Characters table to open its details. Hover to read the full message.
- Companion addon 1.9.0 saves your logout position. What next and directions use it when fresh, or start at the entrance when you log out in an instance.
- Spells to train shows each lesson's cost and the total, with reputation discounts, pet lessons and warlock tomes listed separately (What's Training data, MIT).
- Corrected Engineering stack sizes, moved Nightscape Pants to 210, resolved the trainer price for Black Mageweave Leggings and labelled essence splitting explicitly.

## 1.57.0

- Profession plans show rank and recipe training fees, reagent estimates and
  cost per skill-up, with SkillUp Forever data as an offline fallback for
  prices and recipe sources. Incomplete prices show a subtotal.
- Legacy shows recorded and probable contributors, filters challenges by
  character and groups known objectives before names load. Companion addon
  1.8.0 keeps profession highs and records readable Legacy allocations per
  character.
- What next and the quest log follow character changes without adding extra
  Back entries.
- Search, Equipment filters and Zones controls stay readable at larger text
  sizes, wrapping as the window narrows.

## 1.56.0

- Fixed quest chain links that left the previous quest on screen when its
  reputation rewards included fractions. Chains now mark the current step,
  show up to three linked upgrades per step and the best reward ahead, and a
  quest without full details opens a short summary.
- Directions and What next use recorded flight times, boat, zeppelin and
  Deeprun Tram schedules, public portals, and the teleports a character can
  use. Character details gain Nearest services (inn, bank, trainers, vendors)
  ranked by travel time with a Map link. Travel data from Shortest Path
  Forever (GPL-3), CMaNGOS classic-db and InFlight (MIT).

## 1.55.0

- The update bar now offers to install or update the companion addon on every
  tab. Not now hides it until the next start; after installing, the bar reminds
  you to type /reload in game or log in.

## 1.54.0

- Companion addon 1.7.0 keeps a permanent level history for each character:
  when each level was reached, total played time then, and time spent on the
  level before. Nothing shows it yet; it starts collecting now for a later view.
- Legacy tab: every account Legacy challenge with its points and remaining
  objectives, a shortlist of the quickest points next, and links to the right
  character, map or plan. Update the companion addon to 1.6.0 and log in to
  record progress. Challenge list from Legacy Forever (GPL-3).
- Dungeons and Raids now support formatted run notes and boss cards
  (bold, italics, underline, headings, small text, bullets and clickable web
  links), with editing buttons and Ctrl+B/I/U. Brief strips the formatting
  for game chat, shared strategies keep it, and editors stay reachable in
  short windows.
- Click an alert on Characters or in a character summary to see spells,
  mail, bags or the next profession rank. Open a trainer's map from the
  rank details and use Back to return.
- The update check now runs every time the app starts (it was at most once
  a day), so a new version shows the Update now bar straight away.

## 1.53.0

- Bags & Mail shows letters and attachments alongside bags and bank.
  Click a mail alert, the Mail heading in a character summary or a mail
  count to jump to that mailbox. Item worth includes attachments and
  keeps money in letters separate.

## 1.52.0

- Dungeons and Raids now give Run notes a full page. Jump to Trash on long
  plans or choose a boss to see its map, route and tactics.

## 1.51.0

- When a new version is out, a line under the toolbar offers Update now,
  Not now or Skip this version. Update now downloads and installs it in one
  step (installed copy) or opens the download page (portable copy).
- Select a faction in Reputation & skills to see vendor items by standing,
  what you have unlocked and how far away the next rewards are.
- Open Spells to train from a character to see available spells, the next
  ten levels and a map to a class trainer. Alerts count ready spells.
- Brief no longer selects its text when you pick a boss. Use the new
  Select All button, or Copy.

## 1.50.0

- Pick a character once for Characters, Equipment, Zones, Dungeons, Raids,
  Professions, Reputation and Bags. Everyone views stay local. The app
  remembers your character when it closes.
- What next shows the walks, flights and crossings behind travel times.
  Open a planned stop on its outdoor map to see the route.
- Every boss card in the Default strategies now has abilities to watch and
  advice for Tank, Melee, Ranged and Healer. Brooch-gated Barrow Deeps
  bosses are marked untested.

## 1.49.0

- Estimated routes follow reviewed visiting orders on Journal, matched Game
  and Atlas floors. Authored paths and saved route variants keep their order.
- Map and Strategy identify Journal-authored and estimated Defaults. The
  Excavation Site loop visits Highland Horror before Relic Guardian and
  returns to the entrance. Personal routes are unchanged.

## 1.48.0

- **World map.** In Game style the app no longer draws its own zone outlines
  over the game's art. The two-continent overview now names zones and cities,
  with level ranges when the side panel is wide enough. Each zone's clickable
  area now covers the whole zone, not only its explored patches.
- **Quicker window dragging on Windows.** Moving the window no longer lags.
  While you drag, the app sets its contents aside and Windows slides the
  window's last picture; everything comes back the moment you let go. The
  tabs you aren't looking at are also kept aside until you open them, because
  Windows slowed every move by each control the window holds.

## 1.47.0

- **Default strategies.** Every dungeon and raid now has a full Default set:
  the way through, trash and a card for each boss, written as short summaries
  from several guides, credited and linked. The three gated Barrow Deeps bosses
  list abilities only, as nobody has beaten them yet.

- **Learn, Lead and Brief.** Share assignment slots with a strategy, keep
  five nights of names locally and copy chat lines for a boss or the run.

- **Boss cards.** Open tactics for your role first or switch roles. Existing
  text stays under Other notes. Structured exports use version 3 and older
  strategy files still import. Each card can credit a separate source.

- **Strategy and Loot.** Plan in route order beside a read-only map in
  Dungeons and Raids. Loot keeps the selected boss, portrait and upgrade
  filter. Edit routes on Map and general or trash notes on Strategy.

## 1.46.0

- **Known flight points.** The companion addon (1.5.0) notes which flight
  points each character has learned whenever you open a flight master's map.
  Directions then land only at flight points that character knows (you can
  still learn one on the way and fly on from it), outdoor and entrance maps
  show the ones not learned yet as hollow rings, and What next times trips
  between zones by the same flights, boats and roads instead of a flat
  15 minutes. Until a character has opened a flight map, every flight point
  of their faction counts as known.

- **Read me.** New pictures of the Dungeons tab, a dungeon map, an entrance
  map with directions, the World map and a profession levelling plan, and the
  descriptions now cover finished quests, known flight points, recommended
  zone levels and Atlas entrance maps.

## 1.45.0

- **Entrance map.** Choose the outdoor approach or a bundled Atlas
  entrance sheet with its legend. Each instance remembers its own choice,
  including wings that share a sheet. Interior map settings stay separate.

- **Estimated quest levels.** World map labels use the busiest stretch
  within the full estimate. Hover or read the list for the full band.
  Cities and small samples have no recommended levelling range.

- **Outdoor maps.** Open Zephras Isle from World map or Zones. Clean shows
  airship docks on a coordinate grid where coastline data is missing.
  Stonewrought Dam and Ashenvale Instance open their labelled parent maps.

- **Finished quests in What next.** The companion addon (1.4.0) now notes
  which quests in your log have their objectives done. What next sends you to
  hand those in ("done, hand in to ..."), including dungeon quests you've
  already finished, and keeps unfinished dungeon quests out of the route. The
  character's quest log marks them too. The app offers the addon update on
  the Characters tab.
- **Profession plans no longer ask for mail of items the plan makes itself.**
  Bolts, bars and hides crafted earlier in the route are used before asking
  another character to send them; the old warning is gone.
- **Professions tab tidy-ups.** Picking a profession with no levelling route
  (Cooking, First Aid, gathering skills) says so and disables Show plan instead
  of showing another profession's plan. "Can make" shows a dash when reagents
  weren't recorded (0 means a real shortage), and the help explains training
  ranks and when mail counts.

## 1.44.0

- **World map.** A new way to pick a questing zone: World map (Zones tab or
  View menu) shows both continents, then every zone with its estimated quest
  levels, coloured by fit for the chosen character, with quests and XP left.
  Click a zone to open its Outdoor map; dungeon and raid markers open the
  instance. Works in the Clean, Terrain and Game map styles.

## 1.43.0

- **Profession plans start with what to craft.** Show plan now opens with a
  Steps checklist: each remaining skill range with its recipe, how many to
  make and the reagents for each, marked ready, ready after mail or buying, or
  short. Intermediate crafts (bolts, smelting) and trainer gates appear in
  place, the current step is marked, and the material sections (how far the
  materials go, what to send, vendor, still missing, kept) follow below with
  links to jump between them.

## 1.42.1

- **What next leaves dungeon quests out of the route.** Quests in your log that
  are done inside a dungeon or other instance (such as The Fury Runs Deep in
  The Stockade) no longer pull the route to their hand-in. They're listed
  under "In your log, done inside a dungeon or instance", with a link to each
  dungeon.
- **City dungeon entrances.** Stormwind City, Orgrimmar, Ironforge, Thunder
  Bluff, Darnassus and Undercity now have outdoor maps, so The Stockade and
  Ragefire Chasm show their entrance map and directions.
- **Entrance map with "Everyone shown".** Directions no longer plan for a
  made-up level-1 character: the map asks you to choose a character instead.

## 1.42.0

- **Game maps first.** Unset outdoor, dungeon and raid preferences now favour
  the local game. Saved preferences and individual map choices still take priority.
  The panel explains when it uses another map.
- **Routes on Game floors.** Matching Journal floors supply suggested stops.
  Draw on personal pictures directly. A late Game load keeps route edits and
  imports on the picture you selected.
- **Outdoor approaches.** Neighbouring game maps show behind the destination.
  Cross-zone walks leave space beyond the start, bends and entrance.

## 1.41.1

- **Windows shortcuts.** Start and desktop shortcuts use the executable's crest
  and taskbar identity. Source windows group separately. Re-pin old shortcuts
  once if Windows still shows a blank or duplicate button.

- **Release builds.** Fixed a game map cache check that failed on Windows when
  the program folder was reached by a short or linked path. It stopped the
  1.40.0 and 1.41.0 installers from being built.

## 1.41.0

- **Outdoor and entrance maps.** Open a map from Zones, Dungeons or Raids
  and it follows your selection. Back returns to the previous detail in one step.

- **Strategy sets.** Switch between named dungeon and raid notes, credit a source,
  copy a read-only Default, and share one set at a time. Existing notes open as
  Personal. Imports still accept v1 files and offer to add a new set first.

## 1.40.0

- **Game map pictures.** View cache sizes in Settings > Outdoor maps and clear
  other builds and languages or confirm clearing all cached game pictures.

## 1.39.0

- **Game maps.** Choose the local Forever artwork for outdoor zones and
  entrances, or for supported dungeon and raid floors. Maps load in the
  background and use a separate cache for each build and language.

- **Where to go upgrades compare too.** Clicking an upgrade in a place's details (Equipment
  tab, Where to go) now shows it beside what's worn with the stat-by-stat comparison, as the
  Upgrades list does, instead of the item on its own.
- **Barrow Deeps' Winterspring entrance.** Instances with more than one entrance list them
  all on the entrance map; directions go to the one the character reaches soonest, and
  **show this one** switches. Barrow Deeps now has its Winterspring entrance (49.8, 47.1).

## 1.38.0

- **The app installs and updates the companion addon.** When the game doesn't have the
  Forever Alt Status addon, or has an older one than the app carries, a line at the top of
  the Characters tab says so: click **install it** (or **update to ...**) and it's copied into
  the game's AddOns folder. It only writes into the WoW folder your characters' data comes
  from, never over a linked development copy, and what the addon has recorded is kept.
  **Data > Install companion addon** does the same any time, and **Help > Setup check**
  shows which version is installed. After an update, type `/reload` in game.
- Entrance and outdoor maps pick their style (Clean or Terrain) from a **Map style** list
  above the map, like the dungeon Map page's **Map** list, instead of a link.
- The installer asks whether to make a Start menu entry as well as a desktop shortcut
  (both ticked to start with).

## 1.37.0

- **Pick the map.** The Map page has a **Map** list for each dungeon and raid: the Dungeon
  Journal's map, the Atlas map (now for every dungeon, not just Onyxia's Lair) or your own
  picture. Your pick is remembered per instance, and **View > Settings > Dungeon maps**
  chooses which comes first everywhere. Routes you draw are kept with the map you drew
  them on, so switching never puts a route on the wrong picture. **Use a picture…** is now
  there for every instance.

## 1.36.0

- **Onyxia's Lair has a map.** The Dungeon Journal has no map of it, so the Map page now
  shows the Atlas Team's map (bundled from VoidMap, credited in `data/atlasmaps`), with a
  suggested route from the entrance past each numbered spot and the numbers named under
  the map. Your own picture still wins when you've set one. No addon to install.
- **Portable download.** The zip on the releases page is now called
  **ForeverAltStatus-portable.zip**: the same program as the installer, to unzip and run.

## 1.35.0

- **An installer.** Releases now include **ForeverAltStatus-Setup.exe**: it installs just
  for you (no administrator rights, in `AppData\Local\Programs\Forever Alt Status`), adds a
  Start menu entry (and a desktop shortcut if you like), and appears in Windows' installed
  apps to uninstall. Settings, notes and caches stay beside the program as before and are
  kept through updates and uninstalls. The zip is still there for anyone who prefers it.
- **Bring settings from another copy.** **Data > Bring settings from another copy...**
  copies settings, notes, routes, map pictures and caches from an older unzipped copy.
- **Updates.** **Help > Check for updates** now asks for the latest published release
  (it used to read the code, which can be ahead of a release), and it checks by itself when
  the program starts, once a day (**View > Settings** turns that off). An installed copy
  offers **Help > Install version X...**: it downloads the installer, closes, updates and
  opens again.

## 1.34.0

- **No OpenMap addon needed.** The flight points, boats, zeppelins, place names and terrain the
  entrance and outdoor maps use now come with the app (OpenMap's data, MIT, credited in
  `data/openmap`), so directions work for friends without installing anything more. An
  installed OpenMap is still read first, in case it's newer.
- **Clean maps.** Entrance and outdoor maps are now drawn in a clear, flat style like the
  game's own maps: land and sea, each zone's places outlined, roads, and dark labels. The
  painted terrain is still there: switch with the link under the map or in View > Settings >
  Outdoor maps.

## 1.33.0

- **Your own map picture.** For a dungeon or raid the Dungeon Journal has no interior map of
  (Onyxia's Lair, Scholomance, Barrow Deeps, Hyjal Summit), the Map page has **Use a
  picture…**: pick a map you've saved from a guide or wiki and it's shown on the Map page,
  where you can draw and share routes on it like any other map. The picture is copied into a
  `dungeon-maps` folder beside the program (kept out of the repository) and is never
  uploaded. **Change picture…** and **Remove picture** replace or drop it; your drawn routes
  stay saved.

## 1.32.0

- **Directions to every entrance.** **Entrance map** now says how to get there for the
  character picked on the Dungeons or Raids tab, from where they last logged out or quested:
  which flight points to fly between, which boat or zeppelin to take, and the walk at the end
  (with its compass direction, distance and the places it passes). For example, Onyxia's Lair
  for an Alliance character in Ironforge: fly to Menethil Harbor, take the boat to Theramore,
  then follow the path south-west. When hearthing first is quicker, both ways are shown.
  Flights, boats and zeppelins come from the OpenMap addon, the walking path from the Dungeon
  Journal's walking network; both are read from your AddOns folder. It assumes the character
  knows every flight point of their faction, and the times are rough.
- **Maps you can find your way on.** The entrance and outdoor maps now take in the
  surrounding area and are labelled: the zone and its neighbours (Felwood and Winterspring
  around Mount Hyjal, say), named places, flight points (coloured by faction), boat and
  zeppelin docks with where they go, other dungeon and raid entrances, the entrance itself and
  the walk to it in cyan. Very large zones such as The Barrens zoom in on the entrance.

## 1.31.0

- **Default route.** The Map page's Route list now starts on **Default**: the Dungeon
  Journal's route where it has one, otherwise the traced estimate. Your own routes are listed
  as "Personal: name". Choosing one no longer hides the suggested path when it's empty, and
  choosing Default never touches your drawn stops. Drawing only works on a personal route.
- **Clear this floor** replaces "Back to the suggested route", which deleted the floor's
  drawn stops without asking. It now asks first, and only clears the selected personal route.
- **Share one route.** **Export route…** and **Import route…** on the Map page share a single
  named route across its floors. A route with the same name but different stops arrives with
  a number added; a route for another dungeon or different floor art is refused before
  anything changes. **Export notes + route…** shares the notes and the selected route (just
  the notes when Default is selected).
- **Entrance and outdoor maps** in the details panel: **Entrance map** on Dungeons and Raids,
  **Outdoor map** on Zones. They show the zone, the entrance coordinates and their source, and
  a link to the interactive world map at foreverwowmap.com. With the OpenMap addon installed,
  the zone's terrain is drawn with the entrance marked (read from your AddOns folder; nothing
  is copied or downloaded).

## 1.30.1

- **Raid loot names.** Raid loot from AtlasLoot comes without names, so a boss's loot list
  showed "item 278555" until each item was clicked. Opening a boss now looks up the missing
  names in the background (when automatic downloads are on) and fills them into the list.

## 1.30.0

- **Upgrades that need a weapon moved across.** A weapon is now listed when wearing it
  only pays off by moving the worn weapon to the other hand (for example a main-hand-only
  sword with the old main hand moved to the off hand). The Gain is the best way to wear it;
  the comparison grid still shows the plain slot-for-slot difference.
- **Quest rewards only for those who can get them.** Dungeon upgrades leave out rewards of
  quests for the other faction, another class, unavailable quests and quests already done.
- **Scores follow your settings.** Changing the levels-ahead setting, a role or who's shown
  re-scores the dungeon instead of keeping old results.
- **The journal's own routes.** Where the Dungeon Journal has an authored route (Wailing
  Caverns, Blackrock Depths) the Map page draws it, with a step list that follows floor
  changes and shows the journal's notes (the escort stop, for one). Automatic, Authored,
  Estimated and My route pick which line to show. The traced guess is now worked out in the
  background, so the window doesn't pause the first time a map opens.
- **Named routes.** New route keeps several drawn routes per dungeon (yours, your guild's);
  Export strategy shares the one chosen.
- **Raids tab.** Barrow Deeps, Hyjal Summit and Onyxia's Lair from the Dungeon Journal on
  the Dungeons tab's pages, with Readiness (level, and the Drakefire Amulet for Onyxia) and
  short guides with their source. Raid loot shows where AtlasLoot has it.
- The map's boss list no longer repeats a boss with several spawn points.

## 1.29.4

- **Dungeon loot opens the same comparison everywhere.** Clicking an item in the Bosses
  page's loot list, or a quest reward on the Quests page, now shows it beside what the
  character it suits best is wearing, as the Upgrades page does. In a quest's rewards each
  "upgrade for" name opens the comparison for that character. Items that aren't an upgrade
  for anyone shown still open their plain details.

## 1.29.3

- **Weapons that suit either hand.** In the Dungeons tab, a one-handed weapon that is an
  upgrade for the main hand and the off hand is now compared with both worn weapons. For
  characters who dual wield, a "Ways to wear it" list adds up both hands' points for each
  way of wearing it: in the main hand or the off hand on its own, or in one hand with the
  worn weapon moved to the other (so the new weapon can replace the stronger one and push
  out the weaker). The Gain column uses the best of these.

## 1.29.2

- **Dungeon fit by the recommended levels.** "In range" now means the character's level is
  within the dungeon's recommended levels. Below them but at or above the entry level is
  "can enter", in yellow; above them is grey; too low to enter (or the other faction's
  dungeon) is red; in range is green. The list's tick box is now "In range or can enter".
- **Every point on the level bar is labelled**: the character's name and level above it, and
  "enter", "min" and "max" below it.

## 1.29.1

- **Dungeon upgrades compared with what's worn.** Clicking an upgrade on the Dungeons tab
  (on the Upgrades page or in Overview) shows the upgrade's details, the item worn in that
  slot now, and a stat-by-stat comparison of the two, as the Equipment tab's Compare does.
- **The level bar shows the entry level.** Below the recommended range the bar is drawn in a
  darker colour from the level that can enter, marked "enter N".

## 1.29.0

A redesigned Dungeons tab:

- **Starts from a character.** A roster of characters (class-coloured, with levels) sits above
  a searchable dungeon list with a Fit column. It starts on the character picked in the
  Equipment tab; Everyone shown is still there. The choice survives a refresh.
- **Level band.** The header shows the recommended levels as a green band with the
  character's level marked, and the lowest level that can enter when it's known.
- **Shorter Overview, new Upgrades page.** Overview shows how many upgrades the dungeon has
  for the character and the top three; the new Upgrades page lists them all in a sortable
  table (item, source, character, gain, when).
- **Quest lead-ins step by step.** A quest's chain from the Dungeon Journal is shown as
  numbered steps with quest IDs, who to talk to, the objective and where to hand in, with the
  character's progress at each step. Questie's "requires all" and "requires one of" are
  labelled separately.
- **Boss portraits** from the Dungeon Journal's own art, above each boss's loot.
- **Share a dungeon's strategy.** Export strategy writes one dungeon's notes, boss tactics
  and drawn routes to a file; Import strategy previews what's new and what conflicts, lets you
  keep yours or take theirs, and skips a route whose floor map doesn't match.

## 1.28.1

Fixes from a second verification review:

- **Bags and Items agree on a partly recorded bank.** The bank is now picked tab by tab:
  Baganator's copy for every tab it has recorded (empty slots included), Altoholic's
  for the rest. The Bags tab, the Items tab and `altstatus-cmdline.exe price --holdings`
  all use that one choice, and a bank tab's tooltip says which tab it is and where its
  contents come from.
- **No duplicate goals.** If the same goal was saved under a character's ID and under an
  old name, only one is shown; the other is kept aside in the settings, not deleted.
- **A cleared second role stays cleared**, even if an old name entry still holds one.
- **Faster loading**: Auctionator's data is read about a fifth faster again.

## 1.28.0

Fixes from a verification review (companion addon 1.3.4):

- **Older settings move to the character ID straight away.** Roles, goals, plans and
  kept materials saved under a first name by an older version, or under a full name
  before Altoholic had the character's ID, are moved over when the app opens, while the
  name still points to one character. A goal saved before you made a second character
  with the same first name no longer disappears from Search. If a character has a value
  under both its ID and an old name, the ID's value wins and the old one is kept unused.
- **Unlearned professions take their recipes with them.** When the companion addon has
  seen a profession dropped, an older AltsForever copy no longer brings back its recipes.
- **Recipe lists only grow.** Recipes can't be forgotten one at a time, so if the game
  hands the addon a shortened recipe list (a filter, or still loading), the recipes it
  already knew are kept. A recipe whose reagents couldn't be read stays marked
  incomplete until they are.
- **An old vendor price gives way to the same vendor's new one.** A price saved before
  1.3.0 no longer beats a newer, higher price from that same vendor.
- **An empty bank tab placeholder isn't an empty bank.** Baganator creates a bank tab
  before filling it in; until it does, Altoholic's copy of that bank is used. Bank slots
  also keep their real positions in the Bags tab.
- Each saved file is now parsed once per refresh, whichever readers use it. Mail is still counted as
  tradeable when Baganator doesn't record binding: that's an inference (soulbound items
  can't be mailed), not something the game reports.

## 1.27.1

Companion addon 1.3.3:

- **Profession trainers are recorded on WoW Forever.** Forever's client wants a plain
  on/off when the addon opens up the trainer's filters, and the old call stopped the scan
  with a hidden error, so no trainer was ever saved. A trainer it can't read now says so
  in chat, and `/fas trainer`, typed at a trainer, shows what the game reports there.

## 1.27.0

Companion addon 1.3.0 (copy the new `addon\ForeverAltStatus` folder into AddOns):

- **Unlearned professions disappear.** The addon now notes when it has read the full
  profession list, so a character who drops a profession (even their last one) stops
  showing it, instead of older addons' copies bringing it back.
- **A price for each vendor.** When two vendors sell the same item at different prices, the
  addon keeps both and the app uses the cheapest; `/fas <item ID>` says how many vendors it
  has seen.
- **Recipe lists survive a half-loaded profession window.** If the game hasn't finished
  loading a recipe's reagents, the addon keeps what it read last time instead of saving a
  gap.
- **Time played at this level resets on level-up**, and is asked for again a moment later.

## 1.26.0

- **Settings stay with the right character.** Roles (both of them), goals and profession
  plans and kept materials are now saved against each character's ID from Altoholic, not
  the name shown. If you make a second character with the same first name (both are then
  shown by full name), nothing moves to the wrong one. Older files are moved over the first
  time each setting is saved; a name that could belong to two characters is kept as it
  was rather than guessed.
- **Dungeon notes are never lost on close.** If they can't be saved, closing the window or
  switching account asks first, and leaves everything open if you say no.
- **Goals count gear being worn**: the search panel says "wearing it" when the goal item is
  equipped.

## 1.25.0

Fixes from a second review:

- **The bank is read properly everywhere.** Forever keeps the bank in tabs, and Baganator
  empties its older bank table when tabs take over. The Items tab, the Market tab's Selling
  view, the profession planner and `altstatus-cmdline.exe price --holdings` only looked
  in the old table, so they fell back to Altoholic's copy, which doesn't record soulbound
  items. All of them now read the bank the same way the Bags tab does.
- **Soulbound items are never offered for sale or sent.** Binding is kept per place, so
  a tradeable copy in the bags and a soulbound one in the bank are told apart. Selling
  counts only copies known to be tradeable and shows the rest as "+N?" when their binding
  isn't recorded.
- **Faster loading**: reading the saved files takes about a third less time (more with a
  large Auctionator file).
- **The cheapest listing when last seen** is Auctionator's own last price (it could be a
  copper or two off before).
- **No off-hand upgrades against an unknown main hand**: if the main hand's stats aren't
  known it might be a two-hander, so off-hand items aren't scored until they are.
- **Missing quest history is said so**: when Questie has no quest history for a character,
  the quest panel and Find upgrades say that done quests can't be told apart.

## 1.24.0

- **Search everything** from the box at the top (Ctrl+K): items, quests, recipes (by name
  or spell ID), dungeons and characters, by name or ID (`2589`, `#2589` or an item link's
  `item:2589`). Results open in the details panel.
- **Item details** now say who holds the item and where (bags, bank or mail), and how to
  get it from Questie's data.
- **Goals**: pin an item as a goal for a character from its details. The search panel
  lists every goal and whether that character has it yet.
- **Two roles per character** on the Equipment tab (Elemental and Restoration, say): Find
  upgrades scores both. The 2nd role column shows each item's gain for the second role,
  and items only the second role wants are listed too, with Gain shown as -.

## 1.23.0

A profession planner for the whole account, on the Professions tab:

- **Levelling plan**: pick a character and a profession (Alchemy, Blacksmithing,
  Enchanting, Engineering, Leatherworking or Tailoring) and press Show plan. It follows
  the wow-professions.com Forever guide from the character's rank to their cap, or to 150,
  225 or 300.
- **How far the materials go**, first with the character's own bags, bank and mail, then
  with everything the other characters could send. Ore counts towards bars, and
  intermediates made along the way are reused.
- **What to send, from whom**: whoever holds the most sends it, so there are fewer
  letters. Soulbound items never move. Items waiting in the character's own mailbox are
  listed first ("collect it first"), and items still in someone else's mailbox come last.
- **Shopping list** of vendor items with prices, and what the account still lacks for the
  rest of the route.
- **Keep materials for a character**: every other plan leaves kept materials alone and
  says how far it would go without them. The character it's kept for counts them.
- **Planned professions**: mark a profession a character hasn't learned yet as proposed,
  confirmed or dropped. Once the game shows it learned, that's what counts, and a plan still
  marked proposed offers to confirm it. Every change is kept with its date.
- Plans and kept materials are saved in profession-plan.json beside the program.

## 1.22.0

Clearer about where the data comes from:

- **Bank and mail no longer go missing.** Where Baganator has never seen a character's
  bank or mail, Altoholic's copy is used for just that part, so the Items tab and its
  totals include it. The Items footer names the characters that rely on Altoholic's copy.
- **Help > Setup check** now lists, for each character, whether its bags, bank and mail
  come from Baganator or Altoholic, and the date of the newest auction scan.
- **Market prices say what they are.** The details panel explains each usual price (the
  middle of the cheapest listings over the scan days of the last week, with the dates),
  shows the cheapest listing when the item was last seen, and warns when an item hasn't
  been seen in the last week of scans. Usual prices now count back from the newest scan
  of the whole auction house, not from the item's own last scan.
- **Selling? says what was measured**: "listings move", "some movement" or "no
  movement" in place of yes / slowly / no sign, as Auctionator records listings, not sales.
- **Refresh is faster**: each saved file is read once per refresh instead of once per tab.

## 1.21.0

Fixes from a review of the program:

- **Two characters with the same first name** are no longer merged into one: when a
  first name is shared, both are shown by their full name.
- **Horde Skyborne** are treated as Horde (dungeons, quests, trainers). Only the
  Alliance Skyborne were recognised before.
- **Upgrades are never above the level look-ahead.** An item a character can't wear
  within the levels-ahead setting is no longer offered as an upgrade. On the Dungeons
  tab such drops are listed apart, as "later: Ada at 19".
- **Gear worn whose stats aren't known** is no longer scored as an empty slot (which
  made anything look like an upgrade). That slot is left out until its stats are
  fetched. The Dungeons tab now also reads the stats of what everyone wears. A
  two-hander's percentage is now worked out against both hands it replaces.
- **Dungeon notes are saved when the window closes** and on Refresh, even if typed a
  moment before. If a note can't be saved it is kept and tried again.
- **Without AtlasLoot**, the Zones tab, quest rewards and the rest of Find upgrades
  still work; only dungeon drops are left out, and Find upgrades says so.
- **Soulbound items are left out of the Market tab's Selling view** (where Baganator
  says they're bound), and the Bags tab no longer calls items "not bound" when
  Altoholic simply doesn't record it.
- **Refresh can be pressed again** after it failed on a file the game was still
  writing.
- **Completed quests** are read from Questie's file properly whatever its layout.
- `altstatus-cmdline.exe price --holdings` now honours `--json` and `--csv`.

## 1.20.0

- **The Dungeons tab is now a dungeon journal.** Pick a dungeon from the list on the left
  and browse it on five pages:
  - **Overview**: where the entrance is, who can go (grouped by tank, healer and damage),
    who will soon, and the upgrades in it for each character.
  - **Bosses**: every boss with its level and loot. **Upgrade for** names the characters
    each drop would be an upgrade for, scored like Find upgrades with each one's role,
    and the gain. Under the loot, write your own strategy for the boss.
  - **Quests**: the dungeon's quests with where to pick them up and hand them in, the
    rewards (and who they suit), each character's status (done, in the log, can take it,
    needs a level, after an earlier quest) and the chain of quests that leads to it.
  - **Map**: the map of each floor with the entrance, the bosses (numbered, rare spawns
    in grey, a green ring where there's an upgrade) and the ways between floors. A
    suggested route runs from the entrance past each boss, traced along the corridors
    drawn on the map. Tick **Draw my own route** to click in a route of your own.
  - **Notes**: the way through and tactics for the trash, saved as you type.
- **For:** at the top shows one character's view (their upgrades and quests) instead of
  everyone's.
- Bosses, loot, quests and maps come from the **Dungeon Journal** addon
  (ForeverDungeonJournal), read from your AddOns folder each time; nothing of it is
  copied. Without it the tab uses AtlasLoot's drops and Questie's quests, with no maps.
  Your notes and routes are kept in `dungeon-notes.json` beside the program.

## 1.19.0

- **New Dungeons tab.** Every dungeon (AtlasLoot's list, Forever's own dungeons
  included) with its level range, where its entrance is (Questie), which of your shown
  characters it suits now and who will soon, the upgrades each would get from it, and
  the dungeon quests each can pick up before going in. **Check upgrades for everyone in
  range** runs Find upgrades for each of those characters in turn. Click a dungeon for
  the details: the group by role (tank, healer, damage, from the roles set on the
  Equipment tab), each character's upgrades boss by boss with drop chances, and where
  to pick up each dungeon quest.
- AtlasLoot's Scarlet Monastery Cathedral is no longer called "Quest Rewards - Alliance
  Only".

## 1.18.0

- **Where to learn weapon skills.** Click a character on the Reputation & skills tab for
  their weapon skills in the details panel: the ones trained, and every weapon skill
  their class can use but hasn't learned, each with the nearest weapon masters who
  teach it, where they stand, and the cost. An untrained upgrade on the Equipment tab
  says the same ("Learn Thrown from Bixi Wobblebonk, Ironforge 62.2, 89.6 (10s)").
  Who teaches what comes from Warcraft Tavern's WoW Forever weapon trainer guide;
  where they stand from Questie.
- Forever's weapon changes: rogues can use one-handed axes and druids polearms, so
  upgrades now include them.

## 1.17.0

- **Quest chains are untangled.** Some chains share their first quests with other
  chains (the warrior weapon quests in Elwynn, Darnassus and Dun Morogh all start with
  "one of" three quests), and the chain used to pull every branch into one muddled
  list. Now a quest's chain is just its own line: back through its prerequisites until
  they branch, then on through "next in chain". A step that any one of several quests
  opens says "One of these" and lists them together; optional quests that only send you
  on to a step (breadcrumbs) are marked optional; and the other chains from the same
  start are named underneath ("The same start also leads to Dead-tooth Jack and Grey
  Iron Weapons").
- Wowhead tooltip lines that ran together ("Durability 50 / 50Classes: Warrior") are
  split, and sell prices show in gold, silver and copper.

## 1.16.0

- **Played time stays up to date.** The game only reports time played when asked
  (`/played`), and DataStore keeps the figure from that moment, so the Characters tab
  lagged by a whole session. The companion addon (now 1.2.0) notes the time played
  whenever the game reports it and adds the time since then when you log out; the
  window uses that when it's newer. If nothing has asked within ten seconds of logging
  in, the addon asks once (the game prints the usual "Total time played" line in chat).
  Copy the new addon/ForeverAltStatus folder into your AddOns folder to get it.

## 1.15.0

- **Market: Selling?** Auctionator records what's listed, never what sold, so an item can
  look worth buying from a vendor when its listings just sit there. Above vendor price
  has a new Selling? column, a guess from the last week of scans: "no sign" when the
  cheapest price is exactly the same in every scan (the same listing still waiting for
  a buyer), "yes" when the cheapest price keeps changing and the count listed drops,
  "slowly" in between. Only rows that seem to sell are green, and the details panel
  says the same. It gets better the more often you scan.
- **Hide white items** in Above vendor price leaves out common (white) items, which are
  often listed far above the vendor's price and rarely bought. The tick is remembered.

## 1.14.0

- **Market: click a row for its details panel**, as on the Equipment tab. It shows the
  item's tooltip, its auction prices (usual, last scan, how many listed, the week's
  change), what a vendor pays and charges and where, and for a crafting row the profit,
  the recipe, how to learn it and each shown character's skill. The price chart stays
  under the table.
- Wowhead's sell price is read even when it runs on from the line before ("Max Stack:
  20Sell Price: 4"), so a vendor's price is now known for about a quarter more items,
  and tooltips show it as "Sell price: 4c" on its own line.

## 1.13.0

- **Market: two "below vendor price" views.** **Below sell-to-vendor price** (the old
  Below vendor price) lists items listed for less than a vendor pays: buy them and sell
  them to a vendor. The new **Below buy-from-vendor price** lists items a vendor sells
  that are cheaper at the auction house, with the saving on each and which vendor sells
  them, so if you need one you know to buy it there.

## 1.12.1

- **Below vendor price now only compares with what a vendor pays.** It also listed items
  cheaper at the auction house than a vendor charges (a 99c pattern a vendor sells for
  2s 50c), which isn't a deal to sell back. Those columns are gone; Above vendor price
  covers vendor charges.

## 1.12.0

- **Market: Above vendor price.** A new view lists items a vendor sells that usually
  sell at the auction house for well over the vendor's price, so you can buy them from
  the vendor and sell them on: what the vendor charges, the usual auction price, the
  profit on each after the 5% cut, the markup, and which vendor sells it and where.
  An item shows when it is at least a set markup above the vendor's price (100% to
  start) and makes at least a set profit each (10 silver to start), so cheap items with
  a big ratio but a tiny gain stay out. Change both in View > Settings.
- Vendor prices are only known for vendors visited with the companion addon, so a tick
  box also lists, in grey, items Questie says a vendor sells that would clear the
  minimum profit: a list of vendors worth a visit.
- Changing the Market view now shows the new list's first item in the price chart.

## 1.11.0

- **Market: items listed below a vendor's price.** Rows are green where the cheapest
  auction at the last scan is less than a vendor pays for the item, so buying it and
  selling it to a vendor makes money. A new **Below vendor price** view lists those
  items with the gain on each, plus items listed for less than a vendor sells them for.
  **Selling** has a new **Vendor pays** column, and the price chart's title says what a
  vendor pays. A vendor's price is only known once the item's tooltip has been
  downloaded (or the companion addon has seen it at a vendor).

## 1.10.0

- **Alerts say how to learn the next profession rank.** "Can learn Journeyman now" now
  names the nearest trainer who teaches that rank, with their zone and map position,
  starting from where the character logged out (a "Journeyman Tailor" only teaches up
  to Journeyman, so for Expert it finds an Expert or Artisan trainer). For Cooking,
  First Aid and Fishing, Expert takes a book: the alert names the vendors who sell it
  and where, and its cheapest price on the auction house at the last scan. Artisan
  takes a quest: the alert names the quest and who starts it. The character's summary
  panel shows the same under Professions, with links to the book and the quest.
- Secondary skills' Journeyman rank now says to visit a trainer (it used to say to find
  a book or quest).
## 1.9.0

- **Zones: What next?** A new button plans the next couple of hours of questing as a
  route of stops. Each stop is a group of quests close together in one zone (Questie
  knows where every quest giver, monster and quest object is): the quests already in
  the log, and ones the character can take now. Stops are chosen for the most XP per
  hour, counting your own quest times, travel from where the last stop ended (it
  starts where the character last took or handed in a quest) and a few minutes for
  hand-ins. Quests that lead on to more get extra credit, and so do rewards that beat
  the character's gear. Each quest says who gives it or who to hand it in to, and
  quests more than 2 levels up are marked harder. A few other good places to start
  are listed at the end.
## 1.8.0

- **Zones: how long quests take.** Two new columns, **Hours** (how long the zone's quests
  should take) and **XP/hr** (their XP for that time), so zones can be compared by pace,
  not just by how much XP they hold. The times come from your own characters: Questie
  notes when each quest is taken and handed in, the time between is shared among the
  quests in the log at once, and breaks of 20 minutes or more are left out.
- The quest list shows each quest's **Time** (the usual time it took your characters) and
  **XP/hr**. A "~" means none of them has done that quest yet, so it is your average for
  the zone (or for any quest, if you haven't quested there).
## 1.7.0

- **altstatus-cmdline.exe for the command line.** The download now has altstatus-cmdline.exe beside
  Forever Alt Status.exe: the same program for a command prompt or a script. On its own it
  opens the window; `--table`, `--sort gold`, `--class mage`, `--csv`, `--json` and the
  other table options print every character as a table instead, and
  `altstatus-cmdline.exe price linen` (or `price --top 25`, `price --holdings`) reports
  Auctionator's prices. `altstatus-cmdline.exe --help` lists everything.
- `Get-AltStatus.ps1` works the same way when running from source: with no options it now
  opens the window (it used to print the table); `-Table` or any table option prints it.
- The README starts with the Windows download; running from source comes later.

## 1.6.2

- Market: **Find** works properly. It stopped part-way through the list at a recipe your
  characters could learn that had no name, so most matches never showed. It now matches
  the item, the recipe, the profession, how to learn it and who makes or could learn it,
  and every word you type must match (try "tailoring vendor"). It waits until you pause
  typing instead of redrawing on every key.

## 1.6.1

- How to learn now goes by Questie's database ahead of Skillet's older recipe lists, which
  called some quest rewards and vendor recipes "world drops" (Recipe: Dig Rat Stew is a
  quest reward). A quest reward names the quest, its level, and who gives it and where.

## 1.6.0

- **Trainer recipes say "trainer".** The Forever Alt Status addon now notes everything a
  profession trainer teaches when you open their window, with the skill it needs and the
  fee (update the addon from the `addon` folder). Recipes a trainer was seen teaching show
  "trainer" in How to learn, even where a recipe item also teaches them. What SkillUp
  Forever saw at trainers counts too. Open each profession trainer once to fill this in.
- Made by no longer spills over the Item column when many characters can make something:
  names that don't fit end in "...", and hovering Made by lists them all. Drag the column
  wider to see more.

## 1.5.1

- Fixed: the window could fail to open when Questie had a place with no map position for
  an NPC that drops a recipe item.

## 1.5.0

- **Where to get recipe items.** For a recipe learned from a recipe item, Crafting profit
  now says who sells it, with their side and where they stand (for example, sold by Fritz
  Fizzle (Alliance), Redridge Mountains 10.4, 74.3), or which quest gives it, or what
  drops it. This comes from Questie's database. Vendors your characters' side can use
  are listed first. How to learn says vendor, drop or quest instead of recipe item where
  Questie knows. The vendor's price shows once a character has visited them with the
  Forever Alt Status addon.
- The Profession tooltip starts with the recipe (what it needs, its skill-up levels,
  where it's learned, what it makes and its reagents), then each character's skill.

## 1.4.0

- **Market tooltips.** On Crafting profit, hover over an item for its tooltip, over the
  profession for each character's skill in it and the recipe's colour for them, and over
  How to learn for the recipe: the skill it needs, its skill-up levels, where it's
  learned, what it makes and its reagents. Selling shows the item tooltip.
- **View > Settings...** (Ctrl+,) puts every setting in one window: refreshing when the
  game saves, automatic downloads, armory pictures, Market tooltips and text size.

## 1.3.0

- **Learn levels from SkillUp Forever.** If you have the SkillUp Forever addon, Crafting
  profit uses its recipe data, which comes from Forever's own game files: the skill each
  recipe is learned at, its skill-up colours, the trainer's fee, and the recipe item for
  Forever's own recipes, which used to show **?**. It also adds Forever recipes AtlasLoot
  doesn't list. Help > Setup check lists SkillUp Forever.

## 1.2.2

- Market: **Look it up on wow-forever.gg** (under the table, or right-click a row) opens
  the item on WoW Forever (wow-forever.gg) in your browser, which says where Forever's
  own recipes come from.

## 1.2.1

- Market: Made by shows each character's name in their skill-up colour (orange,
  yellow, green or grey) instead of the colour's name in brackets.

## 1.2.0

- **Crafting profit shows recipes your characters could learn.** Recipes nobody has yet,
  but someone's skill is high enough for, are listed in italics with who could learn
  them and how: from a trainer, or the recipe item and where it comes from (and its
  auction price, if it's up for sale). This comes from AtlasLoot's recipe data. Untick
  **Recipes they could learn** to hide them.
- **Skill-up colours.** Made by shows each character's skill-up colour for the recipe
  (orange, yellow, green or grey), and clicking a row shows the names in those colours.

## 1.1.0

- **Market tab** (needs Auctionator). **Crafting profit** shows everything your
  characters can make that sells at the auction house: what one craft sells for after
  the auction house's 5%, what the reagents cost (the vendor price where a vendor sells
  them), and the profit. **Selling** shows what your characters hold that's worth
  selling, most valuable first. Click any row for a chart of its price and how many were
  listed on each day Auctionator scanned.
- Market prices are each item's usual price over the last week of scans, so one odd
  scan doesn't throw them.

## 1.0.0

The first full release.

- **One folder.** The Windows download is now a folder with `Forever Alt Status.exe`
  in it, not a single file. It starts faster, and virus scanners complain about it
  less. To update, unzip the new download over your old folder: your settings stay.
- **Help > Report a problem...** opens a new problem report on GitHub with your version
  already filled in. If something went wrong, the newest entry from the error log is
  added too, so look it over before you send it.
- Release notes (this file) now come with each download.

## 0.23.0

- **The Forever Alt Status addon** (in the `addon` folder) replaces VendorPrices. Along
  with vendor prices, it notes each character's weapon, armour and Defense skills, and
  every recipe they've learned, with its reagents, colour and what it makes. It's read
  first, ahead of every other addon. Prices VendorPrices already saved are still read,
  so you can remove VendorPrices.
- Help > Setup check has a Recipes column, and lists VendorPrices only if you have it.

## 0.22.0

- **Altoholic is enough.** Professions, recipes, reputations, bags and bank all come
  from Altoholic now. AltsForever and Baganator are optional extras.
- Recipe names, reagents and colours come from Skillet for characters the companion
  addon hasn't seen yet.

## 0.21.0

- **Choose your WoW folder in the window.** If the program can't find WoW Forever, it
  asks. Data > Choose WoW folder... changes it later, and Data > Account switches
  between accounts.
- **Help > Setup check** shows which addons were found and which characters have saved
  data for each tab. It opens by itself the first time.
- A tab with nothing to show says which addon it needs.
- Help > About shows the version and where the program keeps its files.

## 0.20.4

- The download's Read Me is a PDF.

## 0.20.3

- The download comes with a Read Me for the program, not for the scripts.

## 0.20.2

- The Equipment tab explains why a character has no picture: Blizzard's armory only
  has characters from level 10.

## 0.20.0

- Dark menu bar, an error log (Help > Open the error log), Help > Check for updates,
  and a Windows program that needs no Python.

## 0.19.0

- Reputation for one character, bag highlighting, sorting and worth, item names
  without going online, and editable stat weights.

## 0.18.0

- Text size (View menu), refresh when new data is saved, Items grouping and mail days.

## 0.17.0

- Characters tab alerts and summary panel, quest log, and class colours.
