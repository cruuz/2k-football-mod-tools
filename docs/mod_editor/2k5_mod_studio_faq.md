# 2K5 Mod Studio FAQ, beta 81.1

To play SOFTDRINK 2K28 v0.10.1, follow the five-step installation guide. To build your own mod, start with the Studio walkthrough. [Install the game](install_softdrink_2k28.md) · [Getting Started in Studio](2k5_mod_studio_getting_started.md)

## Quick tips from beta 81 players

- **Steam Deck:** quit xemu from its own menu. Leaving with the Steam button or shutting the Deck down can damage the MyNFL save.
- **AMD graphics card, or a choppy picture in xemu:** try xbased. One player went from 20 to 30 frames a second to smooth.
- **Black screen at the start:** Full needs 128 MB. In xemu: Machine, Settings, System, System Memory **128 MiB** and Flash ROM
  **Complex 4627**, then close xemu and open it again. In xbased: Settings, System, Console memory **128**.
- **Sprint:** tap A for speed.
- **MyNFL will not start the regular season because your club is over the salary cap:** release or trade in Front Office until you
  are under the cap, then press **Start Season** again.

## Which studio and emulator do I need?

**ESPN NFL 2K5** is the original Xbox game: use **2K5 Mod Studio** and **xemu**.
**All-Pro Football 2K8** is the Xbox 360 game: use its separate studio and **Xenia**.
Both studios need your own game dump. Neither includes a game or emulator.

## Should my game file end in .iso or .xiso?

Both are the same kind of file: an Xbox disc image of your own ESPN NFL 2K5 (USA) disc. The ending is only a label, but
end the name in **.iso** for xemu, because xemu's Load Disc window looks for `.iso` files. A name like
`SOFTDRINK 2K28.xiso.iso` is on purpose: the `.xiso` part says it is an xiso (the layout xemu needs) and the `.iso` at the end
is what xemu looks for. The Studio opens `.iso`, `.xiso` and `.img` files and reads what is inside, not the ending. If xemu does
not show a file that ends only in `.xiso`, rename it to end in `.iso`. Renaming changes nothing inside the file.

These are not disc images, so they will not work: a folder of game files (Install SOFTDRINK 2K28 needs one image file, see
[Start here](../START_HERE.md)), a zip or 7z file, a `.cue` and `.bin` pair, a shortcut or symbolic link, and compressed
formats such as `.chd` (xemu cannot load them). A full dump of the whole disc (about 7 GB, with a video part in front of the
game part, often called a redump image) installs SOFTDRINK 2K28 fine, but xemu cannot load that raw form itself. Always
load the new disc the Studio saves in xemu, not your raw dump.

## I have no disc drive. How do I get the game file?

You need a way to read your own disc. Nobody in this project can send you a game file or a link to one, and neither the
Studio nor xemu includes a game. A normal computer DVD drive usually cannot make a usable Xbox dump by itself. xemu's own
guide, [Disc Images](https://xemu.app/docs/disc-images/), names two ways to back up a disc you own: copy the game files
over your network from a real Xbox that runs a custom dashboard, or use a special reflashed DVD drive and the Redump dumping
guide. If you have neither a drive nor a modified Xbox, you cannot make the file yourself. Once you have the files, the same
guide shows how to turn them into one image file.

## How do I make the picture sharper?

That is an xemu setting, not a Studio option. In xemu choose **View**, then **Int. Resolution Scale**, then **2x**. Try
**3x** if the game stays smooth, and go back down if it slows. Making the xemu window bigger does not make the game sharper:
the window only stretches the same picture, while the scale makes xemu draw more pixels, so a higher scale needs a stronger
graphics card. See [recommended xemu settings](recommended_xemu_settings.md) and xemu's own
[FAQ](https://xemu.app/docs/faq/).

## The game will not start. What should I check?

Go through this list in order. Most start-up problems are an xemu setup problem, not the disc.

1. **Does the original game start?** Load your untouched retail disc image in the same xemu. If that does not start either,
   the problem is xemu's own setup, and nothing in the Studio will fix it. xemu needs its own boot ROM, BIOS and hard disk
   image: see xemu's [required files](https://xemu.app/docs/required-files/).
2. **Memory.** For the Full edition, select **Machine → Settings → System → System Memory → 128 MiB**. For the LITE edition (`64MB` in its name), select **64 MiB**. Quit and reopen xemu after a change.
3. **BIOS.** The Full edition's memory patch runs on kernel 4627. Select your **COMPLEX 4627** under **Flash ROM (BIOS)**. If the startup check stops the game, its screen shows the detected kernel and a code. The LITE edition omits those checks. xemu still needs its own compatible firmware.
4. **The right disc.** In xemu choose **Machine**, then **Load Disc**, and pick the new disc the Studio saved, not your
   original and not an older SOFTDRINK disc. It must be the whole image file, not a shortcut, a zip or a folder.
5. **Paths and folders.** Keep the disc image and xemu's files (BIOS, boot ROM, hard disk image) in plain folders you can read
   and write, such as `C:\2K5` on Windows, not in a folder that OneDrive or another service syncs. xemu remembers where each
   file was when you chose it: if you moved or renamed one, choose it again. Keep at least 10 GB free where the new disc is
   saved.
6. **Stuck on the Xbox logo?** Quit xemu completely, not just the game, open it again and load the disc again.
7. **Still stuck?** Ask in the Discord (<https://discord.gg/FkNSKRAKch>) and say your Studio version, the SOFTDRINK pack version, your xemu version, the
   memory setting, the BIOS name and exactly where it stops (Xbox logo, black screen, a message), with a screenshot. For a disc
   you built yourself, also post **Copy Build summary**.

## What is the difference between Full and LITE?

**Full (128 MB)** is the complete build and the one we recommend: xemu set to 128 MiB with the Complex 4627 BIOS.
**LITE (64 MB)** is for machines with the original 64 MB of memory: xbased at 64 MB, an original Xbox or an Android emulator. LITE leaves out:

- the 4,096-player roster (LITE has the 2026 teams in the original roster size)
- 16 reserves per team and extra created teams
- modern injured reserve
- Team History and records from your own seasons
- CPU team building and the Front Office setting that keeps Auto Sign off
- the new CPU quarterback, line play and ball carrier rules, and easier running for you
- the rookie rating caps
- the Existing Injuries setting and Auto Save On for a new MyNFL
- trades with three players and three picks a side
- quarterback injuries in simulated games
- the gadget receiver and the backfield cards
- Guardian Caps, helmet side numbers and modern jersey numbers
- the modern officials
- real stadium sounds and the 2006 Seamen crowd
- the indoor practice hall with rain now and then, and the 2-Minute Drill
- the finer rain and snow, and snow that builds up on the field
- the play call screen, last play card, pause menu, play art, field messages, player marks and audible panel in the broadcast look
- the new pages of MyNFL, rosters, the player card, create, NFL Moments, GameCast, SportsCenter, loading and the VIP and Coach Profile, and the scores under the scorebar
- the main menu over its film
- the Super Bowl patches on the jerseys and the small c in names such as McCaffrey
- the Majestic 13 stadium
- double-size uniform textures
- the modern helmet in First Person Football
- the picture over the whole screen (the black border stays, for televisions)

The LITE pack also keeps these off, so that everything else fits into 64 MB:

- the new 3D heads of players and draft prospects, and the new hairstyles
- MyCareer, and the rookie and career stars
- the new score bar with its effects, and the new kick meter
- the historic teams in Quick Game, and the 26 added NFL Moments with their own teams and historic fields (the original 25 are there)
- the new kickoff, two-point returns by the defense, and the computer's choice to kick off after winning the toss
- the accelerated clock and the computer's new clock management
- the computer's new fourth-down and two-point choices and its quarterback scrambles (LITE keeps the original game's)
- the new coverage rules, QB spy, screen pass timing and automatic coach profiles
- player momentum and its collisions
- franchise Auto Save, Edit Player, weekly preparation and Player Progress
- the franchise history screen, the honors page, the added standings records and the pass rush stats
- the new team ratings, the realistic results in simulated games and running back injuries there
- the new cameras and all 82 stadiums in Create a Team
- the modern goalposts, the modern stadium clock digits, the team logo on the practice field and jersey numbers sized per team
- the added depth chart rows, the new routes in the play art and the button legend for audibles
- compensatory draft picks, captain patches, the new award votes and the Fantasy Leaders page
- computer trades at every position, and the computer's quarterback changes during a season
- the 20 alternate fields that come with an alternate uniform

LITE has these parts of MyNFL too:

- the repaired draft: more than four positions go in round 1, and at most one kicker or punter before round 5
- a clock for every pick, and bigger draft classes
- trades through week 9, the real salary cap, and aging by position
- practice from the Coach's Desk
- the calendar for 128 seasons

Cheats, celebrations, the nine celebrity teams and the bonus stadiums are open in LITE too. We have played the teams and stadiums
only in Full.

A few old faults of the original game are repaired only in Full. In LITE you may notice these:

- **Simulated games run on the original game's simulation.** After the first season of a franchise no simulated regular season game
  ends in a tie. A game that is decided on its last play can still go into overtime. Now and then a touchdown has no scorer in the
  box score, or players miss a few stats after an onside kick.
- **Auto Sign.** If you let the Front Office handle Re-signing or Free Agency once, it changes your Auto Sign settings for good.
  Check **Auto Sign** and **Auto Sign and Cut** afterwards.
- Trades can drop out of the Transactions list during the season, and a weaker starter can keep his spot on a computer team.
- In a franchise practice you can still switch the teams.
- After you load a save, SportsCenter can start its news at the wrong place of the week.

We have not tested LITE on a real Xbox or on Android.

## Does it run in xbased?

The Full (128 MB) version does from beta 81 on. In xbased, first set **Console memory** to **128 MB (debug kit)**, then start the
disc. With 64 MB selected the screen stays black. Discs built with beta 80 or earlier do not start there, and neither does an updated
v0.9 disc: build again from your original disc with beta 81.
For widescreen, turn on **Widescreen (16:9)** under Settings > System in xbased and leave **Aspect ratio** on automatic. If you only
set the picture's shape to 16:9, the game draws black bars and everything looks flat.
We tested xbased 1.4.5 on beta 81 test discs. In 4:3: one whole game with short quarters and a MyNFL save and load. In widescreen: a
shortened game past halftime, and a MyNFL league that was saved, loaded after a restart and played into the 2nd quarter. xemu is
still the emulator Full is made for. The LITE (64 MB) version is made for xbased with 64 MB; a test disc of it played two whole
games there.

## Why do I still have the old difficulty and quarter length?

If you have played an older version, the game loads your saved settings and they win over the new defaults (7 minute quarters,
Custom difficulty, new sliders). To get the new defaults: **Options, Load/Save, Delete**, choose the save with the type **Settings**,
**Yes, OK**, then restart the game. Your profile, franchises and team saves stay. Other things saved in that file, such as volumes,
go back to normal.

To keep your own settings instead: **Options, Difficulty: Custom**, and **Fumble** two steps to the right (55). **Game Options: Quarter
Length 7 Minutes. Penalties: Chop Block On.** Then **Load/Save, Save Settings**.

## Should I change anything before I simulate weeks with my own team?

Yes. Turn on **Auto Update Depth Chart** in Franchise Settings first (a new franchise calls it **Update Depth Chart**). Without it your
team can fall behind when games are simulated. While it is on, the game sorts your depth chart by rating every week and moves players who
are out four weeks or longer to injured reserve, also in weeks you play yourself. Turn it off again when you want to set your own
lineup; your old lineup does not come back by itself. The setting is saved with your franchise and starts off.

## The game crashes only in fullscreen. What can I try?

One player reported this and the cause is not known. Play in a window first; if that runs, the disc is fine. Then update xemu and
your graphics driver, and try xemu's other renderer (**Machine > Settings > Display**: Vulkan or OpenGL, restart xemu afterwards). If fullscreen still
crashes, post your xemu version, graphics card, renderer and the xemu log in the Discord.

## My controller plays as player 2. How do I change that?

That is a setting of the emulator, not of the disc. In xemu open **Machine > Settings > Input**, choose the port of player 1 and
select your controller there, then set the other port to none. Unplug controllers you do not use before you start the game.

## Can I play SOFTDRINK 2K28 on Android, in hakuX?

Use the LITE (64 MB) edition of v0.10.1, the pack with 64MB in its name. Press **Install SOFTDRINK 2K28** in Studio and choose **LITE**. The Full (128 MB) edition is for xemu with the 4627 BIOS and for xbased set to 128 MB. We have not tested LITE on a physical Xbox or on Android. [Both packs](https://github.com/cruuz/softdrink-2k28/releases/tag/v0.10)

If you already have a franchise from the Full edition with **Player Progress**, keep using the 128 MiB edition for that save. The Full edition opened the 987,836-byte expanded franchise. If a 64 MiB game displays **Damaged**, keep both signed files and cancel the delete prompt. Reopen the franchise in the Full edition. The LITE edition can read smaller franchise saves. A custom disc built with beta 81’s recommended 64 MiB profile includes a reminder on the Delete and load-error screens.

If a Super Bowl in your franchise ends with a team scoring more than 63 points, v0.10 keeps the real score and stores the Super Bowl champions history in a newer format. v0.9 cannot read that format. If you take that save back to v0.9, its champions history starts again from empty the next time a season ends there. Keep playing that franchise on v0.10 or later.

To customize a 64 MB disc:

1. In **Build & Share → Install & Share**, leave **Build for** on **Use the selected pack's edition**.
   Click **Customize SOFTDRINK 2K28…**, select the LITE (64 MB) pack and choose a folder for its sources.
   The **Build** tab opens with the pack's artwork and its 64 MB settings. To customize the Full edition
   for 64 MB, select the explicit 64 MB target under **Build for** before clicking **Customize**.
2. On the **Build** tab, **Console memory** now reads LITE (64 MB). Every option that needs 128 MB or the real Xbox kernel is off
   and greyed out, with the reason beside it, for example the three 128 MB memory options, Guardian caps, 16 reserves, the
   two extra created teams and the Hi-res pack. The start-up checks for 128 MB and the 4627 BIOS are left out too.
3. Each remaining option shows what it costs in memory at 64 MB. The line under **Console memory** says whether your
   selection is predicted to fit at the hardest stadium, or how much to remove and what to turn off. Untick what you can
   do without, or click **Use the recommended LITE set**. **Make my disc** refuses a selection that is predicted not to fit
   and names what to turn off. When the line says the selection fits with the default uniforms but a player-picked
   alternate kit at the heaviest stadium may not fit, the disc is made with that warning: if a game loops on the stadium
   shots, use the default uniforms.
4. The pack's 2026 rosters stay. At 128 MB they make the roster file bigger; at 64 MB the build fits them to the original
   game's roster size instead. What is dropped: the free agents beyond the original game's count, and franchise draft-pick
   ownership and the backfield labels fall back to the 2004 game's (the Player Card champions page also starts empty).
   The build summary lists how many free agents were kept. This route keeps the pack's art, the 2026 rosters and the
   options that fit.

LITE is experimental and we have not tested it on a real Xbox or on Android: its memory numbers come from a model,
not a measurement on a console. We cannot fix the Android emulator itself. For the full SOFTDRINK experience, use xemu at 128 MiB.
To try a 64 MB disc in xemu the way a console runs it, set xemu's **System Memory** to **64 MiB**. xemu itself has no
Android version (see xemu's [FAQ](https://xemu.app/docs/faq/)).

## Can I keep the whole Crib, with its shops?

Yes, when you build your own disc. All three Studio presets, and the SOFTDRINK 2K28 pack, cut the Crib down to the Trophy Room.
With that cut you don't need the shop for the cheats, the celebrations, the nine celebrity teams and the bonus stadiums:
they are open for everybody from the start, in both editions. We have played the teams and stadiums only in Full. Only the
hidden free agents of the old shop stay closed.
In **Build & Share**, open the **Build** tab and untick **The Crib: keep only the Trophy Room (removes the shops)** under
**Gameplay**, then **Make my disc**. If you start from **SOFTDRINK 2K28 (recommended)** on the Build tab, the box is ticked there
too: untick it before you build. Nothing in your save changes either way, and a disc built without the cut shows everything a
profile bought again. The name is a separate option, **The Crib is now the Trophy Room**, under **Franchise**: untick it too
if you want the old name back. The ready-made disc from **Install SOFTDRINK 2K28** cannot be changed afterwards. The
sidebar page **The Crib** repeats this note at the top.

## How does the Studio download SOFTDRINK 2K28?

Only after you press **Install SOFTDRINK 2K28** and then **Download and install**. The file comes from the project's own
[release page](https://github.com/cruuz/softdrink-2k28/releases) and is saved in your Downloads folder. The Studio compares its
SHA-256 checksum with the release page before it uses it.

- **The connection broke, or I pressed Cancel.** Press the button again. It goes on where it stopped. The unfinished file ends in
  `.part`; leave it where it is.
- **I already downloaded it.** A complete file in Downloads is found and checked, not loaded again. For a file somewhere else press
  **I already have the SOFTDRINK download**.
- **It says the file arrived damaged.** The Studio threw it away. Press the button again.
- **LITE is gray.** That edition is not on the release page yet.
- **It says there is not enough space.** The page shows how much is needed and how much is free. **Change…** puts the new disc on
  another drive.
- **Can I delete the download?** Yes, once your disc is ready. Keep it if you want to install again without loading it again.

## Can I change what SOFTDRINK 2K28 contains?

Yes. On **Home** press **Customize**, then **SOFTDRINK 2K28 (recommended)** under **Starting point**. The Studio downloads the
editable files (about 0.4 GB) and checks every option as in the release. Uncheck or change anything, then press **Make my disc**.

A few options need each other. The line under such an option names the one to uncheck first: the score bar and the extra patch
space stay in while the live score bar is checked, and the three position options stay in while the depth chart rows are checked.
Uncheck **Include SOFTDRINK league artwork** to leave out all of its art, or press **Choose SOFTDRINK league artwork…** to leave out
single pieces. A disc made this way takes much longer than an install.

## Can I put my own helmet, jersey or numbers on top of SOFTDRINK 2K28?

Yes. Change the pictures on the **Uniforms** page, then choose **SOFTDRINK 2K28 (recommended)** on the Build tab and press
**Make my disc**. Your pictures are written last, on top of ours, and the Build page says how many there are. Everything you did
not change stays the SOFTDRINK art.

- **Most players wear the helmet named Player Model C.** Change that picture, not only Player Model A.
- **Team Select has its own helmet pictures.** Change the helmet cards of the same uniform too, or Team Select keeps showing ours.
- **Players with one of our new 3D heads** keep that head, so your own face picture of such a player is not seen in the game.
  The Build page names them.
- **A uniform picture that does not fit** is named with its team and place in the Build summary, and the rest is still built. A picture
  with very many colours may be stored with fewer of them.
- **The Hi-res pack** cannot be combined with the SOFTDRINK league artwork. The page grays it out and says so.

## My studio will not open or update. How do I reinstall?

GoldenTiger reported an installation arranged by an assistant that stopped opening after
an update. On Windows, uninstall that studio installation, download the latest **Setup.exe**
from the [release page](https://github.com/cruuz/2k-football-mod-tools/releases), and run it.
Keep your projects and original game dump. You do not need to install Python for Setup.exe.
**Help > Check for Updates…** checks the release; **Get the update** opens the download page.
Git checkouts use their source-code update workflow.

If you used the green **Code > Download ZIP** button instead of the release asset, that is
the source code, not the Studio. Double-click `2K5-Mod-Studio.bat` in the extracted folder.
The first run creates a private `.venv` beside it and installs the Studio packages
automatically (about 110 MB, internet needed). It also downloads the reviewed data
files from the same release (about 65 MB). It needs 64-bit Python 3.11, 3.12 or 3.13 from
[python.org](https://www.python.org/downloads/windows/); the launcher prints that address
when Python is missing. No administrator rights are needed. Run
`2K5-Mod-Studio.bat --setup` to repair the private runtime, or download the latest
**Setup.exe** for the supported install.

## My modded disc freezes at the Xbox logo. What should I post?

MacDog850 reported a freeze after an assistant changed their studio so it could build an ISO.
**A copy of the studio edited by an assistant is unsupported.** Reinstall from the release
**Setup.exe**, rebuild from your untouched disc, then post **Copy Build summary** from
**Build & Share > Build**, plus the **first error** you hit. Explain what prevented the
original installation from building. A final progress line alone does not identify the cause.

Quit xemu completely, reopen the new disc, and compare your original disc with the same
emulator settings. A stop at the Xbox logo does not by itself identify a gameplay patch.
Keep the original disc and the failing output separate.

## It freezes at Berman, or the new kickoff does not appear

andrethealchemist reported that turning **Scorebug effects (reported Berman freeze)** off
cleared the freeze. That report was about an older beta: the option then added too much art for the
game's memory, and beta 70 cut it down. The option is now called **Sprite scorebug**; Experimental
and the SOFTDRINK pack turn it on. If your own disc stops at Berman, build it once without that option and
report both results.

For lt9608's missing-kickoff report, include the Build summary and whether **Dynamic kickoff**
was selected. It must be included in the build to change the kickoff. Compare the same build
with Sprite scorebug off. Passing offline checks do not reproduce every boot or save.

## The game froze and the commentators keep repeating. What should I post?

That sound means the game has stopped while the sound card replays its last audio. First check your disc copy:
`python -m mod_editor.core.nfl2k5_disc_check "SOFTDRINK 2K28 v0.10.1.xiso.iso"` says whether it matches the released
disc or names the damaged file (a cut-short or damaged copy stops the game at the first failed read). If it
matches, turn on freeze capture and post the capture file from the next freeze. Both steps, for Linux, Steam Deck,
macOS and Windows, are in [When the game freezes](freeze_capture_and_disc_check.md).

## I only see 25 NFL history games, or the field art is missing

The 51 history games and their field files belong to the **Full edition** of SOFTDRINK 2K28. The **LITE edition (64 MB)**
and the Basic, Advanced and Experimental starting points leave them out unless you turn on **NFL Moments: more moments** and
**NFL Moments: named previews and period fields**. Missing field art or a black screen with unnamed players is usually the emulator's
renderer or a bad copy, not a partial patch. **Help → Check my SOFTDRINK disc…** now reports the history count and
whether the field files are present. See [Only 25 NFL history games, or missing field art](troubleshooting_history_field_art.md).

## Which slider helps dropped interceptions?

CER asked what to increase for dropped picks. Use the game's **Interceptions** slider.
**Gameplay > Saves & Sliders** writes that slider into a copy of your Xbox save; it does not
change the disc. The **Basic** starting point includes **Fix Catching & Interception sliders**,
which repairs the game's response to those sliders. That repair makes the slider adjustment
affect the intended catch/interception behaviour; it does not guarantee every defender catches
every ball. Build the repair into the disc, adjust the save, and compare the same situation.
Community slider sets are separate content and are not automatically installed by the studio.

## Why does a build take time, and what does Disc ready mean?

The studio prepares your edits, copies the disc and verifies the output. Preparing is the long
part for a big project: a project with thousands of textures needs hours the first time. What a
build compiles is kept in a private cache beside the game files the studio read from your disc,
and it is keyed by your artwork and by the studio's own encoder code, never by where a file or a
project happens to be. So the next build reuses every texture whose artwork did not change: after
a failed build, after closing and reopening the studio or the project, and after a studio update
that does not touch the encoders. Only new or changed artwork is compiled again. When that step
ends, the progress line says how many textures were reused and, for any compiled again, why. The
final check uses the build receipt instead of compiling that artwork again. Shared texture spans
can require several related edits to be prepared together. Copying and comparing a whole disc
still take time.

Coach Edwards and maumau78 reported builds of about five minutes after earlier long waits.
That is their experience, not a timing promise for your project or computer. If a build fails,
post **Copy Build summary** and the first error, including the named edit and file.
**Disc ready** describes the selection and result. **No changes written** means the output
matched the source; the changes may already have been installed. Neither message is a played
verification of every feature. The original game disc is not changed.

## My build failed. Should I clear the cache, delete the sessions folder or reinstall?

No. A failed build leaves your project and your artwork alone, and everything it had already
compiled stays in the cache. The cache is what makes the next try fast: those textures are reused,
so a retry skips the compile work, which is most of the time of a big project. Clearing it only
makes the next build slow again. Reinstalling does not help either; it is for a studio that will
not open or update (the first question above). Post **Copy Build summary** and the first error
instead, so the cause can be found.

What the cache is and what deleting it costs: the compiled textures sit in a folder called
`project-stage`, next to the private game cache (Windows `%LOCALAPPDATA%\2k5-mod-studio\cache\project-stage`,
Linux and macOS `~/.cache/2k5-mod-studio/project-stage`). They are made from your own disc, so keep
the folder private like the game cache and never share it. It is limited to about 3 GiB and the
oldest results go first; a build never removes what it is using. Updating or reinstalling the studio
does not delete it, and your reused textures survive an update that does not change how textures are
encoded. Deleting the folder yourself is safe, but it costs one slow build, because every texture is
compiled again (hours for thousands of textures).
The whole folder is larger: after a full SOFTDRINK build from the Build tab it holds about 11 GB, about 6 GB of it the
game files read from your disc and about 4 GB the finished stadiums, fields and kits in `late-steps`. If that drive fills up
during a build, the build goes on without keeping new results.
To get the space back, open **Build & Share**, then **Disk space the Studio uses** below **Make my disc**. It shows the size and
has a button that removes the files. The files of the disc that is open stay until you start the studio without a disc.
Each different game disc you open has its own game files there (about 6 GB), and they stay until you remove them. When you open a
different disc, the studio asks once whether the files of the earlier one can go. If a build
was cut off by a crash or a power cut, its unfinished copy stays beside the new disc; the same place names it and removes it
after you say yes. You can also delete the folder yourself with the studio closed: Windows
`%LOCALAPPDATA%\2k5-mod-studio\cache`, Linux and macOS `~/.cache/2k5-mod-studio`. The studio makes it again, and the next build
then takes as long as the first one.
Your projects, your artwork and your original disc are not stored there. The working sessions
under `sessions` hold copies of the artwork you opened and clean themselves up after two weeks;
the build no longer keeps its compiled textures in them.

## Can I find out what will stop a long build before I start it?

Yes. On the Build tab press **Check my project**. It writes nothing to your project or your
disc, and lists exactly what to untick or change (an option that cannot be combined with
another, stadium edits that conflict with a stadium option, a disc problem the build would find
at the start, a new NFL Moments kit a classic team needs that cannot be made from your kits)
and, separately, what Build will do with your work. Since beta 80 it also tries the long
build's risky steps on your own options and art (a few minutes for most projects, up to about half an hour
with every stadium option on): every
stadium field, bump map and divot layer that Modern colour, the modern stadiums, the practice
facility, Modern surfaces and Broadcast greens refit, with your own Modern colour values; the
new kits on your own kits; the options and settings no release build ever tried; and your
project against every size limit. Press **Save report** to keep the whole report (a text file,
a JSON file and a short summary) and send it with a help request. The same report can be made
from a saved project without opening Studio:
`python -m mod_editor.core.nfl2k5_project_check MyProject.2k5mod --source "ESPN NFL 2K5 (USA).xiso.iso" --report MyReport`
(add `--quick` for the checks that take seconds).

After every build of a project, the Build summary also says whether every kit and stadium piece
you edited is on the finished disc exactly as the texture stage wrote it, and names any that is
not.

The built-in NFL Moments and classic kits are composed from kits already on the disc, which
may be kits you edited. If one of your edited sock, glove or shoe chunks cannot be used in
a new kit (it needs more video memory than any game kit, or a sock whose clean and mud copies
no longer share their image), the build uses the retail version of that one chunk in that new
kit only, names it in the build log, and keeps your artwork in your own kit. In the message
"composed kit allocation 10752/2867776" the two numbers are bytes (system and video memory of
the kit), not counts; the largest kit in the game uses 2,840,256 video bytes.

## Can I use uniforms from another year?

X_Ray and maumau78 asked about older uniforms. You can author another era's artwork for the
supported physical sets on the disc. Follow each texture's size, channel, palette and fit
requirements. Which eras a community conversion includes is a decision for that conversion's author.

## Why are designer socks or shoes blurry, or shared by both teams?

**Give this sock, glove or shoe its own texture** preserves authored designs when they fit.
Start from a fresh exported template and keep the original game size. Choosing a smaller game
image deliberately removes detail. Dirty socks are a separate import; relief maps are separate too.
An unchanged retail export imported as own artwork at original size preserves its existing
palette and distance images when the studio recognizes it. New artwork must pass the fit check.

Global shoe rows offer **All teams** because the game shares those styles. Style 3 selects
shoes09; Style 6 selects shoes10 in each worn uniform package. Choose the style on both feet.
maumau78 reported “I assigned this shoe to both mud and normal slot and it finally show up
in-game,” while it still looked buggy. A normal shoe, glove or pad import now stages its mud
sibling wherever that sibling exists; a mud-only import stays separate. Revert on the normal
slot restores the same group in one undoable action. Import each home/away uniform you wear.
The tested field path chooses the normal/mud cache row from a runtime player-record flag,
including under dry weather inputs. The flag's gameplay lifecycle is not established. These
changes are **UNWITNESSED in game**; the earlier single-slot guidance was insufficient in
maumau78's game.

The import result, measured project rows and verified build summary identify the fitted
size and the colours actually referenced across its mip chain, for example **fitted at
64 x 64, 16 colours**. High-contrast bands keep a palette limit of at least 16 entries;
if they do not fit, **Try that** offers an explicitly checked smaller image. A design with
fewer colours may use fewer than 16 entries without losing any of those colours. Quantization
uses the authored art with no dithering. A smaller image still loses fine detail. The actual
source PNG for Coach Edwards' photographed socks was not available, so the photo's cause
has not been isolated. Larger equipment allocations remain unavailable until the full
archive relocation and disc round trip are proved.

## Why are arm digits on the sleeve instead of the shoulder pad?

The jersey mesh and its UV coordinates determine which body surface carries the artwork
and how the picture maps onto it. Importing the digit changes the artwork, not its position.
The retail model contains both sleeve and shoulder digit surface names; choosing and moving
those surfaces needs model and visibility research.

## Do equipment textures replace existing ones or add extras?

They replace an existing slot's artwork; they do not add another selectable shoe, sock or glove style.

## Why can a modified stadium banner still look original in a game?

Each venue has separate day, afternoon and night packages, each with dry, rain and snow
variants. An import changes only its selected SCNE occurrence and the materials linked to
that embedded texture. Choose the venue and conditions in the now-named scene list before
importing; the build receipt names the exact package and texture occurrence. Other variants
keep their own art. The generic old “stadium” labels hid this distinction.

For a daytime dry Bears home test, search **Chicago Field**, select **Day / Dry (s05dd.iff)**,
and edit **Texture 42 / banner_corp**. For Cincinnati choose **Paul Brown Stadium / Day / Dry
(s06dd.iff)** and **Texture 29 / banner_corp**. Look at the corporate sponsor boards around
the field. Different time/weather packages must be edited separately. The native material
binding and written pixels pass offline checks; appearance in game remains **UNWITNESSED**.
The stadium in andrethealchemist's report is unknown, and Texture 29 alone cannot identify it.

## What is the raised logo under my shoe artwork?

maumau78's “under layer” is separate shoe relief. **Bump Maps** edits the seven global shoe
normal maps. Style 1 uses bump_shoes1; Styles 3 and 6 share bump_shoes7. Maps 5 and 6 exist but
have no selected style in the reviewed table. Changing relief can affect both teams; it does
not make a global colour texture local. Offline binding checks do not prove every lighting result.

## Import Edited Kit says zero imported. Did it fail?

Not necessarily. It compares incoming pixels with the currently staged project and lists
identical files as skipped. Saving a PNG without changing pixels is a no-op. An untouched export
can also preserve newer project artwork. Check the named PNG and imported folder against the
current preview. A repeated import should not repeat an old imported count.
Opening **Equipment** from Uniforms creates its browser on the first visit; visiting All Textures
first is no longer required.

## Why does a skeleton import ask for both files?

Geometry and skeleton imports have different checks. For a skeleton pair, edit both LOD files
from one export and retain the Blender glTF exporter's **Include > Data > Custom Properties**.
An “unedited” geometry check does not establish that the skeleton pair is complete. Read the
missing-file explanation on **Models**. Check the build selection before combining models
with other changes; the [changelog](2k5_mod_studio_changelog.md) describes the model workflow
included in your installed build.

## Can I change how often my franchise runs the ball when I simulate?

Open **Coaching Gameplan** for the team you control. Move **Offense: Run/Pass** toward the low end for more team rushing attempts or toward the high end for more passes. The setting changes the team’s play selection. The game distributes carries among players.

In matched 17-game Giants seasons on the Full edition, moving the slider toward the run gave Cam Skattebo more carries. Moving it toward the pass gave him fewer. If you see a 420-carry season, include the signed franchise save, team, week and Coaching Gameplan settings.

## Can the CPU go for it more often on fourth down?

**CPU fourth downs, two-point tries and overtime** offers **Retail**,
**Modern**, **Aggressive** and **Modern 2** in Build and Gameplay > Game Fixes. Retail is the
Basic preset default; the Advanced and Experimental presets use Modern 2. Modern changes
fourth-down policy and first-down targeting. Modern 2 goes for it on fourth down as often as
NFL teams did in 2025 and 2026, by field position. It also reads the score and clock and adds
the modern overtime rules (a team behind by a touchdown on its last possession
never punts or kicks), a modern two-point chart and more varied defensive coverage calls.
The sources and every threshold are in `nfl2k5_cpu_decisions_modern2_sources.json`. Offline
policy checks pass; in-game outcomes remain experimental and unwitnessed.

## Does Slow-QB acceleration make the CPU scramble more often?

It changes acceleration for a slow quarterback already carrying the ball. It preserves the
AI decision. It is not evidence of NFL-average scramble frequency. Use the installed option's
help and current changelog for any separate CPU decision control.

## What about weather, sunset, coin-toss deferral or conceding the clock?

BigTimeEmpire, maumau78 and CER requested these changes. Read the corresponding controls in
your installed build and the [changelog](2k5_mod_studio_changelog.md) for what has landed
and its limits. In v0.10 Full, rain and snow are drawn finer and snow builds up on the field during a game.
Weather artwork or a stored environment field alone does not provide dynamic
weather, footprints, franchise weather selection, wind gameplay, or a clock-concession rule.
Do not infer those features from a texture browser or an unrelated accelerated-clock option.

## How do quarterback injuries work when I simulate a franchise game?

The 128 MB SOFTDRINK Experimental preset and the v0.10 Full edition's source recipe select **Realistic** under **Build → Simulated injuries (all positions)**. Your team's simulated games use the same rules as CPU games. Quarterbacks face different chances according to Durability and the type of play. Realistic covers every position: quarterbacks, running backs, fullbacks, receivers, tight ends, the offensive line, the defensive line, linebackers, cornerbacks and safeties, and kickers and punters; while it is on, a per-carry chance replaces the weekly running back roll. Seasons can be healthy or injury-heavy. From a franchise's third season on, the chances follow the league's Durability ratings as they change, so injuries neither creep up nor die out over a long franchise; a more durable player is still hurt less often than a less durable one. The same setting gives simulated games modern NFL field goal accuracy by distance (about 80% from 40 to 49 yards and 68% from 50 and beyond) and lets CPU teams try long field goals on fourth down: always inside the opponent's 37, less often out to the 42. A simulated catch-and-run breakaway that starts more than 48 yards from the goal line is now tackled at the opponent's 30 instead of always scoring, so the longest touchdown passes are rarer; most simulated passing touchdowns still come on long plays. Extra points keep their original simulated rule. Retail restores the original simulated kicking and breakaways with everything else. Games you play use their original injury and passing rules.

Choose **Retail (original 2K5 simulation)** for the source simulator's passing and injuries. Choose **Custom (realistic passing, your injury rate)** to set the extra injury chance per eligible simulated play. Realistic uses **0.310%** at the base setting. Durability, the Injury slider and sack or escape plays change the chance. Custom scales the chances of every other position by the same factor as the quarterback chance. Custom **0%** uses the game's original injury rolls, the weekly running back roll included, and keeps realistic passing. **Keep the source setting** preserves the setting on an existing disc. If you manage your depth chart manually, you choose when a recovered quarterback gets his job back.

Realistic and Custom also install rules for who starts at quarterback for the computer teams in simulated franchise weeks. At the start of the season, a veteran usually keeps the job over a rookie close to him in rating, but not always. During the season, a team whose record turns bad may give a young quarterback who is close in rating his turn (the kid's turn); the worse the record, the likelier the switch. A starter can also be benched for poor play: one who plays badly over several weeks may lose the job, usually to a backup close to him in rating, more often when the team is losing, and a benched quarterback can win the job back the same way. When a starter comes back from injury, the returning starter gets his job back when he is rated at least as high as the player who replaced him; when the replacement holds the job by a depth chart lock and the two are close in rating, it depends on how the replacement has been playing. From a franchise's second season, the computer teams' quarterback depth chart locks are cleared once at the start of each season, so last year's order does not hold a team back; a team you manage is never touched. When injuries leave a computer team without a healthy backup quarterback, it signs one from the free agents, and when its starter is out for weeks and a clearly better quarterback is available, it may sign him; to make room on a full roster it releases one of its lowest-rated players who is not a starter, never a quarterback, kicker or punter. These signings are only for computer teams. These rules need the 128 MB target, depth chart locks and the SPECIAL depth chart rows, which the Experimental preset selects; without those the build leaves them out and says so. Retail removes them together with the floor below.

When the 2026 franchise season, the franchise economy, reserve save compatibility and modern injured reserve are on too, computer teams can trade for a quarterback during the season, up to the trade deadline, when injuries leave them short. They give a draft pick for him, and they never trade with a team you manage. Without those, Realistic leaves trades out and says so.

Computer trades at every position have their own control beside it, **Build → Computer trades**: **Same as the quarterback option** (the default), **Realistic** or **Retail**. Computer teams trade players for draft picks when one team has a hole and another has a spare player: about 17 trades up to the Week 9 deadline and about 15 in each preseason after the first; a new franchise's first preseason has none, so its rosters open as shipped. Teams you control are never part of a computer trade. Retail keeps the original game's few player swaps. Same as the quarterback option gives Realistic wherever the quarterback trades above come with Realistic or Custom, and Retail otherwise. Realistic needs the same things as the quarterback trades and the Full edition (128 MB); without them the build leaves computer trades out and says so. Retail takes them out of a built disc and keeps their empty space reserved. On the command line, add `--cpu-trades realistic` or `--cpu-trades retail` to `build-sources`, `edit-sim-qb` or `update-v09`.

Realistic, and Custom above 0 percent, also install a floor: a computer team that has no healthy quarterback signs one before its next game, so a team is never left without a quarterback. To make room it may release an injured quarterback or a low-value player, or restructure contracts, and it never takes a team over the cap. A team you control is included only when its automatic signings are on, and the new quarterback goes on your depth chart only if the computer manages your depth chart. The floor needs modern injured reserve, the franchise economy and reserve save compatibility; the Studio adds them and tells you. On a disc that cannot take them, choose Retail or Custom 0 percent, which needs no floor. Retail removes the floor: it restores the original code and call bytes, and the executable keeps the empty space reserved for it, so it is not byte for byte the file it was before the floor was first added.

To change only this setting on a built disc of the Full edition, open the disc in Build, choose the mode and save a new copy. The command-line equivalent is `edit-sim-qb --source built.iso --out copy.iso --mode realistic`. For a full recipe rebuild, open the pack's editable sources in Build or add `--sim-qb-injuries custom --qb-injury-rate 0.310` to `build-sources`. The percent accepts steps of 0.001. The recommended 64 MB setup uses the original quarterback simulation.

## Can I check bad colleges or edit historic player names?

Use **Rosters > Checks > Check my rosters…** to scan for missing or invalid college references.
Repair needs a loaded roster and a readable college table, creates one undo entry, and still
needs to be saved. **Rosters > NFL Moments** edits the fixed historic roster spans.
The automatic **Historic moments: real rosters** option was blocked by the Wide Right loading
freeze; use its current enabled state and explanation. Authoring names offline is not proof
that every moment loads. The 25 moments share 35 roster files, so shared teams need care.

## What changed in MyCareer Fast forward and PATs?

andrethealchemist confirmed the earlier fixes in-game: cancelling Fast forward with B retains
the preference, it resumes on later CPU snaps, the MyCareer Hub keeps the setting, and the scoring
side can choose a PAT. Their newer report says the first play after returning to the field can
already be selected. See the current MyCareer changelog for that separate fix and play-calling
options. A report about one sequence does not verify every position, save or mode combination.

## Read option or RPO did not work. What identifies the problem?

Post the exact book, formation, play, human/CPU caller and controller mapping, with the Build
summary. The reported played failure remains distinct from passing offline controls checks.
For the documented recipes, no new input gives; release and press A again to keep; Black pitches;
RPO uses X or the named receiver when ready. Say which action failed and what the ball did.

## Can SportsCenter play like a menu-time radio show?

Mud's Tony Bruno Show-style request is **roadmap**. A menu-time radio show needs audio content
and a menu audio hook. The studio's music controls do not provide that feature. Crib phone
calls and a playable scouting combine are also roadmap/research; the
existing MyCareer preparation data does not establish a playable combine.

## Can I author every zone-coverage rule or custom AI routine?

Existing match-coverage and deep-zone experiments expose specific supported changes. They do
not establish unrestricted per-play zone logic or arbitrary custom AI. Read the selected tool's
scope. Community opinions about contact feel and conversion videos are reports about those
players' content, not proof of a new studio feature.

## The game stops on a black screen and says it needs 128 MB or the 4627 BIOS. I set both.

The Full edition (128 MiB) checks two things when it starts. xemu's **System Memory** must be 128 MiB, and the
**Flash ROM (BIOS)** must have the 4627 kernel (the **Complex 4627** image is the one it was
tested with). If either is wrong it stops on a black screen with white letters and names the one
to fix. It does this on purpose, because the game would otherwise fail later at the pregame
intro.

- **"THIS BUILD NEEDS 128 MB ... THEN CLOSE XEMU AND OPEN IT AGAIN":** xemu is running with 64 MiB
  right now, whatever its settings window says. xemu reads the memory setting only when it
  starts. Set **Machine, Settings, System, System Memory** to 128 MiB, close xemu completely,
  open it again, check that it still says 128 MiB, then load the disc again. If it keeps going
  back to 64, you are editing a different settings file from the one this xemu reads. The file
  is `xemu.toml` and needs `mem_limit = '128'` under `[sys]`. Windows: next to `xemu.exe` if
  there is an `xemu.toml` there, otherwise `%APPDATA%\xemu\xemu\xemu.toml`. Linux:
  `~/.local/share/xemu/xemu/xemu.toml`. Flatpak, EmuDeck and Steam Deck:
  `~/.var/app/app.xemu.xemu/data/xemu/xemu/xemu.toml`. macOS:
  `~/Library/Application Support/xemu/xemu/xemu.toml`.
- **"THIS BUILD NEEDS THE 4627 XBOX BIOS" and a line `KERNEL 5849 CODE 1`:** the memory is right
  but the BIOS is not. The line prints the kernel number the game found and which check failed
  first. `4627` is the kernel the patch was made for. CODE 1 means the kernel is not 4627:
  choose the Complex 4627 image under **Machine, Settings, System, Flash ROM (BIOS)**. CODE 2,
  3 or 4 with `KERNEL 4627` means the kernel says 4627 but is laid out differently from the
  tested one (2: the memory tables are already in use, 3: a kernel routine the patch needs is
  not where it expects, 4: the memory page count is unusual). If you see that, post a photo of
  the screen and the MD5 hash that xemu shows under **Flash ROM (BIOS)** (Machine, Settings,
  System), or the SHA-256 start that Studio's note showed, in the Discord bugs channel (<https://discord.gg/FkNSKRAKch>), so we can
  tell which BIOS it is.

## Does Studio check my xemu settings and BIOS?

Only when you start xemu from Studio (**Play latest disc in xemu**). It reads `xemu.toml` and
checks the memory target of a Studio install or build. The Full edition (128 MB) also checks the Flash ROM. The check only reads:
it never changes your BIOS or your memory setting and never stops the launch (the one thing
Studio writes to `xemu.toml` is the path of your new disc, so xemu remembers it). It recognises
the tested Complex 4627 image by its contents, so the same BIOS saved as a 256 KB, 512 KB or
1 MB file counts as the same. For any other BIOS file it shows a short note with a SHA-256 fingerprint instead of an error. A
BIOS file keeps its kernel scrambled, so Studio cannot read the kernel number from the file.
The game itself checks the kernel when it starts, which is what the screen above is. If your
BIOS is not the tested one and the game starts at 128 MiB, nothing is wrong and you can ignore
the note. If you run xemu yourself (Steam Deck, another PC), Studio does not see it, and the
game's own screen is the check.

## Steam Deck: how do I set it up, and why did Free Agents freeze?

Run Studio in **Desktop Mode** (the Linux and Steam Deck steps are in [Start here](../START_HERE.md)).
EmuDeck installs xemu as a Flatpak, so its settings are in
`~/.var/app/app.xemu.xemu/data/xemu/xemu/xemu.toml`. Choose the memory setting for your pack in Desktop Mode. For the Full edition use 128 MiB and Complex 4627. For the LITE edition choose 64 MiB. Restart xemu and confirm the setting before loading the disc.

A freeze while scrolling Contracts or Free Agents has one known cause: players with no college
on the screen's info panel. Franchises saved on SOFTDRINK 0.6.1 can still hold such players, and
SOFTDRINK 0.7 and later make that panel show N/A for them instead of stopping. A new franchise
from the current disc has none. A freeze on a Deck with a newer disc is not that bug, and we have
not been able to reproduce one. If your Deck freezes, please post: xemu version, renderer
(**Machine, Settings, Display**), the System Memory setting, whether the franchise is new or older,
which list and position filter you were on and for how long you scrolled, and a photo of the
frozen screen.

## Linux or Steam Deck: "No such file or directory", or the Studio does not open

**"No such file or directory"** means that the terminal is not in the Studio's folder. Open a terminal (on a Steam Deck: Desktop
Mode, then Konsole) and type these lines. Put the folder with your download in the first one if it is not Downloads:

```
cd ~/Downloads
tar -xzf "$(ls 2K5-Mod-Studio-*.tar.gz | sort -V | tail -n 1)"
cd "$(ls -d 2K5-Mod-Studio-*/ | sort -V | tail -n 1)"
./2K5-Mod-Studio.sh --setup
./2K5-Mod-Studio.sh
```

They also work when an older version is still in the same folder. The setup is needed once. After that, go to the Studio's
folder and type only the last line.

**"Could not load the Qt platform plugin xcb"** means that your Linux does not have a few small system packages yet. The Studio
now shows the one line that installs them for your system. On Ubuntu and Mint it is:

```
sudo apt install -y libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 libxcb-xkb1 libxkbcommon-x11-0
```

## Linux setup says my Python version is not supported

The Studio's packages are pinned to versions that are proven to build the same disc on every system. Python 3.11, 3.12
and 3.13 are supported: on 3.13 setup installs NumPy 2 (NumPy 1.26 has no 3.13 build), and the same project builds a
byte-identical disc on Python 3.12 and 3.13, so `./2K5-Mod-Studio.sh --setup` works with a system Python 3.13 as it is.
If your system has only Python 3.14 or newer, or the package install fails, you do not need to replace your system
Python, and you do not need root, so this also works on a Steam Deck in Desktop Mode. Install uv (the one-line installer
is on [docs.astral.sh/uv](https://docs.astral.sh/uv/)), then, in the extracted Studio folder, run:

```
uv python install 3.12
MOD_STUDIO_PYTHON="$(uv python find 3.12)" ./2K5-Mod-Studio.sh --setup
```

After that, start the Studio with `./2K5-Mod-Studio.sh` as usual; it keeps using the Python 3.12 setup. uv's Python lives
in your home folder and changes nothing else on the system.

## xemu is choppy or grainy. Which studio option fixes it?

lt9608's performance question concerns **emulator settings**. Compare your original game in
xemu, then use xemu's settings and emulator community support. The studio does not set emulator
resolution or guarantee performance. Include emulator version and settings when reporting a
played issue; keep that separate from a build failure.

## Why does Finn’s editor show a blank name?

Open your Xbox save in **Rosters → Open Xbox save…**, select the team and use the **CSV** menu to export its players. On a signed v0.9 roster, Finn’s GameSave Editor 4.0.0.41 showed 57 Giants and left 39 first- or last-name cells blank across 28 players. J.J. McCarthy and Jevon Holland lost both names on screen. Abdul Carter, Patrick Ricard, Greg Newsome, Cam Skattebo and Chris Manhertz lost their surnames. Studio read and exported both names for all 57 players from the same save.

Finn 4.0.0.41 reads only some of the name locations an expanded roster can use. In a signed test copy, it showed the same four-letter first name in one location and left it blank in two others. Finn's program contains a prompt that offers to auto-repair names, and it may show it when opening an expanded roster; nobody has yet recorded what that repair does to a SOFTDRINK roster. If it appears, choose **No**. Keep the original save and use the Studio export to check the players before making changes.

## I changed the depth chart in an editor but the game still starts the same player

The game's depth chart and its starters follow each player's stored depth rank, not the order of the team list. Moving a player in the team list (what Flying Finn's arrows and older Studio betas did) changes neither. From beta 81, **Rosters → ↑ Move up / ↓ Move down** change the depth rank itself: pick the position chip, select the player and move him. On SOFTDRINK the moved players are locked to their rows so the weekly roster pass keeps them; a computer-run team still promotes a clearly better unlocked player.

## Is it safe to clear a player's stats?

Use the Studio for this, not Flying Finn's Clear Stats. Finn's version erases the player's link to his history. When the game later averaged his passing, receiving or rushing yards, it divided by zero and crashed (seen in the game's own code on a signed save). **Rosters → right-click → Clear his career stats…** gives him a fresh, empty history the game can read instead: his stats show zero and new games add to them. League records and award lists keep his name. It needs six free words in the save's career-stat pool for each player; if the pool is full the Studio refuses and changes nothing. Undo takes it back until you save the copy.

## Why won't the Studio paste one team onto another?

**Rosters → right-click a team → Paste team** copies player for player into the team's own records, so both teams need the same number of active players and the same number of reserves. When they differ, the preview says both counts and how many players to release or sign first. It also refuses while either team has a player on injured reserve, because the IR place lives in the team's IR list, which a paste does not rewrite. Activate him first, paste, then place him again.

## I used Flying Finn's editor. Where is everything in the Studio?

Open **Rosters** and press **Open Xbox save (Finn's zip)…**: it takes the same Action Replay `.zip`. Ctrl+F (or **Find…**) is Finn's Find Player and searches every team, the reserves, the free agents and the draft class. Ctrl+C, Ctrl+V and Ctrl+Alt+A copy, paste and paste attributes only, as in Finn; PgUp and PgDn in the editor move to the previous or next player; right-click a player for Place on IR and the rest of Finn's player menu. The guide's **Coming from Flying Finn's editor** table lists every place.

Coaches in a roster save are on the **Coaches** tab beside **Roster**, and a franchise save's schedule has Finn's Add Game, Remove Game, Clear Week and Home/Away check on **Franchise → Schedule**.

Two things work differently on purpose. **Save Xbox save copy…** writes a new signed copy in a folder you choose and never changes the zip you opened (Finn saved over it), so use the new zip in place of the old one. And **Paste player** keeps the target's depth place, returner locks, injury and IR state and star tag, because on a SOFTDRINK roster copying those can give a team two kick returners or a player marked on IR without an IR slot.

## Which files help diagnose a franchise freeze or an unexpected portrait?

Keep a copy of the failing save including its companion files, the pack filename, the output from **Check disc**, and **Copy Build summary** from a custom build. Record the team, season, week, screen and last input. For portraits include the player's full name and a screenshot. An existing franchise carries its own photo assignments. Comparing that save with a new franchise from the same disc identifies which data to inspect.

For a play-call or audible freeze, record the last offensive and defensive calls, input sequence and whether commentary continued. For weekly SportsCenter, include the week and whether the franchise had been reloaded. Players have reported disappearing models in the Super Bowl moments with the Rams and Bengals and with the 49ers and Ravens. Include the play, position, camera and renderer, any equipment edits, and whether it happens when entering that moment directly from a fresh boot. A short clip can show whether the missing player still blocks or carries the ball. The Studio can collect a freeze capture on xemu. [Freeze capture and disc check](freeze_capture_and_disc_check.md)

## Can I keep coaching my team after an owner warning?

For a new MyNFL franchise, set **Owner Firing** to **Off** during setup. The Full edition of v0.10 honors that choice after a final warning. To change an existing franchise, use a save from before the dismissal.

1. In Studio, open **Gameplay → Saves & Sliders**. Choose your game disc or its `default.xbe`, then the franchise’s `SAVEGAME.DAT`. Keep its matching `EXTRA` in the same folder.
2. Select **Turn off Owner Firing in the signed franchise copy**. If the panel says **Owner Firing is Off in this franchise**, you can load that save directly with v0.10.1. To change only Owner Firing, clear any selected changes under **Game defaults** and leave the sliders as they are.
3. Choose **Make a signed save copy…**. The suggested destination is a new folder. Use its `SAVEGAME.DAT` and `EXTRA` together when returning the copy to your save container, then load it with v0.10.1.

## How do I edit one roster on a PCSX2 memory card?

Open **File → PS2 Save Editor…** and choose the `.ps2` card. If it has multiple supported saves, select the roster's directory. After editing, choose a new `.ps2` filename to keep a complete card copy, or a `.psu` filename to export just that save. Studio verifies the change and the other saves before publishing a card copy. If a write fails verification, your edits stay open for a retry.

From beta 81 the whole roster can be edited, not only names: **Rosters → Open PS2 save…** opens a PS2 roster save (a `.psu`, an extracted `BASLUS-20919…` folder, or one save on a `.ps2` card) on the same pages as an Xbox save: ratings, positions, depth chart, special teams, reserves, team settings, coaches, team copy and the rest. **Save PS2 save copy…** writes a new `.psu`, or a copy of the card when the save came from one, with the PS2 checksum. Before the copy is published, the Studio's independent verifier rereads it: the same files, the checksum, every roster table where it was, and for a card every page's error check and every other save byte for byte. PS2 franchise saves are not opened there yet. How the PS2 game reads these edits has not been checked in PCSX2; until it has, keep your original save.

## Which fixes can I select on my existing v0.9 standard disc?

**For everything new in v0.10, install it from your original game disc.** The update described here changes a copy of a v0.9 disc and brings only a part of v0.10. One complete update of the released v0.9 disc passed in xemu: a MyNFL league made on v0.9 loaded, was played and simulated, saved and loaded again after a restart. A league several seasons old was not tried. An updated disc starts in xemu, not in xbased, keeps v0.9's helmets, and its menu music may stay silent. Keep your v0.9 disc.

Open your original SOFTDRINK 2K28 v0.9 standard disc in **Build**. Choose any combination of **Boot save list: no freeze on a save with a bad name**, **Modern injured reserve (franchise)**, **Starting backfield cards**, **Gadget player on gadget plays**, **Franchise: CPU clubs draft and sign for need** and **Simulated injuries (all positions)**. The boot repair lets the game list healthy saves when another entry has a damaged name or type. Choose a new output file and click **Make my disc**. The Studio copies the released image and changes only the game program, the screen text and the roster layout. You can also run `tools/nfl2k5_modpack.py update-v09 --source ORIGINAL --out COPY` with the corresponding `--save-list-guard`, `--modern-ir`, `--backfield-cards`, `--gadget-play`, `--team-building` or `--sim-qb-injuries` flags. For other gameplay choices or a league artwork project, open your retail game disc and use **Build** or **Share → Customize**.

Every update, whatever you choose, also brings this release's franchise economy (practice squads of 16, contracts, the re-signing speech in real dollars), the season award vote with its Games Played credit for substitutes, player development (aging, retirement, draft-class ages, depth locks), the career history pool, compensatory picks, modern jersey numbers for players who join a team, the coach records fix, the Franchise load guard, the rookie face draw, SportsCenter news and the 18-week SportsCenter lines, the CPU kicking and fourth-down fixes, the opening-toss deferral fix, the SPECIAL returner fix, the modern stadium clock digits, the playoff overtime crash fix, the repair for the freeze at the end of a season when the owner wants two playoff wins, the playoff picture's "Missed Playoffs" label, the EDGE badge, the draft help line, the clipped-text fixes and team ratings that count everybody healthy outside a season. **Simulated injuries** on Realistic or Custom also brings the simulated-season realism, injuries at every position, game outcomes, simulated kicking, pass protection, the quarterback room and, with injuries above zero, computer trades at every position; Retail, or leaving it unset, keeps v0.9's simulation. CPU team building comes only with its own box. The update refuses any mix in which a new feature would run against an older one it was not built with. Copy a franchise save before you load it on another disc. Leave about 25 free blocks on the drive or memory unit you save to, because an older franchise takes more room when the Full edition saves it. If there is too little room, the game says so and keeps your old save.

The new playbooks and audibles need a full build from your original disc, or **Install SOFTDRINK 2K28**: an updated disc keeps the old audibles, bubble screens included, and the old counters and pistol tosses. These stay as they are on v0.9 too and need a build from your clean retail disc: the surer catches by open receivers, the straighter bullet passes, the broken tackle for your quarterback, easier running for you, the TV camera in games you only watch, the step for undrafted free agents, the lists for retirements and re-signings, the new teams in the Hall of Fame Game, the 128 MB start-up (an updated disc starts in xemu, not in xbased), the 16:9 picture (players, balls and stadiums stay about 15% too wide for their height, and the black border stays), MyCareer and the MyCareer Hub, the new menus, Auto Save, the Franchise History screen, the Team History footer and Player Progress's footer, folded career history, the scorebug effects, pass rush stats (the Offensive Line League Leaders), Front Office delegation, the Guardian overlay, the offset shotgun pitch flip, the saved kick holder override, and everything on the disc itself: the new rosters (Full: December 26, LITE: December 24) and portraits, faces, uniforms, the new helmet and face mask shapes, helmet side numbers, captain patches, hair styles, alternate fields, stadium art, the retail Gillette Stadium and the transparent prospect cutouts. The CPU quarterback reads, pocket escape and late-game clock also stay as v0.9 had them. An updated disc is a mix: it runs the new economy, awards vote and aging, and with Simulated injuries unset or on Retail it keeps v0.9's simulation, so its award and season totals can differ from a full v0.10 build. A disc built by a beta 81 preview, or any other SOFTDRINK disc that is not the released v0.9 standard disc, cannot be updated in place; build v0.10 from your retail disc.

One thing in MyCareer does change on an updated disc: your player keeps his team when the computer cuts its roster. The kick meter for your kicker or punter, and taking his kicks yourself after SuperSim, need a new disc built from your original game disc.

An updated disc does not get the repair for the black screen at the start of the halftime or postgame show. For that, install v0.10.1 or build a new disc from your original game disc.

After a two-point try, LAST PLAY still shows 15 yards on an updated disc. A newly built disc shows it right.

## Why does Free Agency show AUTO in my offseason?

The AUTO mark follows MyNFL's **Auto Sign and Cut** setting. In the original game, letting the Front Office handle Re-signing or Free Agency turns that setting on and never turns it back off. On the Full edition of v0.10 the Front Office puts it back the way it was (**Build → Front Office**, 128 MB only). A franchise that already carries the setting keeps showing AUTO until you turn **Auto Sign and Cut** off yourself.

## The Front Office signed my rookies and now my team is over the cap

On the Full edition your draft picks sign by themselves as soon as you draft them, whatever the cap, and step 6 of the offseason is the list of undrafted free agents. On LITE you still sign your picks in the Rookie Signing Period, and when you choose **Let the Front Office handle my signings** there, the game signs every one whatever the cap, as the original game does. Your team can then end the preseason over the salary cap, and the game shows its own message and will not start the regular season until you are under the cap with at most 53 players. Release or restructure players yourself, then start the season. v0.9 hid this by leaving **Auto Sign and Cut** stuck on, which cut your lowest-rated players without asking. To avoid it, leave cap room before the draft, or on LITE sign your rookies yourself.

## Why does an older franchise show tackles before Week 1 or fewer draft prospects?

An older cornerback-stat patch could award regular-season tackles during preseason, in the playoffs or to a corner who sat out. The current patch checks the season stage and whether the game credited that player with playing. A saved Player Card can still contain the old totals. If you kept a save from before those games, load a copy on the updated disc and replay or simulate forward. Once regular-season games have been played, the season total alone cannot identify which tackles came from the older patch.

Injured reserve has a similar carry-over on the Full edition. If a v0.9 franchise was saved during the regular season while a player it moved to injured reserve in the preseason was still out, v0.10 keeps the older count for him. He can need as many extra regular-season games before returning as the preseason games already played when he was placed. Players placed on injured reserve on v0.10 are counted from the first regular-season game.

In **Rosters**, open the signed franchise save and select **Draft Class** to see its named prospects. The overview lists empty draft slots separately. **Franchise → Upgrade** can add room for future classes, including when the game already resized the save. Choose your current disc, preview the changes and write a new signed save folder. The preview reports how many draft-class records it can add. Already-generated prospects and picks stay with that franchise. To regenerate a particular class with the updated disc, start from a backup made before the game generated it.

## I use the native PC or Android port or a separate Mod Manager

Those programs have their own version numbers. In a report, include the program name and version, pack filename, platform, renderer, a screenshot and whether it also happens with a clean game. For a Manager-built disc, include the Manager version and the roster and calendar options. Trophy Room music is a selectable build setting.

The native Windows port's 0.8.1 hotfix covers controller icons appearing on uniforms, music startup, fullscreen and renderer recovery. One player who saw a blank frame in Direct3D 12 got a picture using Vulkan. The port lists its Windows log folder and gives separate Android update instructions. Its release notes identify v0.9 as a supported pack. Android save-space, overwrite or delete failures need the Android port version and its own save location. Keep a separate copy of the save before testing. [Native port hotfix and log locations](https://github.com/MatthewJeff2002/2K5Remade/releases/tag/v0.8.1)
