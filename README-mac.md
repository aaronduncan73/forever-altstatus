# Forever Alt Status for Mac

## Getting started

1. Open the disk image and drag **Forever Alt Status** to **Applications**.
   It runs on Apple silicon and Intel Macs.
2. Open it. The program isn't registered with Apple, so the first time your Mac
   may refuse. Choose **Done**, not Move to Trash, then open **System Settings >
   Privacy & Security**, scroll down and choose **Open Anyway**. **Open Anyway** shows
   for about an hour after a try. Updates made with **Update now** shouldn't need this again.
3. Until it knows a character, it shows three steps and ticks them off by itself: it finds the game, offers
   the download page of the Altoholic addon, and waits until you have logged one character in and out.
   If it doesn't find the game, choose **Choose folder…** and pick your
   **World of Warcraft** folder (usually in Applications). A copy of that folder from
   another computer works too: the program only needs `_forever_/WTF` and
   `_forever_/Interface/AddOns` from it.

Only Altoholic is required. **Help > Setup check** in the program says which other addons would help, and
for what. They are also listed at https://github.com/aaronduncan73/forever-altstatus.

## Good to know

- Your settings, notes and pictures are kept in
  `~/Library/Application Support/Forever Alt Status`. In Finder, choose **Go > Go to
  Folder...** and paste that. Updating the app leaves them alone.
- **Data > Bring settings from another copy...** copies settings, notes and pictures
  from a folder, such as one copied from a Windows computer.
- **Updates:** when a new version is out, **Update now** downloads and checks it, closes
  the program, puts the new one in its place and opens it. If the new one doesn't open, the old
  one comes back. For this the app has to be in
  **Applications**, not run from the disk image. If your Mac says the app was prevented from
  modifying apps, allow it in **System Settings > Privacy & Security > App Management** and try again.
  **Open the download page** still works too: drag the new app over the old one.
- Cmd works wherever these notes say Ctrl. Right-click, two-finger click and
  Control-click all open the same menus.
- Map pictures from the game itself need the game installed on the same Mac.
  Without it the maps are drawn by the program instead.

## Removing it

Move the app from **Applications** to the Trash. Your settings and notes stay in the folder above, in case you
install it again; delete that too if you don't want them. The program's addon is the folder
`_forever_/Interface/AddOns/ForeverAltStatus` in your World of Warcraft folder.
