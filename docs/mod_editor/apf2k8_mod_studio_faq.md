# APF 2K8 Mod Studio FAQ, beta 81.1

Use the [Getting Started guide](apf2k8_mod_studio_getting_started.md) for the complete page order
and first build. This studio edits your own USA Xbox 360 **All-Pro Football 2K8** dump.

## Is this the 2K5 studio? Which emulator do I use?

APF 2K8 uses **Xenia**. ESPN NFL 2K5 uses its separate studio and **xemu**.
A built APF game is a complete extracted folder; open its **default.xex** in Xenia.
The studio does not claim to rebuild a bootable retail ISO. Keep the original game as source.

## Can I create formations and plays, as 7ET requested?

Yes. Open **Playbooks & Plays > Design Plays / Formations** for **Create formation** and
**Create play**. These are **experimental, off by default and limited to CPU books**.
They remain **UNWITNESSED in-game** on both BASE and Title Update 1.1; offline writer,
receipt and interface checks are the evidence. Existing tools and stock templates do not
establish unrestricted human/USER-book authoring or new arbitrary game AI.

## What is Play Calling, and how is it different from designing a play?

**CPU Play Calling** controls **which plays get called**. Select a team and offense or defense,
then review its book, situation weights, formation/play ratings, personnel and tendency.
Design tools change a play or formation; Play Calling changes selection among the available
ones. Schemes start from supported book data; review the proposed edits before applying them.
APF has no studio-wide Basic/Modern preset like the 2K5 studio.

A shared book can affect several teams. Read the shared-book notice or review an own-book
copy before staging. The call preview is an offline estimate with its stated assumptions,
not live-game probabilities. Weather ratios, tempo and coin-toss strategy are not established
by situation weights alone.

## Does the TE pass-fetch patch fix all CPU play selection?

No. It affects the last-resort fetch when normal selection has failed. It does not determine
successful normal calls. It remains experimental and off by default. Installation asks before
changing Xenia's patch setting, which can also activate other enabled patches. Formation
removal and personnel gaps have their own checks; a formation appearing in a book is not proof
that its weight lets it be selected in the situation you tested. Include team, book, down,
distance and the changed settings with reports about 5-2, heavy sets or missing tight ends.

## Can I import PS3 rosters and logos?

Use **Rosters & Players > Import PS3 Roster** and **Import PS3 bundle…** in the supported art
pages. Aszemple reported successfully importing logos and roster files from RPCS3. That supports
those import workflows, not every helmet view or gameplay situation. The source remains a
USA Xbox 360 game; importing PS3 content does not turn the studio into a PS3 disc builder.
Read the mapping and appearance review before applying changes to a roster or team.

## Is there a size limit for logo, jersey, shoulder and pants art?

Not for the finished build. Each texture package has a fixed place in the game's archive, and
the original art nearly fills it, so detailed art used to stop a build even at the right picture
size. The Studio now moves a package that needs more room to the end of the archive and points
the game's file directory at it. The art keeps its full detail and every shade. The build
receipt lists each moved package under `moved_textures`.

Pictures can be PNG files in RGB, RGBA, grayscale or palette format, in any size. The import
page converts them and tells you what it changed. A logo can come from one picture; the second
layer is optional.

## Why does my logo have swapped colors or look mirrored?

**Swapped colors.** A logo picture is a mask. The game fills its red, green and blue areas with
team colors, and every team has its own order: red is silver on one team and black on another. The
logo import window shows the order for the team that uses the logo. If two colors come out the
wrong way around, swap them in your picture.

**Mirrored on the helmet.** The helmet has one logo picture for both sides. Its left edge is at
the front of the helmet on both sides, so an animal faces forward everywhere, but letters and
numbers read backward on one side. This comes from the helmet model every team shares, and the
Studio cannot change it for one team. If a logo faces the wrong way on both sides, flip your
picture left to right.

## Is every green Editable label an in-game test result?

**Editable** describes an available authoring action. **Preview**, **Export-only** and research
or proof boundaries describe other limits. Read the capability's findings and runtime evidence.
Offline writing and reparsing establish the stated file changes; they do not establish all
rendering, gameplay or original Xbox 360 hardware behaviour. An unwitnessed label stays in
place until the relevant played result exists.

## How do I install or recover an update that failed?

On Windows, download and run the latest **Setup.exe** from the
[release page](https://github.com/cruuz/2k-football-mod-tools/releases). Keep your projects and
original game. If an assistant changed the installed studio, reinstall the official release;
that modified installation is unsupported. Use **Help > Check for Updates…** or **Get the update**.
Post the first error, studio version, selected changes and build result if it still fails.
Never post game files or a built game folder. Share the **.apf2k8mod** project instead.

## Why does my game stutter, look grainy or need a Title Update?

Performance and rendering settings belong to **Xenia**, as xemu settings do for 2K5.
Compare the original game with the same emulator setup. The studio's **Title Update 1.1…**
control accepts your Xbox 360 update package; the update is not shipped by the studio and is
not a PS3 update. Include the emulator version, BASE or Title Update 1.1, and settings with
played reports. Changing art or a CPU book is not an emulator performance fix.

## Can I make a menu radio show, a playable combine or any custom coverage AI?

The related community requests are roadmap/research unless a specific implemented control
and its scope say otherwise. Browsing audio or a practice remnant does not create a playable
mode. For 2K5-specific answers about dropped interceptions, MyCareer or Mud's menu-time radio
request, use the [2K5 FAQ](https://github.com/cruuz/2k-football-mod-tools/blob/main/docs/mod_editor/2k5_mod_studio_faq.md).
