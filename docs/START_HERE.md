# START HERE: SOFTDRINK 2K28 and 2K5 Mod Studio, step by step

Prepared by Claude.

This page is for people who have never modded a game. It takes you from nothing to playing the SOFTDRINK 2K28 disc in xemu, then
shows how to add your own roster, keep an old franchise, and where to ask for help. On
Windows and macOS you need no terminal. On Linux and the Steam Deck you type a few lines (section 1).

SOFTDRINK 2K28 is an unofficial fan project for ESPN NFL 2K5 (USA, original Xbox). It is not affiliated with or endorsed by the NFL,
the NFLPA, ESPN, 2K or any team. The tools and the pack contain no game data: you bring your own disc.

## 1. What you need

1. **Your own ESPN NFL 2K5 (USA, Xbox) disc image**, dumped from a disc you own. It should be an untouched dump in one image
   file (an `.iso` or `.xiso`). A raw (redump) dump, an untrimmed image and a rebuilt ("repacked") image all install SOFTDRINK
   fine. A disc someone else already modded will be refused. If the Studio says so, start again from a clean dump.
   - **Install SOFTDRINK 2K28 needs an image file.** If your dump is an extracted ("HDD ready") game folder, turn the folder
     into an xiso first (for example with extract-xiso), then pick that file.
   - Pick the image file itself, not a shortcut or symbolic link to it. A symbolic link is refused.
2. **2K5 Mod Studio**, the free editor. Download it from the
   [Studio releases](https://github.com/cruuz/2k-football-mod-tools/releases) (use the newest one at the top of the list; it
   may be marked Pre-release). On the release page open
   **Assets** and download the release file. Do **not** use the green **Code > Download ZIP** button: that downloads the source
   code, not the ready-to-run Studio.
   - Windows: run `2K5-Mod-Studio-*-Setup.exe`, then open 2K5 Mod Studio from the Start Menu. The Setup includes Python, so you
     do not install anything else.
   - macOS: first install Python 3.11, 3.12 or 3.13 from [python.org](https://www.python.org/downloads/macos/). Then extract the
     archive and double-click `2K5-Mod-Studio.command` (the first time, right-click it and choose Open). The first start sets up
     the Studio's packages and needs the internet.
     macOS has no bundled disc extractor, so point the Studio at an already-extracted game folder if it asks. That works for
     Build & Share; Install SOFTDRINK 2K28 still needs an image file (see item 1).
   - Linux and Steam Deck (Desktop Mode): open a terminal (Konsole on a Steam Deck) and type these lines, one after the other:

     ```bash
     cd ~/Downloads
     tar -xzf "$(ls 2K5-Mod-Studio-*.tar.gz | sort -V | tail -n 1)"
     cd "$(ls -d 2K5-Mod-Studio-*/ | sort -V | tail -n 1)"
     ./2K5-Mod-Studio.sh --setup
     ./2K5-Mod-Studio.sh
     ```

     The first line goes to the folder with the download. Is yours in another folder? Then put that folder there. The next two
     unpack the newest archive and go into its folder. The setup is needed once and needs the internet. After that, go to the
     same folder and type only the last line to open the Studio.
     "No such file or directory" means that the terminal is not in the Studio's folder: start again with the first line.
     Python 3.11, 3.12 or 3.13 must be installed. When your Linux needs a few system packages (a fresh Ubuntu or Mint does), the
     setup shows the one line that installs them. If setup
     says your Python is not supported (3.14 or newer), the
     [FAQ](mod_editor/2k5_mod_studio_faq.md#linux-setup-says-my-python-version-is-not-supported) has a no-root fix.

   If you already downloaded the source ZIP, see [If you downloaded the source ZIP](#if-you-downloaded-the-source-zip) below.

3. **The SOFTDRINK 2K28 v0.10.1 game patch.** The Studio downloads it for you (about 2 GB for Full, 1.5 GB for LITE). You choose
   one of two editions. **Full (128 MB, recommended)** is the complete game, for xemu at 128 MiB. It also
   starts in xbased with Console memory set to 128 MB (debug kit). **LITE (64 MB)**, the file with 64MB in its name, is for
   xbased at 64 MB, an original Xbox or an Android emulator. A franchise of the Full edition may show as
   Damaged at 64 MiB. Keep the save and open it on the Full edition. You can also download the `.2k5patch` file
   yourself and give it to the Studio exactly as downloaded. [Full and LITE](https://github.com/cruuz/softdrink-2k28/releases/tag/v0.10.1)
4. **xemu**, the original Xbox emulator, from [xemu.app](https://xemu.app). xemu needs its own BIOS files, which neither this project
   nor the Studio supplies. See [xemu's required-files guide](https://xemu.app/docs/required-files/).
5. **Free disk space** for the new disc image. The finished SOFTDRINK disc is roughly 7 GB, so keep at least 10 GB free on
   the drive where the new image goes, plus 2 GB for the download. The Studio shows both numbers before it starts. That is for **Install SOFTDRINK 2K28**. Building
   the full disc yourself on the Build tab needs about 35 GB free for a while; the Studio checks this before it starts.
   After such a build about 11 GB of the Studio's own files stay in your user folder (on Windows usually on C:), so the next
   build is much faster. To get that space back, open **Disk space the Studio uses** on the Build tab, below **Make my disc**, and
   press **Remove these files**. Your projects and discs stay.

### If you downloaded the source ZIP

The green **Code > Download ZIP** button on the repository page downloads the source code. You can still use it, but the first
run has to install the Studio packages:

1. Extract the ZIP. A folder inside a folder with the same name is fine; the launcher works from wherever `2K5-Mod-Studio.bat`
   sits.
2. Install 64-bit Python 3.12 from [python.org](https://www.python.org/downloads/windows/) and tick **Add python.exe to PATH**
   during setup. Skip this if `py -3.12 --version` already works.
3. Double-click `2K5-Mod-Studio.bat`. The first run creates a private `.venv` beside the launcher and installs the pinned
   packages (about 110 MB to download, about 400 MB on disk). It also downloads the reviewed data files the Studio needs
   from the same release (about 65 MB). Later runs start immediately. To repair the private runtime, run
   `2K5-Mod-Studio.bat --setup`.

No administrator rights are needed. If the launcher says Python was not found, install it from the address it prints and run
the same file again. If the package install fails, check the internet connection and run the same file again; it is safe to
repeat.

## 2. Install SOFTDRINK 2K28 (one-click path)

1. Open 2K5 Mod Studio.
2. On **Home** press **Install SOFTDRINK 2K28** and choose your untouched NFL 2K5 disc image.
3. Leave **Full** selected, or choose **LITE**. The page shows what is downloaded, from where, how large it is, where it is saved
   and where the new disc goes. **Change…** picks another place.
4. Press **Download and install**. You see the megabytes and the time left. After **Cancel** or a lost connection, press the
   button again and the download goes on where it stopped.
5. Wait for **Your disc is ready**. The page shows the new file, opens its folder and lists the settings xemu needs. The Studio
   checks the download and everything it writes. Your original image is never changed.

Already have the `.2k5patch` file? Press **I already have the SOFTDRINK download** and choose it. A file in your Downloads folder is
found by itself and not loaded again.

For every new SOFTDRINK version, start again from your original untouched image, not from the previous SOFTDRINK disc. The new
jersey fabric needs the original game disc as the base; building on top of an older beta keeps the old jerseys and says so.

## 3. Point xemu at the disc

1. Open **Machine → Settings → System** in xemu. For the Full edition, set **System Memory** to **128 MiB** and
   choose the **Complex 4627** BIOS image as the **Flash ROM**. For the LITE edition (`64MB` in its name), set the memory to
   **64 MiB**. Quit and reopen xemu after changing either setting.
2. In xemu choose **Machine, Load Disc** and select the new image. (Or click **Play latest disc in xemu** in the Studio.)
3. If the picture looks grainy, try **View, Int. Resolution Scale, 2x**.
4. Start the game. If xemu stays on the Xbox logo or goes black after a reset, close it and start it again. The original game
   does this too.

More detail: [recommended xemu settings](mod_editor/recommended_xemu_settings.md).

## 4. Start a new franchise

SOFTDRINK's players and depth charts live on the disc: those of December 26, 2026 with the injuries of that day in Full, those of
December 24, 2026 in LITE. A game or save you made earlier keeps its own old players. For beta 81 start a new franchise: rosters, injuries, faces, hair, gear and league history are set up when a
franchise begins.

1. Start the new disc. Its players are there from the start, so there is no roster to load. Only if you loaded a saved roster in
   the game, go back to the disc's players first: **Features, Roster Manager, Reset Roster**.
2. Start a **fresh franchise** (or a Quick Game, which uses the same players).

The Crib is now the **Trophy Room** only: bought items no longer open, and furniture you placed stays as decoration. Cheats, celebrations,
nine celebrity teams and the bonus stadiums are open from the start in both editions; we have played them only in Full (to keep
the whole Crib on a disc you build yourself, see [the FAQ](mod_editor/2k5_mod_studio_faq.md#can-i-keep-the-whole-crib-with-its-shops)). In a
franchise of the Full edition, the Front Office **Player Progress** row shows your team's rating changes this season (press the Black button on
that screen to step back through last week, 2 weeks ago and so on, up to 8 weeks); an older save starts a fresh history the
first time it loads.

If you see 2004 rosters, check which image xemu loaded. Install the patch on your untouched game image, load the new
image in xemu and start a fresh franchise. Use 128 MiB for the Full edition or 64 MiB for the LITE edition.

## 5. Keep an existing franchise (Franchise, Upgrade)

We recommend a new franchise for beta 81. A franchise started in an older version will not have everything and may not work
correctly. If you still want to load one, copy the save first. In the Full edition, then turn **Auto Save** off in Coach's Desk,
Options, Franchise Options before you play or simulate. LITE has no Auto Save.
Leave about 25 free blocks on the drive or memory unit you save to, because an older franchise takes more room when the Full
edition saves it. If there is too little room, the game says so and keeps your old save.

A franchise saved on an older build keeps its old coaches, years pro, hair styles (if it was started before the disc had
them), award history and free agent pool. To bring parts of it up to date:

1. Copy your franchise save somewhere safe first.
2. In the Studio open **Rosters** (the star page in the sidebar), then **Open Xbox save...** and choose the save. An Action Replay
   `.zip`, an extracted save folder, or a loose `SAVEGAME.DAT` with its `EXTRA` file beside it all work.
3. A franchise save shows the **Franchise** page. Choose **Upgrade franchise save to the current build**. If it tells you to write your
   edits to a save copy and reload it first, do that.
4. Click **Choose disc...** and pick your current SOFTDRINK disc.
5. Click **Preview upgrade** and read it. It lists coach bodies and pictures, corrected years pro, playbook fields, restored
   team history, hair styles taken from the disc (styles you set yourself are kept), award history (Pro Bowls and other
   honors), and the new free agents, which also moves the save to the bigger SOFTDRINK roster. LITE shows such a save as
   Damaged, so keep playing it on the Full edition. Your source save is not touched.
6. Click **Write signed copy**. It writes a new save beside the original, with the name you chose. Load that copy where you keep
   your xemu saves, and keep the original as a backup.

The upgrade does not change your season progress, contracts or stats. It only works on SOFTDRINK 2026 franchises. If it refuses, it says why.

The upgrade also writes the disc's Super Bowl history into the save (the champions page of the Player Card; seasons the game
already recorded in your franchise stay), adds the draft-class player records of the bigger roster file (this works whether or
not the new game has already saved your franchise), and, with the box under **New save folder** ticked, takes the disc's
default game settings (7 minute quarters, 15 minute Sim. Quarter Length, Chop Block on) into the franchise, but only for
settings that still hold the old values of 5 minutes, 5 minutes and Off. A setting you changed yourself is kept, and the
preview lists it. When the disc carries the 2026 coach data, the upgrade also gives each head coach the disc's ratings,
play-calling habits and generic announcer line, again only where your franchise still has the older value: a rating or habit
you changed yourself is kept.

The upgrade does not change player ratings, colleges, announcer names, name suffixes or equipment. A franchise keeps its own
roster copy, so those need a new franchise. Without the upgrade an old save keeps the old free agent pool.
Saves made with the 16 reserves option (724,140 bytes) do not load on the bigger-roster disc, and the upgrade cannot move them.

### Your saved settings profile (Gameplay, Saves & Sliders)

If you have played an older version, the game loads your saved settings and they win over the new defaults (7 minute quarters,
Custom difficulty, new sliders). The simple way to get the new defaults, inside the game: **Options, Load/Save, Delete**, choose the
save with the type **Settings**, **Yes, OK**, then restart the game. Your profile, franchises and team saves stay. Other things saved
in that file, such as volumes, go back to normal.

To keep your own settings instead: **Options, Difficulty: Custom**, and **Fumble** two steps to the right (55). **Game Options: Quarter
Length 7 Minutes. Penalties: Chop Block On.** Then **Load/Save, Save Settings**.

You can also change a saved file in the Studio. Open **Gameplay**, then **Saves & Sliders**,
choose your disc's `default.xbe` and your `SAVEGAME.DAT` (Settings1 or a franchise), look at the **Game defaults** table and
make a signed copy. Settings that still hold the old values are ticked; ones you changed yourself are not, and you can tick
them to replace them. Put the new `SAVEGAME.DAT` and `EXTRA` back together. Do this for the Settings save and for each
franchise you want: from the game's code, each franchise keeps its own copy of these settings. We have not tried that part in the game.

## 6. Add or change your own roster

Your changes go into a new disc. They do not change a save you already have. The new disc is a second file of the same size, so
keep room for it (Full about 7.3 GB, LITE about 6.1 GB).

1. Make your SOFTDRINK 2K28 disc first (**Home**, **Install SOFTDRINK 2K28**).
2. Open **Rosters** in the sidebar (press **Customize** first if you only see Home), then press **Open disc roster...** and
   choose that finished disc. You now see the 2026 rosters.
3. Make your changes. Pick a team on the left, a player in the middle, and change names, numbers, positions and ratings on the
   cards on the right. The depth chart is the order of the list; use **Move up** and **Move down**.
4. Press **Save disc copy...** and choose a new file name.
5. Load the new disc and start a fresh franchise.

If you also want your own art or options: on **Home** press **Customize**, then **SOFTDRINK 2K28 (recommended)** under
**Starting point**. Make your choices, leave **Include exported Rosters edits** as it is, and press **Make my disc**. Then do
steps 2 to 5 on that finished disc.

Don't use **Export roster edits (.json)...** to bring your changes into a new build. Your file would take the place of the 2026
rosters.

Notes: **Check my rosters...** on the same page looks for problems before you save. A save can override the disc roster, so test
with a fresh franchise. To use the roster inside one of your saves on a new disc, there is **Use this save's roster on the
disc...** (marked experimental).

## 7. Common settings

- **Extra point distance.** The Studio cannot set a custom distance. In SOFTDRINK 2K28 extra points are snapped from the 15,
  and that is fixed. It comes from one on/off option, **Modern kick spots & kicking power**, and the only other choice is the
  original game's spot, the 2. That option controls four things together: kickoffs from the 35 instead of the 30, touchbacks on
  kickoffs to the 35 instead of the 20 (punts and safety kicks keep the original 20), extra points from the 15 instead of the 2
  (two-point tries stay at the 2), and a longer field goal range for strong kickers (about 65 to 69 yards for a 99 kicker).
  The Full edition also turns on **Dynamic kickoff alignment** (kickoff coverage and return line-ups) and **Dynamic kickoff** (nobody
  moves until the ball comes down, a landing zone, CPU kicks and touchbacks to the 35), which are built for the 35-yard tee.
  To go back to the original extra point spot:
  1. On **Home** press **Customize**. Under **Starting point** press **SOFTDRINK 2K28 (recommended)**.
  2. Untick **Dynamic kickoff: ready stance and close blocks**. Do this first: while it is ticked, a build switches
     **Modern kick spots & kicking power** back on by itself.
  3. Untick **Dynamic kickoff alignment**, and untick **Modern kick spots & kicking power**.
  4. Optional: tick **More kicking power; keep 2004 kick spots** to keep the longer field goals with the original spots. You
     cannot tick this and Modern kick spots together.
  5. Make my disc. This puts the extra point back at the 2, and also puts kickoffs back to the 30 and kickoff touchbacks back to
     the 20, with the original kickoff set-ups.
  **SOFTDRINK 2K28 (recommended)** loads the selected edition's roster, artwork, team playbooks and build settings; **Customize** alone
  loads no rosters. Give your edited disc
  a new filename and play a game to check the changes you chose. To change players, use section 6 on the finished disc. [SOFTDRINK release sources and command-line examples](https://github.com/cruuz/softdrink-2k28/tree/v0.10.1)
- **Choose what a build changes.** In **Build & Share** choose a starting point, read the list of changes, then **Make my disc**.
  **SOFTDRINK 2K28 (recommended)** starts with everything in the release checked, and you can uncheck or change anything. Basic,
  Advanced and Experimental do not add the SOFTDRINK 2K28 rosters, uniforms and stadiums.
- **Play clock.** **Accelerated clock** and **Minimum Play Clock Time** are in Gameplay, Game Fixes. The Full edition has the
  accelerated clock on with a 20 second minimum; LITE keeps it off. Its runoff stops at 2:00 in the second quarter, fourth quarter and overtime.
- **Memory.** Match xemu to the edition you installed. **Full (128 MB)**, v0.10.1, is the complete game and the one we recommend.
  **LITE (64 MB)**, also v0.10.1, is for xbased at 64 MB, an original Xbox or Android. It fits the 2026 teams into the original game’s
  roster space, has fewer free agents and leaves out the options that need more memory. The repaired draft, the real salary cap,
  trades through week 9 and the calendar for 128 seasons are in LITE too. Customize uses the selected pack’s edition. To convert a project, choose a different memory
  target under **Build for** before opening Customize. We have not tested LITE on a
  physical Xbox or on Android. [What LITE leaves out](mod_editor/2k5_mod_studio_faq.md#what-is-the-difference-between-full-and-lite)

## 8. If something goes wrong

- Build failed: in **Build & Share** click **Copy Build summary** and paste it, with the first error line, when you ask for
  help. The Studio also refuses some common first-run mistakes before it starts: **Make my disc** with nothing ticked (it
  points you to **Install SOFTDRINK 2K28**), an output folder inside OneDrive on Windows (use a plain folder such as
  `C:\2K5`), too little free space (the message says how much is free and how much the build needs; a full SOFTDRINK build
  takes about 35 GB for a while), and a source that is neither an untouched retail dump nor a SOFTDRINK disc (choose your clean, unmodified USA retail ISO).
- The game will not start: go through the checklist in the FAQ,
  [The game will not start. What should I check?](mod_editor/2k5_mod_studio_faq.md#the-game-will-not-start-what-should-i-check)
  (memory, BIOS, the right disc, folders). Both `.iso` and `.xiso` files are fine; for xemu end the name in `.iso`.
- Freeze or crash in the game: say what you were doing (mode, teams, stadium, play), your Studio version, the SOFTDRINK pack
  version, your xemu version and memory setting, and where it stopped. A screenshot or short clip helps most.
- Check the [FAQ](mod_editor/2k5_mod_studio_faq.md) first; it covers installing, freezes and common questions.

## 9. Where to report bugs and ask questions

- **Help → Report a bug…** opens the [Studio issue tracker](https://github.com/cruuz/2k-football-mod-tools/issues). For a game-pack problem, use the [SOFTDRINK issue tracker](https://github.com/cruuz/softdrink-2k28/issues).
- The community Discord: <https://discord.gg/FkNSKRAKch> (also **Help → Join the Discord…** in both Studios). The invite opens **#2k5-help**; post bugs in **#2k5-bugs**.
- Security problems: see [SECURITY.md](../SECURITY.md).

## 10. More reading

- [Install SOFTDRINK 2K28 in 5 steps](mod_editor/install_softdrink_2k28.md)
- [2K5 Mod Studio getting started](mod_editor/2k5_mod_studio_getting_started.md) (every page and option)
- [Franchise save notes](mod_editor/franchise_save.md)
