# 2K5 Mod Studio v1.0 RC117: Getting Started (beta 81.1)

2K5 Mod Studio lets you modify your own legally dumped USA Xbox copy of
**ESPN NFL 2K5** without using a hex editor. Think of the source XISO as the
master copy: the app reads it, remembers your edits in a separate project, and
creates a new modded copy when you click Build. It never writes changes into
the master.

The studio accepts validated USA retail ISO layouts without treating harmless wrapper
padding or partition placement as different game content. Stadium Studio,
visual and Crib originals, and private audio safety data share the same
independently verified cache. The app still guards the exact file you selected
for read-only scans, recovery, and Build, and a built copy keeps that source
container's actual size.

Use **Help → Report a bug…** to open the [Studio issue tracker](https://github.com/cruuz/2k-football-mod-tools/issues). To ask a question or share a patch, join the community Discord: <https://discord.gg/FkNSKRAKch> (also **Help → Join the Discord…**).


## Python packages for portable installs

Windows Setup includes its own Python 3.12.10 and NumPy 1.26.4 with the other
Studio packages. Update now installs the complete new Windows runtime too.
If a bundled package is missing, reinstall the latest Setup.

The Windows `.bat` launchers in a source ZIP or portable archive now set up a
private `.venv` beside the application on the first run. They install
`packaging/requirements-studio.txt` automatically (about 110 MB to download,
about 400 MB on disk) and need 64-bit Python 3.11, 3.12 or 3.13 from python.org plus
an internet connection. A source ZIP also downloads the reviewed data files
the Studio needs from the same release (about 65 MB); a portable archive
already contains them. No administrator rights are used. To repair that
runtime, run `2K5-Mod-Studio.bat --setup`; to use a different interpreter, set
`MOD_STUDIO_PYTHON` to its full path before running the launcher.

The Linux tarball contains application files and no Python runtime. Use Python
3.11, 3.12 or 3.13 with `packaging/requirements-studio.txt`. It pins NumPy
1.26.4 on 3.11 and 3.12 (the same version as CI and Windows Setup) and NumPy
2.3.5 on 3.13, which has no NumPy 1.26 build; the same project builds
byte-identical discs on Python 3.12 and 3.13. From the extracted application
folder:

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install -r packaging/requirements-studio.txt
```

The launcher selects this `.venv`, or the interpreter set by `MOD_STUDIO_PYTHON`.
Install packages into that same interpreter. A missing NumPy package leaves the
studio usable; actions requiring it explain the package and install command.
Portable updates retain the selected local runtime and all its site-packages,
including NumPy. An external interpreter remains your responsibility.

## First disc: open, choose, build, play

1. Click **Open game disc…** and choose your untouched USA Xbox disc image. Wait for **Disc open**.
2. Open **Build & Share** in the sidebar (or press **Customize** on **Home**) and choose a **Starting point**.
   **SOFTDRINK 2K28 (recommended)** downloads the editable files of the release (about 0.4 GB) and checks everything it
   contains; uncheck or change anything. **Basic** is the 2004 game with fixes. **Advanced** adds updated gameplay and the 2026 season;
   **Experimental** adds further experiments. Read the selected changes and their help before building.
   These three choose gameplay, franchise and presentation changes. They do not add the SOFTDRINK 2K28
   pack (its edited rosters, uniforms, stadium art and moments). For the finished release use **Home → Install
   SOFTDRINK 2K28** ([steps](install_softdrink_2k28.md)).
   All three presets also cut the Crib down to the Trophy Room (its shops are removed). To keep the whole Crib,
   untick **The Crib: keep only the Trophy Room (removes the shops)** under **Gameplay** before you build
   ([FAQ](2k5_mod_studio_faq.md#can-i-keep-the-whole-crib-with-its-shops)).
3. In **Build**, check **Save disc copy as**, then click **Make my disc** and review the confirmation.
   If that button is unavailable, the sentence beside it explains what is missing.
4. After **Disc ready**, use **Play latest disc in xemu**. Configure xemu first if prompted,
   or open the new image in xemu yourself. Your original game disc was not changed.
5. Save your project to keep editing. If a build fails, use **Copy Build summary** and post it
   with the first error. The [2K5 FAQ](2k5_mod_studio_faq.md) covers installation, freezes,
   dropped interceptions, equipment and other community questions.

## Pages in sidebar order

| Page | What you can do |
| --- | --- |
| Home | Install SOFTDRINK 2K28 with one button, go on with your last game file, or press Customize for every other page. |
| Build & Share | Install SOFTDRINK 2K28 (Install & Share), choose a starting point, review all changes, Make my disc, copy the Build summary, or share a patch. |
| Rosters | Edit disc or save players, depth charts, checks, franchise data and NFL Moments. |
| Names, Numbers & Faces | Find portrait, face and number artwork. |
| Text & Team Identity | Edit game text and preview Position Names (EDGE) and modern mode names. |
| Uniforms & Equipment | Edit uniform sets, team kits, equipment colours and helmet finish. |
| MyCareer | Create MyPlayer and review MyCareer settings. |
| Stadiums | Browse stadium scenes and export supported artwork or Blender workspaces. |
| Field Art & Create-Team Art | Edit field logos and Create a Team artwork. |
| Presentation | Edit scorebug images, the ESPN scorebug and ticker, or commentary. |
| Scorebar | Edit the scorebar layout and artwork. |
| Menus & UI | Browse menu artwork and supported replacements. |
| The Crib | Edit supported Crib artwork and music. |
| Gameplay | Open Game Fixes, Throw Distance & Arc, Saves & Sliders, and Senior Bowl. |
| Playbooks & Plays | Browse plays and install or export playbook packs. |
| Create a Play | Design plays with the wizard and its Info reference. |
| Audio | Browse audio cues, add Music, or Replace a Sound. |
| All Textures | Search the full texture catalog. |
| Models | Export models to Blender and check supported imports. Read the import scope before building. |
| Animations | Export animations and check the supported import formats. |


## Before you begin

**Accelerated clock (Madden style)** is optional and off in every preset.
Enable it in Gameplay > Game Fixes or Build & Share, then choose **Minimum Play Clock Time**
(25, 20, 15 or 10 seconds; start with 20). When the computer takes the snap (its own
team, Coach Mode, or MyCareer at another position than quarterback), the play clock never goes
below 15 seconds, because it needs that time. Build a fresh copy and choose 15-minute
quarters in the game. A huddled play call runs the play clock down to that minimum
and takes the same time off a running game clock. A stopped game clock stays stopped.
No-huddle and the final two minutes of a half or overtime keep normal clock management.
Offline native checks pass; full-game pacing remains experimental and unwitnessed.

You need:

- an unmodified USA NFL 2K5 Xbox XISO dumped from your own disc;
- PNG editing software such as GIMP, Krita, or Photoshop;
- free disk space for a second full XISO; and
- xemu if you want to launch a build directly from the app.

On Windows and macOS you need no terminal; on Linux and the Steam Deck you type two commands (see above). Every release-candidate package is assembled
from an exact file-by-file allowlist and must pass the retail-free gate before it
is published; the gate reports the package's final file and byte counts and
refuses retail game bytes. The app creates private indexes, previews, and
originals from your XISO on your computer; do not share that private cache.

### Which disc image works

The studio takes a dump of the **retail USA disc**, in either shape it normally
comes in: an extracted `.xiso`, where the game partition is the whole file, or a
raw/redump dump that still has the video partition in front (the game then starts
at 0x18300000 or 0x0FD90000, and the studio finds it). A raw dump being a
different size from somebody else's is expected and fine.

Two other things arrive under the same `ESPN NFL 2K5 (USA).iso` name and are not
the same:

- a **repack**, where somebody unpacked the disc and rebuilt the image. The file
  bytes are still retail but they sit at other sectors. Build & Share works on
  one, because every writer finds its file through the disc directory, but a
  `.2k5patch` cannot: a patch addresses bytes by their position in the game
  partition, and a repack moved them. Build the mod yourself instead of applying
  a patch file, or rebuild the image from the original dump. The SOFTDRINK 2K28
  pack is different: it carries the finished files, so Install SOFTDRINK 2K28
  accepts a repack (and a raw or untrimmed dump). It needs one image file, not
  an extracted game folder; turn a folder into an xiso first.
- a **pre-modded image**, where somebody's roster or gameplay mod is already in
  `default.xbe` or `vc_53450030/0`. The studio's writers start from retail bytes,
  so a build refuses. Start again from a clean dump of your own disc.

You do not have to work this out yourself. The Build tab's source line and the
Apply panel both name your image as soon as you choose it: *retail dump (xiso)*,
*retail dump (raw/redump with video partition)*, *repacked disc*, *modified disc*,
*disc built with 2K5 Mod Studio* (a SOFTDRINK or Customize disc; a released
SOFTDRINK disc is named, for example *SOFTDRINK 2K28 v0.8 (a released disc)*),
or *unknown image*, with a sentence saying what to do. Every refusal quotes the
same line, so a failure says which disc you handed it and not just how many bytes
disagreed. A disc the Studio built is not a starting point: to change it, build
again from a dump of your own retail disc.


**Hi-res pack.** Not seen in the game with every kind of picture yet. This optional Build choice is
off in every preset. Put a `Hi-res` folder beside your project, then choose
that folder in Build. Use `scorebug.png` at 128 x 128, `field_logo.png` at
512 x 512, and `helmet.png` at 512 x 512. Missing files leave their targets
unselected. The field logo is created-team logo 33 in dry weather; the
helmet is uniform `00H0.IFF`'s Standard/A `helmet00`. These are specific
pilot assets, not all teams. An NFL 2K5 `.2ktexmaster` with the same basename
can replace each PNG; choose one extension per target. Keep the atlas
arrangement and seams. `2x detail` installs larger textures. `Original
size` builds your retained artwork at the native dimensions. Keep the same
folder for replay or downscaling, and use your original disc to change art
or restore retail bytes. 128 MiB support is unavailable. Set xemu's
rendering resolution separately; this choice has no played witness yet.

See [the Hi-res pack guide](nfl2k5_hires_pack.md) for the complete limits.


## Make your first edit

1. Open **2K5 Mod Studio** from the desktop application menu.
2. Click **Open game disc…** and choose your untouched USA NFL 2K5 XISO.
3. Wait while the app creates its private local index. This reads the game but
   does not change it.
4. Choose a category from the left sidebar. **Uniforms & Equipment** is the
   easiest place to start.
5. Search for an asset and select it to see its preview, dimensions, product
   status, and ownership notes.
6. Click **Export PNG** (or the matching Export button for text/audio). Start
   from that exported template whenever possible.
7. Edit the exported file. For an image, keep its exact canvas size and expected
   color/alpha layout. For audio, keep the exact channel count, sample rate, and
   frame count shown by the app. For text, stay under the displayed allocation
   limit.
8. Click **Replace** and choose your edited file. Dragging a PNG onto a supported
   image preview also works. A **Modified** badge means the replacement is
   staged in your project but has not touched the source XISO.
9. Repeat for any other assets. Use **Undo**, **Revert**, or **Revert All** if
   you change your mind.
10. Click **Save** to name your first shareable `.2k5mod` project. It contains
    your replacement files and logical edit metadata, never original game
    assets. After that, **Save** / **Ctrl+S** updates that named project directly;
    use **File → Save Project As…** to make a separately named copy.
11. Click **Make disc from project**, choose a new filename, and wait for the success
    message. The output is published only after the internal build check passes.
12. Click **Play latest disc in xemu** if xemu is configured, or select the newly built
    XISO from xemu yourself.

### Keep a high-resolution texture master

In **Portraits & Faces**, **Create-a-Team Field Art**, **Scorebug
Presentation**, and **All Textures**, an external image import enables **Save
high-resolution authoring master…**. Choose 4x (recommended) or 2x and a new
`.2ktexmaster` filename. The editor never overwrites an existing master.

The sidecar keeps your exact original file, the exact staged native PNG, and
the resize/crop transform. Its high-resolution PNG is rendered from your
original, not enlarged from the Xbox texture. If you then use **Edit…**, the
original stays in the bundle and changed native pixels are recorded as an
explicit edit layer. The game build still uses the catalog's native size.

Current `.2k5mod` projects do not embed full-resolution sources. Save the
sidecar before switching sources or projects. Uniform Sets, Team Kit, Stadium,
and other specialist panels do not offer this action until their controllers
retain the same exact source/transform evidence. This sidecar is not an RPCS3
or xemu texture pack.

## Keyboard access and readable layout

You can move between the two parts of the interface used most often without
reaching for the mouse:

- Press **Ctrl+F** from any workspace to focus that page's search box. Existing
  search text is selected, so typing immediately starts a new query. If the
  current page has no search box, the status area tells you to use **Ctrl+1**.
- Press **Ctrl+1** to focus the left **Modding categories** list. Use the Up and
  Down arrow keys to move through Home and every other page.
- A bright focus outline marks the focused category list, asset list, or
  component tree. This is the keyboard equivalent of seeing where the mouse
  pointer is before clicking.

The category sidebar, current-operation status, progress bar, build control,
and xemu launch control include concise labels and instructions for assistive
software. The header and footer can expand for larger desktop fonts instead of
forcing every label into one fixed-height strip. Category rows and primary
controls also use roomier spacing and padding for easier scanning and targeting.
At unusually large system scaling, maximize the window to give asset details
and previews the most usable room.

## Edit a Supported Team Kit

The **Supported Team Kit** panel in **Uniforms & Equipment** moves all 39 parts
with proved writers between Mod Studio and GIMP without making you export and
import them one at a time. The existing per-component **Export PNG**,
**Replace**, and **Revert** buttons remain available when you only need one
small change.

1. Select a physical uniform set in the left list. Use Ctrl-click or
   Shift-click if you want several unrelated physical sets.
2. Choose the scope:

   - **Selected physical set(s)** exports exactly the highlighted set rows;
   - **HOME kit** or **AWAY kit** resolves that side for the selected team's
     style/variant; or
   - **HOME + AWAY kit** exports the paired sides together.

3. Choose **Editable folder** for ordinary GIMP work, or **ZIP hand-off** when
   you need one deterministic file to move between computers.
4. Click **Export Team Kit**, read the private-export warning, and choose a new
   destination. Mod Studio never overwrites an existing folder or ZIP.
5. Open `EDITING-GUIDE.md` inside the export, then edit only PNGs below
   `SETS/`. Do not rename files or change `team-kit-manifest.json`. Remove any
   editor backup/sidecar files before import because undeclared files are
   refused.
6. In GIMP, preserve each PNG's exact canvas size, RGBA mode, transparency,
   existing UV islands, seams, blank margins, and orientation. The exact body
   region represented by every pixel is not fully decoded, so use the exported
   source art as the registration template.
7. Back in Mod Studio, set the format selector to match the folder or ZIP you
   are returning, then click **Import Edited Kit** and choose it.
8. Review the completion message. All files are checked before anything is
   staged. Only decoded RGBA pixel changes become replacements, and the entire
   import is one **Undo** action. If every PNG is unchanged, no edit and no Undo
   entry are added.
9. Save the resulting `.2k5mod` project, then Build normally.

Every physical set has **39 writable components**: torso/jersey, sleeve,
pants, both live helmet families, jersey/helmet/arm digits 0-9, the horizontal
nameplate atlas, and three separate Team Select cards. The live textures and
Team Select pictures are different storage: changing one never regenerates the
other. Edit both `helmet00` and `helmet02` for complete player-model coverage.
Mud palettes are derived during the normal visual build from the edited clean
uniform art.

The package also contains **45 equipment references that are not part of that
writable bundle**: socks (clean/mud), elbow pads, gloves, long sleeves, shoes,
and wristbands. Select a physical set in **Uniform Sets**, then click **Browse
45 Equipment Textures**. Mod Studio opens the existing **All Textures** browser
already filtered to that exact selector; add `socks`, `gloves`, `shoes`,
`sleeves`, `pads`, or `wristbands` in the same search box to narrow it. This is
one canonical list, not a second import path. All **28,530** references across
the 634 physical sets keep the existing preview, Export, Edit, dialog/drag-drop
Replace, Revert, project save/load, and modded-XISO Build behavior. They are
labelled **Editable** only when the reviewed descriptor is compressed,
swizzled P8; any future unsupported format remains **Preview / Export only**.

Equipment variants inside one TSET share the retail shape/mip indices and own
separate colour palettes. Import therefore projects your image onto that proved
shape and changes only the selected palette. Every unselected sock/glove/shoe
variant remains byte- and pixel-identical. Highly detailed or noisy art may use
fewer colours so the complete VC-LZ TSET stays inside its original fixed span;
if even a usable two-colour result cannot fit, Build refuses it with a clear
message. The five global `shoes_taped`/`wristband_qb`/`elbowpad_*` targets in All
Textures are different standalone assets and keep their full P8 writer.

**Which package the game actually reads.** The executable binds team-coloured
variants (`shoes09`, `shoes10`, gloves 5-8, elbow pads 5-7, long sleeve 3,
wristband 9, socks) from each team's own uniform package, so importing one of
those changes that package only. The generic variants (Edit Player shoe Styles
1, 2, 4 and 5 = `shoes01`, `shoes04`, `shoes02`, `shoes03`; gloves 1-4; elbow
pads 1-4; long sleeves 1-2; wristbands 1-2, with their mud versions) are looked
up without a team: the game takes the copy inside the most recently loaded
uniform package, which in a game is the away team's package for every player
on both sides, and on the Edit Player screen is the viewed team's Current
Uniform package alone. That is why a shoe imported into one package showed on
the Edit Player preview and nowhere else. Importing a generic variant now stages
the same artwork into every package the game can read it from (all 317 away
packages and the 85 home Current Uniform packages, plus the selected set) as one
undoable edit; the import message and receipt list them, Revert on any of them
reverts them all, and Build compiles each distinct retail span once.

Each physical set also owns four **separate presentation textures** that are
not part of Team Kit's 39 live/card components:

| Resource | Size | Editor label |
| --- | ---: | --- |
| `logo` | 128×128 | Team Logo: Presentation |
| `chiclet` | 64×64 | Team Chiclet |
| `splayer` | 256×128 | Team Player Banner |
| `flipchip` | 64×64 | Team Flip Chip |

Open **All Textures → Team Presentation: Menu / UI**, or search a team name,
abbreviation, selector such as `21H0`, `menu logo`, or one of the four resource
names. All 2,536 records across 634 sets support preview, Export PNG, Edit,
dialog/drag-drop Replace, Revert, project save/load, and the composed XISO
build. A differently sized image goes through the same resize offer as other
visual imports before the fixed-size replacement is staged.

These resources are different bytes from `helmet00`/`helmet02`, jersey art,
and the three pre-rendered Team Select cards. Static `logo` and team-chiclet
lookups establish presentation/UI use, but not every exact screen consumer is
mapped, so the editor uses the honest umbrella label instead of claiming that
one texture controls every menu. Edit the live/card targets separately when
you want those views changed too.

The game also carries **1,755 team-linked menu, mini-card, franchise, and
draft logo surfaces outside the uniform packages**. These are now separate,
typed All Textures entries instead of being hidden behind the three aggregate
archives:

| Family | Count | Size | Find it with |
| --- | ---: | ---: | --- |
| Full menu team logo | 317 | 256×256 | `menu logo`, team name, or `logo_21_0` |
| Compact menu team logo | 317 | 64×64 | `compact team logo` or `logo_s21_0` |
| Shared menu flip chip | 317 | 64×64 | `flipchip` or `playoff picture` |
| Home/away mini card | 634 | 64×64 | `mini helmet`, `mini card`, or `21H0` |
| Franchise-office team logo | 85 | 256×256 | `franchise logo` or `coach desk` |
| Draft/PDA team logo | 85 | 64×64 | `draft logo` or `pda logo` |

Open **Team Logos, Menus / Presentation**, **Team Mini Cards, Menus /
Presentation**, or **Franchise & Draft Presentation**. Each entry shows its
team asset code, known team/style owners, exact archive, and statically
established consumer scope. A complete screen-by-screen consumer map is not
proved, so these rows keep the honest presentation/menu umbrella label;
franchise-office logos are deliberately not labelled midfield art, because
stock midfield graphics are a different resource family.

All 1,585 entries from `logos.cdf`, `mini.cdf`, and `flipchip.cdf` use raw P8
fixed slots. Replace preserves the wrapper, descriptor/system bytes, complete
resource span, and the 96-byte slot padding while regenerating only swizzled
indices and the palette, so a raw menu logo cannot fail with a VC-LZ size
error. The 85 draft/PDA entries use their existing compressed P8 spans and
the normal bounded compression recovery. Preview, Export, Edit,
dialog/drag-drop Replace with resize, Revert, project save/load, and composed
XISO Build are available for every one of these menu and draft/PDA entries.

The 85 `NN_teamlogo_00_h0` franchise-office rasters are editable presentation
textures in the **Franchise & Draft Presentation** group, each replaced inside
its exact compressed P8 span. Their consumer scope is statically established
the executable binds them to the `FRANCHISE2` / `coach_desk` scene's
`teamlogo` element: and their ownership as stock midfield team logos remains
unproved, so the editor does not relabel franchise-office art as field art.

## Set facemask, faceshield, and turtleneck colours

1. Open **Uniforms & Equipment → Colours & Other Tools**.
2. Search by team name, abbreviation, or selector, then choose the exact
   physical uniform set. HOME, AWAY, alternate, and throwback records are
   independent.
3. Pick **Facemask / faceshield colour** and **HI_turtleneck colour**, then
   click **Apply to project**. The status line repeats the selector and values
   that were staged.
4. Repeat for any other sets, save the `.2k5mod`, and Build normally. Revert on
   this panel restores only the selected set; Revert All restores every edit.

The game stores two proved words in each set's `Unif` record. Word 0 jointly
controls the facemask and faceshield; Mod Studio does not invent a separate
visor control because no independent visor field has been proved. Word 1 is
`HI_turtleneck`. Shareable projects contain only the logical set selector and
your two ARGB choices. Raw retail bytes and physical offsets remain private and
are resolved and verified from the source XISO during Build.

A Team Kit folder or ZIP is a **private working export**. Its templates may
reproduce retail artwork from your own disc, so do not upload, publish, or send
that bundle to other people. The shareable artifact is the `.2k5mod` project,
which contains only your authored pixel-changed replacements and logical
metadata: never the exported source templates.

The manifest is bound to the exact source XISO SHA-256 and to the working pixel
baseline that existed at export time. Import it while that same source and
baseline are active. If you load a different dump, change/revert one of those
components after export, or load a project that changes the baseline, export a
fresh Team Kit before importing. This prevents an old bundle from silently
overwriting newer work.

## Autosave, recent files, and crash recovery

You do not have to remember a terminal command or recovery folder. After every
successful authored change, Mod Studio quietly writes a private
`unsaved-recovery.2k5mod` using the same validated, replacement-only format as
**Save Project**. It is bound to the SHA-256 identity and local path of the XISO
that owns the edit set. The autosave contains your PNG/WAV/text replacements
and logical selectors; it does not contain original game assets, an XISO, or
private previews.

If the app or computer stops unexpectedly, the next launch offers **Recover
Edits**, **Not Now**, or **Discard Recovery**. Recovery first reopens your own
XISO and refuses to apply the project if its source identity differs. If the
XISO was moved, **File → Recover Unsaved Edits** tells you the exact path that
must be restored; the recovery project is kept until you explicitly discard it
or save/replace the working set.

The **File** menu remembers up to eight recent XISOs and eight recent named
projects. Paths are private local settings and are not written into shareable
`.2k5mod` files. Before opening another XISO, opening another project, or
closing the app with changes that have not been saved under a project name,
Mod Studio asks you to **Save Project**, **Discard Edits**, or **Cancel**. A
cancelled or failed source/project load leaves the current session and recovery
snapshot intact.

## Named projects, Save, and Save As

Opening or naming a project turns it into the active document. Its filename is
shown in the window title; an asterisk means the working document differs from
the last successful named save. **Save** / **Ctrl+S** updates that exact active
project without asking for its filename again. **Save Project As…** /
**Ctrl+Shift+S** always asks for a new destination. A recovered edit set is
intentionally **Untitled** until you name it.

Fast Save remembers the filesystem identity of the project you opened or last
saved. If that file is deleted, replaced with a link, or changed by another
program, Mod Studio refuses to overwrite it and tells you to use Save Project
As or reopen it. A failed save leaves both the existing file and the working
edit set intact.

One project may contain at most **25,000 combined visual and audio edits** and
**1 GiB of authored replacement payloads**. These are simultaneous-project
limits, not catalog limits: every indexed asset still remains browsable and a
large conversion can be split into smaller shareable projects. Mod Studio also
checks the ZIP's total declared expansion and available staging space before it
extracts anything.

The asterisk tracks document history, not only the current replacement count.
For example, if a named project contains one edit and you choose **Revert All**,
the footer reads **No edits • unsaved** and Save remains available. Saving then
publishes a valid empty, replacement-only project so the old edit is actually
removed from that project. Private recovery supports the same empty state;
Build remains disabled until at least one replacement is staged.

## What the status labels mean

- **Editable** means Export, Replace, Revert, project save/load, and Build are
  supported for that row.
- **Preview/Export-only** means the app can safely show and export the asset,
  but does not yet own a safe replacement contract.
- **Proof boundary** identifies a reviewed witness that is useful for auditing
  but is not itself an authoring action.
- **Research boundary** keeps unresolved ownership visible without pretending
  that a safe writer exists.
- **Modified** means your current project has staged a replacement for that
  asset.

These labels come from the same capability registry used by the build system.
The current registry has 124 cross-title rows, including 86 Xbox NFL 2K5
capabilities and the separate PS2 save-import bridge. No current 2K5 capability
is labeled Coming Soon, and an asset never becomes writable merely because it
has a preview.

## What v1.0 covers

The complete 19-page sidebar is present even where a feature remains read-only.
The whole-game resource browser is the fallback home for anything that does not
yet have a specialized editor, so indexed assets are not hidden.

### Uniforms, players, identity, fields, and presentation

- The visual catalog includes all **28,530 package-local uniform-equipment P8
  palettes** as editable assets alongside uniforms, portraits, live faces,
  create-team field art, scorebug/presentation art, and Team Select cards.
- **Supported Team Kit** exports/imports all 39 writable components for any catalogued
  physical set, including paired HOME/AWAY kits. Imports validate the complete
  source-bound bundle first and stage pixel changes as one Undo action.
- Uniform gameplay textures and Team Select cards are separate. Replacing a
  jersey or helmet does not automatically repaint the card shown before a game.
- Team/player identity uses same-allocation text. The app shows the maximum
  space available and rejects a longer value without changing the project.
- `digital_font` is shared presentation art. Editing it can affect screens
  beyond the field scorebug.

### Text and rosters

- Open **Rosters & Players → Players & Numbers** for current and historical
  roster editing. Portrait and live-face textures remain beside it under
  **Portraits & Faces**. **Text & Team Identity** now stays focused on the
  universal fixed-allocation text browser, so the same roster tools are no
  longer filed under two unrelated concepts.
- **All Text** searches 716 recognized banks and 23,346 decoded strings. Exactly
  20,074 strings are Editable; 3,272 remain read-only with a reason.
- **Current Roster Players** gives every current player an explicit searchable
  row with current name, number, face-shield type, status, Export, Apply, and
  Revert controls. All 2,547 current jersey numbers and face-shield selectors
  are Editable, including all 68 secondary-pool rows. Primary same-allocation
  names are Editable; secondary-pool names remain read-only because their text
  allocation is zero.
- **Face shield is per player:** choose **None**, **Clear**, or **Dark**. It is
  not a HOME/AWAY visor tint or color picker. The editor refuses reserved raw
  value `3`, preserves every unrelated bit in the shared player word, and
  composes simultaneous jersey/face-shield edits into one write. A loaded
  roster or franchise save may override this disc-default value.
- **Historical Teams & Players** exposes all 75 historical ROST resources and
  3,975 historical players.
- Across the current and historical views, all **6,522 jersey-number assets**
  are covered exactly once and Editable through masked number-bit writeback.
- NFL Moments titles, historical descriptions, objectives,
  and dates are Editable. Team selectors, scenario values, and unlock logic
  remain inspect-only because their selector/unlock ownership is not proved and
  they are not ordinary text.

### Stadium Studio

Stadium Studio lists **477 scenes**. You can orbit, pan, and zoom a derived 3D
view, click a surface to identify its owning texture, then Export, Replace, or
Revert that texture in the same panel. All **23,838 indexed P8 texture
occurrences** support the bounded project/build route.

The proved full scene also supports a deliberately narrow model round trip:

1. Select it and choose **Export model (glTF)…**.
2. Keep the exported `.gltf` and `.bin` together, then move existing vertices
   in Blender. Do not add/remove faces or vertices, weld, subdivide, decimate,
   rename/remove meshes, or apply a topology-changing modifier.
3. Choose **Import edited model…** and select the edited `.gltf`.

Mod Studio compares the complete triangle topology and vertex counts before it
stages anything, then writes only the catalogued position lanes. The game's UV,
material, collision, selector, LOD, and other stream bytes stay untouched.
Texture and geometry changes in that same scene are composed before one fixed
SCNE rebuild. This is not arbitrary model swapping and cannot install a new
topology. The source-derived position recipe remains private: build it locally;
it cannot be saved inside a shareable `.2k5mod`.

Each SCNE resource must retain its original compressed allocation. If an
unusually noisy texture or edited position stream cannot fit, the app refuses
it with an actionable message instead of creating a risky build.

The first Stadium visit derives private glTF/PNG data from your own source
cache. This can take 10-30 minutes and use roughly 750 MiB. Completed scenes are
checkpointed so generation can resume after an interruption. These derived
models/textures stay private and are not part of a shareable project.

### The Crib

The Crib lists **498 assets**:

- 242 raw Team Item P8 textures, including all 128 Team Photos;
- 68 standalone P8 textures, including the reflection and linear ticker; and
- 188 material/submesh-owned P8 surfaces across 36 SCNE scenes.

All **498 are Editable** through their original fixed allocations. Extremely
flat or heavily noisy/dithered art can exceed a compressed slot; simplify the
image if the app reports that boundary.

The **Models** tab also exports and imports position-only edits for ten exact
electronics meshes across seven scenes. Move existing vertices in Blender, but
keep every vertex count and face unchanged. UVs, materials, collision, indices,
normals, other registers, and topology remain original game data. This can
reshape the proved meshes within their existing structure; it is not arbitrary
object or helmet replacement.

Crib preview/export/replace work and Audio preparation share one safe background
operation lane. While either owns it, the category list and global
source/project/save/build/undo/revert/close actions wait for that operation to
finish; this prevents one panel from changing the game session underneath the
other. Audio's waveform Cancel remains reachable when Audio owns the lane.

### Music: Add your music

Music has not been checked in the game yet. The editor checks the prepared files;
In-game sound quality remains unwitnessed.

1. Open your game source, then open **Music > Songs**.
2. Click **Add songs...** and choose your MP3, M4A, FLAC, OGG or WAV files.
   You can also drop several files anywhere on the Songs page. Use the original,
   best-quality copies you have. The editor prepares each whole song and matches
   its volume to the game's own music. If a converter is missing, install
   **FFmpeg, including FFprobe**, from **ffmpeg.org/download.html**, then restart
   Mod Studio. You do not need to convert files yourself.
3. Find your songs marked **yours**. Double-click a title to rename it or add an
   optional artist. Click that song's **Play** to hear the prepared sound the
   game will decode. Read any warning below the list. Use **Remove**, **Move up**
   and **Move down** to arrange your additions. **Save Music project** keeps your
   added audio, titles and Playlist choices together; **Open Music project**
   brings them back, even if you move or delete the original music files.
4. Open **Playlist** to choose what plays. New songs are checked. The box
   **Shuffle selected songs in menus, Crib and games** is grayed out in this
   version: with it on, the game's menus stay silent. The list can hold 100
   songs at a time; when it fills up,
   the newest additions take priority and all other songs stay in your library.
   You can choose a different selection here. A single import of more than 100
   new songs checks the newest 100.
5. Read the line below Songs, such as **“12 of your songs will be added; the
   game keeps its 66.”** Open **Build & Share** and build a new game copy with
   **Include my music library** selected. The Music page supplies the prepared
   files automatically. Songs may be up
   to 10 minutes each, with 200 songs in this view including the game's 66.
   Keep your Music project for reopening or sharing your added audio; a normal
   Studio project's saved Build choices refer to the local prepared files.

**Advanced: edit existing recordings** reveals the existing **Recordings**
page. Use it when you deliberately want to replace a particular original or
presentation sound. Its Replace, Restore, Undo, Redo and export tools retain
those fixed recording lengths. For adding a complete song, use **Add songs...**.
The advanced **Build music copy** includes added songs and recording replacements;
use Build & Share to include other selected game edits.

#### My song sounds crushed or like an old console

Three common causes are:

- **The supplied copy already lost detail.** An 8-bit conversion, a low sample
  rate such as 11 kHz, or a tiny MP3 can sound rough. Go back to the original,
  higher-quality file and add it directly. Converting a poor copy again cannot
  restore missing detail. The editor warns about these files and still lets
  you use them.
- **A complete song was put into Sounds or Recordings.** Some sounds there are
  short or use a different format. Remove that replacement or use Restore,
  then add the song with **Music > Songs > Add songs...**.
- **The original recording is very quiet.** The game's sound compression can
  add audible hiss to quiet passages. Automatic volume matching helps, but its
  boost stops at a safe limit. If you see **“This file is very quiet; the game
  will add hiss. Use a louder copy.”**, find a louder original or adjust the
  original's level without clipping, then add it again. Listen with **Play**
  before building.

### Audio

The Audio tab opens on **All Playable Audio** and has five scopes, so soundtrack
and commentary are no longer hidden behind the archive-resource browser:

- **All Playable Audio (54,421; default):** one searchable, pageable view lists
  all **850 standalone sounds first**, in their existing standalone order, then
  all **53,571 playable streaming ranges**, in their existing range order. The
  **Modified** filter covers both domains. Complete streaming banks and opaque
  raw containers are excluded because they are not individual playable sounds.
  Rows keep their normal type and actions, so selecting a standalone cue or a
  streaming range still shows its exact Play, Export, Replace, Revert, and WAV
  contract. **Export matching audio** publishes 1-256 matching rows as current
  playable WAVs with truthful per-row source/replacement labels. Raw `.bin`
  export stays in the dedicated bank/range scopes. **Meaning confidence** is
  disabled here because its 1/152/697 labels apply only to standalone sounds;
  choose **Standalone sounds** before using that filter.

- **Standalone sounds (850):** every `AUDO` cue is searchable, playable, and
  exportable as PCM16 WAV, and all **850 are Editable**. Menu Back keeps its
  separately reviewed route; the other 849 use exact, non-overlapping physical
  fixed slots. For 697 alias-related rows, the exact slot is known but the
  human/in-game cue meaning is not. Read the warning, identify the sound by
  playing it, and expect that a duplicate-looking row may be consumed somewhere
  other than its provisional label suggests. Use the **Modified** status filter
  to review only the WAV replacements currently staged for the next build.
- **Meaning confidence:** this is separate from edit status. Use the standalone
  filter to isolate **Menu Back route (1)**, **Reviewed labels (152)**, or
  **Provisional labels (697)**. Every row still owns an exact Editable physical
  slot; this filter says how much is known about its human label/runtime caller,
  not whether Replace is safe.
- **Streaming banks (17):** every known `AUSB` descriptor is searchable by
  family, including soundtrack/music, commentary/speech, stadium/PA/coach,
  broadcast/presentation, and ambient banks. Together they index **53,571
  ranges** across 16 external files. **Export Raw Bank** copies the exact `.bin`
  from your own game; it is not a playable WAV. That export contains retail
  audio bytes, never enters a `.2k5mod` project, and must not be distributed.
- **Playable streaming ranges (53,571):** every exact boundary pair inside
  those descriptors is independently searchable, playable, and **Editable**.
  **Replace** accepts a canonical PCM16 WAV with the exact channel count,
  sample rate, and frame count shown for that row, then encodes it into the
  existing fixed slot in a new copied XISO. **Export WAV** returns your staged
  WAV when Modified and otherwise privately decodes the source Xbox IMA blocks;
  **Export Raw Range** always preserves the original encoded retail span. The
  range number is an exact logical owner, not a recovered human cue name.
  Source-derived WAV/raw exports must not be distributed or put in a project.
  A `.2k5mod` stores only a user-supplied replacement WAV and the logical range ID.
- **Raw Bank Containers (9):** the universal index owns exactly three `BANK`,
  three `ABNK`, and three `WBNK` containers. Search, filter, page, inspect, and
  use **Export Raw Container** to copy one byte-exact `.bin` from your own
  source. These are whole opaque containers, not playable cues, so Play,
  Replace, Revert, and shortlist actions stay disabled. If the exact nine-row
  inventory cannot be established, the scope refuses to show a partial or
  misleading catalog. Raw exports contain retail bytes and must not be shared.

The selected-sound inspector keeps Play, Export, Replace, Revert, and the WAV
drop target pinned at the bottom. Long format contracts, exact IDs, ownership
warnings, shared-slot owner lists, and the all-850 replacement path scroll above
those actions instead of pushing them out of reach. Technical text remains
complete and selectable, so copying an ID or path never inserts hidden breaks.
Changing rows returns the inspector to the top.

Audio filters and shortlist controls use two compact rows. Nothing is hidden:
search/scope stay together, the family/status/meaning filters sit directly
below them, and shortlist add actions are separated from review/count/clear/
export actions. This keeps even the longest 256-sound labels inside the app's
normal minimum-width workspace without overlapping or shrinking a control below
its usable size.

#### Name and annotate sounds as you identify them

Every standalone sound and exact playable streaming range has a **Your cue
label & notes** card. Enter a custom title (up to 120 characters), a research
note (up to 2,000 characters), or both, then choose **Save label**. This is the
safe place to record a soundtrack title, commentary line, crowd reaction,
menu action, or replacement idea after listening. The custom title appears in
the Audio table with a pencil marker; the original game/catalog label and
stable cue ID remain visible in the details and tooltip.

Custom titles and notes are searchable immediately. Turn on **Labeled only**
to show just the cues you have identified; it works in All Playable Audio,
Standalone sounds, and Playable streaming ranges. Complete banks and opaque
raw containers cannot own a cue label because each contains multiple or
undecoded sounds. Shared physical WAV aliases still receive separate labels by
logical cue ID, even though replacing either alias changes their shared sound.

Labels are user-authored project metadata, not game edits. They save inside
the `.2k5mod`, survive Open Project and private recovery, and support individual
Clear, Undo, and Revert All. An annotation-only project can be saved and shared
without any retail audio. Labels never enable **Make disc from project**, never
change the source or output XISO, and never count as a Modified WAV. The header
reports cue-label and build-edit counts separately so this boundary stays
visible.

An unfinished title or note stays as a local draft while you change rows,
pages, or filters; return to that cue to continue, then choose **Save label** to
put it in the project. When you export a matching collection or Audio
Shortlist, its local ZIP manifest includes the custom title, note, and preserved
game/catalog name, and its playlist uses the custom title. The stable cue ID
and payload path remain canonical. The ZIP may contain retail-derived audio
from your own XISO and is still a private listening export: not a shareable mod
project: even though its label metadata is user-authored.

Typing in Audio search deliberately waits 220 milliseconds after the last
keystroke before rebuilding the result page. During that brief update, the old
visible row remains available for Play, Export, Replace, Revert, or adding that
one selected sound. Actions that mean “this page,” “all matching,” or another
page show an updating message and stay disabled until the displayed results
match the new search and filters. This prevents a fast click from acting on the
previous result count or previous page.

Play is bound to the sound and game source currently selected. Changing to a
different row stops Mod Studio's player; refreshing the same row leaves it
alone. A delayed WAV preparation result or error from an older row/XISO is
discarded, even if you later return to an asset with the same ID. Linux playback
requires one controllable helper-`ffplay`, `paplay`, or `aplay`. If none is installed, the
app explains what to install and does not open a separate player it cannot stop.

Select a standalone sound or one playable streaming range, then click **Load
waveform** for a visual overview of its current PCM16 WAV. Nothing loads
automatically, playback never starts, and drawing the waveform does not stage an
edit. If that row is Modified, the view comes from your staged WAV; otherwise it
comes from the private source-derived WAV. Use **Reload waveform** after an
outside file change. Complete banks and opaque raw containers cannot be shown as
one waveform because each contains multiple or still-undecoded sounds.

Waveform sampling is deliberately bounded, so a long soundtrack does not get
read into memory in full. **Cancel waveform** discards the result at the next
safe boundary. If the app first has to decode a source range, that in-process
decode itself cannot be interrupted; wait for it to finish safely. While Audio
owns that background operation, source/project changes, Save, Undo, Revert All,
Build, Launch, and closing are paused so none can race the current sound. The
Audio page stays usable so its Cancel control remains reachable.

Use **Soundtrack & music (136)** for a one-click view of every currently known
music range. These are exact bank/range identities, not recovered song titles.
**Export soundtrack & music (136)** saves that filtered collection as one WAV
ZIP. For any other view, **Export matching audio** becomes available when the
current filters contain 1-256 rows. The default mixed All Playable view exports
WAV only. Complete banks export as raw `.bin` from **Streaming banks**, ranges
can export as decoded WAV or exact raw `.bin` from **Playable streaming
ranges**, and standalone sounds export as their current WAV (your staged
replacement when Modified, otherwise the local source-derived WAV). Broader
results ask you to narrow the search or family so the app cannot accidentally
begin an enormous export.

Use the **audio shortlist** when the sounds you want do not share one filter.
Choose a playable standalone sound or indexed streaming range, then click **Add
selected sound**. **Add this page** adds every playable row currently visible;
the operation adds all of them or none of them if the 256-sound limit would be
exceeded. **Add all matching** collects an entire filtered result in one action
when it contains 1-256 standalone sounds or playable streaming ranges. It
rechecks the search, family, edit status, meaning confidence, count, and order
before changing the shortlist; existing selections stay selected once, and a
result that would exceed 256 adds nothing. A `★ Selected` status and the
**Selected _n_ / 256** counter make the curated set visible. Re-select a sound
to remove it, or use **Clear**. After Clear, the same button becomes **Undo**
and restores every cleared sound in its exact prior order. That one-level undo
remains available until you add/remove another shortlist sound or load another
XISO; browsing, searching, and a refused source load do not discard it.

Click **Review selected** to work only with the curated list. The review table
keeps the same order that will be exported. Use **Move up** and **Move down**
to arrange it, Play/Stop to audition an entry, or remove an entry without
returning to its original search. **Back to browser** restores the scope,
family, status filter, search text, page, and selected browser row you left.

The shortlist keeps its insertion order while you change searches, pages,
families, scopes, or load another project for the same game source. It is a
session convenience, not authored project data, and clears when another XISO is
successfully loaded. **Export selected WAVs** writes those exact IDs in that
order as one transactional WAV ZIP. Standalone rows use the current WAV, so a
staged replacement is included; streaming ranges likewise use the staged WAV
when Modified and the verified local decoder otherwise. Complete streaming
banks are excluded because one bank contains many
sounds: open **Playable streaming ranges** and select the ranges you want.

The full 136-range decoded music collection is about **1.22 GiB of WAV payload**
before ZIP compression. Allow roughly 3 GiB of temporary free space and expect
this export to take longer than a single cue. Exact raw-range export is much
smaller but is not directly playable in normal audio software.

Every collection ZIP is completed in private temporary storage before it
appears at the filename you chose; an error leaves no partial ZIP and an
existing file is never overwritten. Its `manifest.json` labels each entry as
`user_replacement` or `retail_derived`. When a bundle contains WAV entries it
also contains `playlist.m3u8`, whose relative entries follow the exact bundle
order; the manifest records its path and WAV count. A raw-only bundle omits the
playlist instead of pretending opaque `.bin` files are playable. A collection
ZIP is a local convenience
export, **not** a shareable `.2k5mod` project. It never enters project save,
Undo, recovery, or Build, and retail-derived entries must not be redistributed.

#### Replace a soundtrack, commentary, crowd, or presentation range

1. Choose **Playable streaming ranges**, then narrow the family/search or use
   the **Soundtrack & music** quick view. Play candidate rows to identify the
   sound you want; human cue names, loop rules, and mixer purpose are not yet
   decoded, so confirm by listening.
2. Export WAV as a shape/template reference, but do not redistribute that
   source-derived file. Create your own audio and make it canonical PCM16 with
   exactly the row's listed channels, sample rate, and frame count. Replace
   refuses even a one-frame mismatch or extra WAV metadata.
3. Click **Replace** or drop the authored WAV on the replacement area. The first
   audio edit on a newly indexed game may take roughly **20-35 minutes** while
   Mod Studio reads the XISO and creates two private, metadata-only source-audio
   safety indexes. This happens once, shows progress in the app, needs no
   terminal command, and never writes to the source XISO. Later edits reuse the
   private indexes.
4. If the detail panel says **Shared physical slot**, all listed logical owner
   rows change together. Replace, Modified status, Revert, Undo, Revert All,
   project save/load, and Build all treat that shared slot as one edit. Two
   aliases cannot supply different WAVs in one project/import.
5. Play or Export WAV again to hear/check the staged authored bytes, save the
   `.2k5mod`, then choose **Make disc from project**. The raw bank remains fixed-size;
   no bank repack, loop/mixer edit, or runtime cue-name claim is implied.

The private safety indexes cover every standalone cue and all **53,570 physical
streaming slots** behind the 53,571 logical rows. They reject exact source PCM
and unchanged source excerpts before a supplied WAV can be staged, saved,
loaded, or built. These large private digest files remain under the local
source cache and are never copied into the application, a `.2k5mod`, or a
release archive.

#### Batch-replace all standalone sounds or a selected Audio Shortlist

The replacement-pack card has three content modes:

- **All standalone sounds (850)** is the replacement-pack default. It creates
  the frozen v4
  metadata-only template for every standalone physical sound slot: Menu Back
  plus all 849 fixed-AUDO slots. The template includes exact WAV contracts,
  logical targets, current-edit baselines, the whole source XISO's SHA-256
  binding, and a human-readable `AUDIO-CUE-MAP.csv`. That map connects each
  generic replacement filename to its Audio-browser ID, display name, family,
  duration, exact WAV settings, edit route, and current runtime-meaning status.
  It contains no original WAVs, decoded game audio, physical offsets, private
  per-audio PCM fingerprint inventory, or rollback bytes. For 697 provisionally
  named rows, the physical slot is exact while the human meaning and runtime
  cue owner may still be unknown. Old v3 all-850 packs remain accepted.
- **Selected shortlist (1-256)** creates a v2 pack from the shortlist's exact
  visible order. Use it to mix standalone sounds with fixed-slot soundtrack,
  commentary, stadium, crowd, and presentation ranges.
- **Legacy 153-cue pack** keeps the original v1 pack byte-compatible: all 152
  previously exposed fixed-AUDO cues plus Menu Back, in their frozen order.

Complete raw banks are never eligible because a bank is a container, not one
replaceable sound. Use All standalone for bulk cue discovery or a complete
authoring hand-off; use Selected shortlist for a soundtrack collection or a
small hand-picked set. **All Playable Audio is a browser/export scope, not a
54,421-row replacement-pack template.** The v4 contract and canonical order
remain exactly the 850 standalone sounds; streaming ranges enter a replacement
pack only through the existing 1-256 selected-shortlist route:

1. For a selected pack, add 1-256 Editable standalone sounds or **Playable
   streaming ranges** to the Audio Shortlist. Use **Add all matching** when one
   filtered result contains the set you want. For example: choose **Standalone
   sounds**, set **Meaning confidence → Reviewed labels (152)**, then click
   **Add all matching (152)** to create the complete reviewed-label shortlist in
   one action. Use **Review selected** and Move up/down if order matters.
   All-850 and legacy exports ignore the shortlist.
2. In the replacement-pack card, choose **All standalone sounds (850)**,
   **Selected shortlist (1-256)**, or **Legacy 153-cue pack**. Choose
   **Editable folder** for local work or **ZIP hand-off** to move one template,
   then click **Export replacement template**. Existing destinations are never
   overwritten.
3. For the default v4 pack, open `AUDIO-CUE-MAP.csv` first. Filter its safe,
   single-line columns by `display_name`, `family_label`, or
   `runtime_meaning_status`, then use `replacement_path` as the exact destination
   for your authored WAV. Copy the CSV outside the pack before adding personal
   notes: the copy inside the pack is read-only, hash-pinned reference metadata
   and import refuses a changed or reordered map. You can paste `asset_id` into
   the Audio search box to play or privately export the matching original from
   your own XISO. Every standalone sound's detail card also shows its exact
   all-850 `replacements/NNN__selected-audio.wav` destination; choose **Copy
   pack path** or press **Ctrl+Shift+C** instead of retyping it. Streaming ranges
   and raw banks do not show that action because they are not members of the
   all-850 standalone pack. The on-screen **Meaning confidence** filter uses the
   same three status values as the CSV, so you can reduce the browser to the
   Menu Back route, 152 reviewed labels, or 697 provisional labels before
   searching, shortlisting, or exporting matching rows. Those groups do not
   claim that every label has been heard and confirmed in-game.
4. Open `EDIT-AUDIO.md` and `audio-replacement-pack.json` for the machine
   contract. Each row owns one logical sound ID, declared path, exact
   channels/rate/frame count, and strict PCM16/no-metadata contract. A v2 row
   may also disclose the other logical alias that shares its fixed slot. A v3
   or v4 complete pack must retain the exact canonical 850-row order. Every pack
   binds to the whole source XISO by SHA-256; no pack exposes physical offsets,
   bank paths, private per-audio PCM fingerprints, original audio, or rollback
   bytes.
5. Put only the user-supplied WAVs you want to apply at their declared paths
   below `replacements/`. Missing WAVs mean “skip.” Do not rename files, edit
   the manifest/guide/cue map, or leave backup files in the pack. Keep every WAV
   exact: RIFF PCM16 little-endian, listed channel count, sample rate, and frame
   count, with no extra metadata. Even a one-frame mismatch is refused.
6. Choose **Import replacement pack**. The first pass is a read-only Preview:
   Mod Studio auto-detects legacy v1, selected v2, old complete v3, and mapped
   complete v4 packs, then validates the source binding, exact logical targets,
   canonical order where required, disclosed aliases, current replacement
   baselines, v4 cue-map bytes, every supplied WAV shape, and source-safety
   rules. It shows supplied/already-current/change counts, unique physical
   slots, restorations, linked aliases, the resulting Modified count, and a
   bounded list of named changes. Preview does not stage files, add an Undo
   action, change the project manifest, or modify the source XISO. If every WAV
   is already current, **Apply** is unavailable and the workflow ends safely.
7. Review the Preview dialog, then choose **Apply** or **Cancel**. Apply uses an
   opaque session-only confirmation token and reopens and fully revalidates the
   exact folder or ZIP before the atomic write. If any pack member, the loaded
   source, the session, or project/audio mutation revision changed after
   Preview, Apply refuses it and asks you to Preview again. The token does not
   expose or retain a ZIP path, WAV bytes, source hash, or private member hash.
   Conflicting alias files fail; identical alias files collapse to one physical
   edit.
8. All real changes enter as one **Undo** action. Canceling or supplying an
   invalid, stale, duplicate, unknown, conflicting, or unchanged-only pack
   stages nothing. Transactional Undo restores the whole prior set or leaves
   the retryable action intact if a disk/validation failure interrupts
   restoration.
9. Review **Modified**, then save a `.2k5mod` or Build. The source XISO remains
   unchanged; the project contains only user-supplied WAVs and logical metadata.

The unedited template is safe to share because it contains **zero audio files**,
only generated metadata, the authoring map, and instructions. The map contains
no decoded PCM, original audio, private fingerprints, physical game offsets, or
rollback bytes. After WAVs are added, share them only when you have the rights
to do so. Mod Studio's private gates reject exact source
PCM and the unchanged source excerpts covered by their window/anchor rules, but
they cannot prove who authored transformed or re-encoded audio and cannot decide
copyright or license. Those decisions remain the mod author's responsibility.
Whole streaming-bank replacement remains unavailable because cue naming,
loop/mixer rules, and a general bank-repack format are not decoded.

Each Editable row shows the exact PCM16 channel count, sample rate, and frame
count its WAV must preserve. Complete-bank Play stays disabled because a bank
contains many ranges, while each range has Play/Stop and WAV export. Streaming
range replacement is fixed-allocation: it preserves the existing duration and
layout and does not edit cue identity, loops, gain, pan, priority, or mixer
routing. Never rename a raw bank to `.wav`; use a range's **Export WAV** action.

### Playbooks and gameplay experiments

- **Playbooks & Plays** is a structured inspector for 37 books, 1,533
  formations, 9,251 plays, 32,502 assignment chains, 91,833 nodes, and 101,761
  player-slot references. Raw PLAY export is supported. You can copy an exact
  stock assignment route from another play/slot in the same book, Revert it,
  save it in a project, and Build. Freehand route drawing/import remains
  unsupported because coordinates, opcodes, player roles, save ownership, and
  inverse compilation are not safely decoded.
- **Sliders & Gameplay** shows the real state of the Draft and Catching work.
  The known 17-position table belongs to Fantasy Draft, not Franchise rookie
  drafting. Catch 125/150/200 and the Fantasy Draft control remain experiments
  until matched xemu tests prove a causal runtime effect; they are not presented
  as finished presets.

## Rules that prevent most bad imports

- Start from the app's exported template.
- Keep the exact image width/height and required alpha behavior.
- Do not rename or hand-edit stable asset IDs inside a project.
- Keep audio channels, rate, sample count, and required PCM format exact.
- Keep text inside the shown UTF-16 allocation limit.
- Do not choose your source XISO as the build output.
- Keep related assets together, especially gameplay uniforms and their separate
  Team Select cards.

If an import is incompatible, the app explains the expected dimensions, format,
or allocation and leaves the staged project unchanged.

## Revert, failed builds, and sharing

Use **Revert** on one asset or **Revert All** for the whole project. The app
keeps each changed asset's original privately so rollback does not depend on
shipping original bytes inside the project.

A build is assembled under a temporary name and the requested output is created
exclusively only after success. A failed build cannot publish a partial output,
and the source XISO is never a build destination.

When sharing a mod, send the `.2k5mod` project: not your XISO, private cache,
exported originals, or built output. The recipient applies the project to their
own recognized dump.

## Tested boundary

The composed v1 smoke staged 19 Tier 1 edits, built one separate XISO, changed
1,027,710 bytes, and left the source SHA-256 unchanged. Headless xemu on the
private display `:99` visibly reached the ESPN splash, stable attract sequence,
and clean NFL 2K5 title / **Press START** screen without visible corruption.

That is a boot-level spot check, not proof that every edited asset was visited
and judged during gameplay. A later isolated software-rendered harness retry
logged a PFIFO assertion during or after shutdown, so the release does not claim
a clean long-duration gameplay session from that retry. xemu is the supported
target; original Xbox hardware is untested.

RC11 also completed a separate real-source, headless streaming-audio product
flow. One authored AUSB WAV passed Replace, Modified playback/export,
replacement-only project save, fresh-session project load, Build, and
independent Verify. The source XISO remained unchanged, and the temporary
6.30 GB output was removed after the result was recorded. This proves the
offline authoring/build path; it does not prove that the selected range was
heard in-game or establish its semantic cue name.

## Create a Play

The last entry in the left navigation. Load your NFL 2K5 disc first (File →
Open), then walk the five steps: pick a team's playbook, lay out a formation
(modern templates; drag a player to move him, click him to swap or change his
position), choose run or pass, draw routes by dragging from a player or pick a
job from his menu, replace outdated stock plays, build. Every authored play is
checked against the game's own validator before it is staged; the build refuses
anything the game would reject.

## Playbook packs: share a playbook, not a disc

**Playbooks & Plays → Install Playbook Pack…**, and the same card on Create a Play step 1. A
`.2k5book` is a small JSON recipe somebody made in this studio: formations, plays, and the stock
entries each one replaces. It carries no game data at all: it is compiled against *your* disc when
you Build: so it is safe to post in a thread or attach to a pull request. Before anything is staged
you see a plan table (per entry: what it replaces, and OK / conflict / over budget) under a live
budget bar reading `plays 254/270, formations 39/50, nodes 2,746/3,500`, and you choose where it
goes: the pack's own team, a retarget to any other book (every target is re-resolved **by name** in
that team's book), or all 32 at once. What installs are ordinary project edits: they show in the
edit list, revert one at a time, and save into your `.2k5mod`. **Export Playbook Pack…** is the
mirror: design what you want in Create a Play, press it, and you have a file to share, with no
Python and no git. `data/playbooks/modern_gun_core.2k5book` ships as a worked example: four gun
sets and eleven pass concepts that replace ranked dated entries so the book does not grow, which is
what lets it install into the eight team books already at the 270-play cap. Contributors can gate
their own work with `tools/nfl2k5_playbook_pack.py check FILE.2k5book`, whose first six rules need
no game data.

For manual pre-snap motion, close the audible panel with Y if it is open. When the formation
allows motion, use up/down on the D-pad or left stick to select an eligible player, then
left/right to send him in motion. The modern team books have no built-in pre-snap motion.
A pack can supply a no-huddle play menu. The game controls the tempo.
The ball simulation rules out give-or-throw RPOs. Option routes and keep-or-throw RPOs pass the
validator and still need on-field verification. [Playbook authoring guide](playbook_packs.md)

## Throw Distance & Arc

Sliders & Gameplay → **Throw Distance && Arc**. Choose a `default.xbe` or a
disc image, move the two sliders (deep-ball ceiling in yards at 99 arm, pass
arc), watch the per-arm preview (ceiling, hang time, apex), choose where to
save the patched **copy**, and write. The source is never touched. The copy is
xemu-only: its RSA signature cannot be regenerated, so real hardware rejects it
(the same rule as Bump strength). `tools/nfl2k5_throw_distance.py` does the
same from a terminal (`read`, `sliders`, `curves`, `preview`).

**Position on Edit Player, Pro Bowl order** (Gameplay group, every preset): Edit Player's first
page gains the game's own Position picker after Last Name, in roster mode and inside Franchise
(the ratings stay, the overall follows the new position; run Depth Chart -> Auto afterwards), and
the Pro Bowl Votes tabs run offence, defence, then kicker and punter. Both are unwitnessed in game.

**Laces to the posts on field goals and PATs** (Gameplay group, EXPERIMENTAL preset only; opt-in
elsewhere): the holder's animation decides which way the held ball faces, and the retail hold leaves
the laces toward the kicker. The patch rolls the ball 180 degrees about its own long axis, every
frame it is held during a live play from the Field Goal formation, using the game's own quaternion
product; the kickoff tee already faces the posts and is left alone. What to check in game: FG and PAT
replays from the kick camera in both drive directions and from both hashes (the laces must face the
posts through the hold and the kicker's approach, with no pop or spin at the catch); the kickoff tee,
punts and ball carries unchanged; a fake field goal run carries the rolled ball for that play only.
If the laces end up sideways instead of backwards, the 90-degree variant is a 16-byte data edit in
the cave (`nfl2k5_kick_laces.apply(..., roll=ROLL_90)`). Unwitnessed in game.

**Free Practice inside Franchise** (Gameplay group, ADVANCED and EXPERIMENTAL presets; opt-in in
BASIC until it is witnessed): retail Practice lives only under Game Modes on the main menu and picks
two random teams, so there is no way to run a rep from inside a franchise. The patch adds a
**Practice** row to the Coach's Desk, above Schedule. Choosing it opens the Scrimmage Settings
screen already set to **Full Scrimmage**, with your franchise team on both sides -- your first-team
offence against your first-team defence, on the practice field, in your away kit against your home
kit (the away side takes the `a` uniform and the home side the `h`, so the two sides are told
apart). The players are your live franchise roster: the game keeps one roster in memory and loading
the franchise already replaced it, so trades, draft picks, depth-chart order and edited ratings are
all there. Press START and the rep plays; when it ends you are back on the **Coach's Desk**, not the
main menu. Nothing accrues: a practice session runs in game mode 1, and the stat, clock and injury
paths are gated on mode 4 and up, so no season stats and no injuries are written, the week and the
schedule do not move, and the franchise save is still only written when you ask for it. The B button
backs out of the settings screen to the Coach's Desk, and the Team Select button still works if you
would rather scrimmage against another team. What to check in game: the desk draws and scrolls with
the twelfth row and every retail row still works; Practice Type reads Full Scrimmage and both
uniforms are yours; a traded or drafted player is on the field; START plays a rep and backing out
lands on the desk; after advancing a week the schedule, the Player Card stats and the injury list
are unchanged; and main-menu Practice with no franchise loaded is still two random teams on Special
Move. Unwitnessed in game.

**Star decal under the players you tag** (Gameplay group, advanced and experimental presets; the
tags need a disc image). The game already owns this star: the art is called `icon_controller_star`
and the engine draws it flat on the grass under whoever a controller is driving. Open **Text &
Rosters -> Current Roster Players**, find a player, and tick the **★ Star** column at the end of his
row (only current primary-roster players can be ticked; the Build tab's Gameplay group lists who is
ticked). Tick **Star decal under the players you tag** in the same group, build, and that star
follows those players around the field in every game the copy plays, in the same place and the same
size the controller star uses. Up to **nine** players wear one at a time -- that is the size of the
game's own star list, and the patch refuses the tenth rather than corrupting it, so past nine some
tagged players simply go without a decal that frame. Two things to expect: the tag also turns on the
on-field name / number text over that player when your **Player Indicator Text** option is on (the
game decides both with the same test), and the tag lives in the roster, so it reaches **new**
franchises started from the patched copy, not one you are already playing. With nobody ticked the
patch changes nothing on screen. What to check in game: tag two or three players on both teams, then
look for a star under each of them on offence and defence, in Exhibition and in a franchise game;
your own controller star must still be there and still be your controller's colour; tag nine and
confirm nothing crashes; untick, rebuild, and the stars are gone. Unwitnessed in game.

**Penalties at NFL rates, Chop Block toggle** (Gameplay group, advanced and experimental presets):
retail's default 50 on every slider flags far more holding, face masks and clipping than an NFL
Sunday, the incidental face mask is still the 2004 five-yard call, and the Chop Block On/Off toggle
does nothing (chop blocks ride the Clipping slider). The patch re-knots seven of the hidden
slider-to-rate curve tables in place so 50 lands near the NFL 2024 per-team-game rates (0 still
means none, 100 keeps the retail extreme; every Penalty Settings slider still moves in 40 steps and
"All Penalties Off" still kills every flag), makes the incidental face mask 15 yards, and wires the
Chop Block toggle for real. Retail profiles carry Chop Block **Off**: switch it On in Penalty
Settings if you want chop blocks called. Illegal formation, illegal contact and 12 men do not exist
in the engine. **The rates are an estimate** (the engine has no calls-per-game number; each slider
drives a probability per event, a hazard per second or a grace window, and how often those events
happen is unmeasured). Calibration recipe: on a **retail** copy at default sliders, play or watch
six CPU-vs-CPU games (coach or demo mode; Practice -> Scrimmage does not count, penalties are off in
practice) and tally the flags by type from the play log and the referee announcements (holding,
false start, DPI, roughing, face mask, defensive holding, clipping, late hit, offside/NZI, delay).
Divide the NFL rate (per team-game: offensive holding 1.30, false start 1.30, DPI 0.58, defensive
holding 0.34, unnecessary roughness 0.34, delay 0.32, roughing the passer 0.18, face mask 0.17,
NZI 0.17, ineligible downfield 0.14) by what you counted, scale each table's 50 knot by that
factor (never above its 100 knot), and send the numbers in: they become the shipped profile.
Unwitnessed in game.

**Home/away jerseys at any stadium** (Gameplay group, ADVANCED and EXPERIMENTAL): the retail game
decides the jersey colour once per game load (home dark, visitor white, except the Cowboys wear
white at home and navy in Washington and Tennessee) and only lets you choose the era. With the
patch, on Controller Assign or the exhibition Team Select screen, keep pressing up (or down) on a
side's uniform past its last era: that side's colour flips and the era restarts at the first (or
last) one, so each side cycles 15 eras x 2 colours on the same input. The retail default is still
the default, and both teams may choose white. Practice and Xbox Live are not covered, and the
Team Select preview shows the era art only, not the colour. Unwitnessed in game.

## If xemu says "insert a disc" or stops at the Xbox logo

Every disc the studio writes is a plain XISO; the changed bytes are inside `default.xbe` and the
packs. If xemu will not boot it: quit xemu completely and load the image fresh (the "insert a
disc" message means no disc was mounted at boot); keep the images outside `C:\Program Files`;
make sure the save name ends in `.iso` (the studio adds `.xiso.iso` to a bare name); check that
your retail image boots with the same settings; and if you run a ReShade or other graphics
wrapper, try once without it. The boot logo the kernel draws is kept decodable by the builder
when building the copy.

## Updating the studio

The studio checks GitHub for a newer release when it starts (Help menu: **Check
for updates automatically** turns that off; **Check for Updates…** asks now).
When there is one, a banner appears with three choices:

- **Update now** downloads the release, verifies it against its published
  SHA-256, installs it over this copy and reopens the studio. Save your work
  first: the studio closes to finish. On Windows the installer runs on its own
  after the studio closes and reopens it when it is done. From an unpacked
  release folder the new version is placed beside the old one, the folders are
  swapped so your shortcut keeps working, and the previous version stays next
  to it as `<folder>.previous` until you delete it.
- **Get the update** opens the downloads page instead, for a manual install.
- **Later** hides the notice until the next release.

**Update now** is only offered when this copy knows how to replace itself: the
Windows installer layout, or an unpacked release folder you can write to. A
folder you cannot write to, or a git checkout, gets the link only. Nothing is
downloaded until you press the button and confirm.

## Rosters: every player, on the disc or in a save

**Rosters** is the studio's replacement for Flying Finn's *NFL 2K5 GameSave Editor*: the same
three-pane shape people know, over the disc as well as over a save, with undo, dirty markers, a diff
and a validation pass on top. The format knowledge behind it comes from **Flying Finn (Glen
Leskinen)** and **Bad_AL** (NFL2K5Tool), re-verified byte for byte against the retail disc.

1. Open the page and press **Use the open disc** (or **Open disc roster…**). An Xbox save works too:
   **Open Xbox save (Finn's zip)…** takes an Action Replay `.zip` (the file Flying Finn's editor opens), an extracted save folder or a loose
   `SAVEGAME.DAT` with its `EXTRA` beside it (real saves keep the roster as the game's in-memory arena;
   the page reads that layout and the disc's). The stored signature is checked on load, and a save
   whose `EXTRA` does not verify is refused rather than quietly re-signed.
2. **Left**: the 32 clubs, the game's extra squads (Pro Bowl, all-time, the two user teams), then
   Free Agents, the Draft Class and the leftover pools.
3. **Middle**: the search box filters the list you have open by name, years pro (type `R` for rookies) or
   college. **Find…** (Ctrl+F) is Finn's Find Player: it searches every club, the reserves, the free agents
   and the draft class at once (a name, `Last, First`, or a college, with an optional position and years pro),
   and **Go to player** opens his list and selects him. The position chips (QB RB WR TE OL DL LB DB
   K/P, plus EDGE on a one-pool roster) narrow the list; the grid shows position, number, name, years pro, an OVR estimate and the
   depth slot. **Columns ▾** adds the columns of Finn's grid: all his ratings in his order, body (height,
   weight, age, hand, body type, skin, face, hair, college), every piece of gear and the contract. Click a
   column heading to sort by it (a rating sorts highest first; click again to reverse); the selected
   player stays selected, and **Team order** puts the list back. Right-click a player for Finn's player menu:
   copy, the three pastes, Find player, Only his position, Place on IR… and Release to free agency.

   **Depth chart.** The game's depth chart screen and the players it starts follow each player's stored **depth
   rank**, not the order of the team list (checked in the game's own code on the retail disc and on SOFTDRINK: moving
   a player in the team list changed nothing, changing the stored rank changed the chart and the starter). So
   **↑ Move up / ↓ Move down** move the selected player one row in his position's depth chart: the QB2 who moves up
   becomes QB1, and the QB1 drops to QB2. Pick a position chip (or press Ctrl+D) and the list shows that position in
   depth chart order; the **Depth** column says where each player sits (`QB`, `LT`, or `LT #2 · RT #3` for a backup).
   Positions with two starting slots (tackles, guards, receivers, corners, ends, tackles on defense, outside and
   inside linebackers) have two orders, left and right, chosen in the box beside the arrows (`LT order` /
   `RT order`); one player cannot start in both, so moving the right starter into the left slot sends the left
   starter to the right. Rows stay numbered from 1 with no gaps, and the players who moved are locked to their rows
   (the Locks column), which is how the game's own depth chart screen keeps a change through the weekly roster pass
   on SOFTDRINK; that pass still frees a computer-run team's lock when an unlocked player is clearly better (3 or
   more overall points). A disc without the depth locks patch re-sorts computer-run teams every week anyway. The
   arrows work on the player's own club, one undo per move, and **Show my changes** lists the new rows. A CSV can set
   `depth_rank` and `depth_side` (0 = starter) the same way.

   **Special teams…** (beside the arrows, or right-click) is Finn's Special Teams tab for the club shown. The kick
   returners, the punt returner and the holder are slots in the club record: choosing a returner also moves that
   returner's lock to him, because on SOFTDRINK the weekly roster pass gives the job back to whoever holds the lock.
   The kicker, the punter and the long snapper are picked by the game from the depth chart (K #1 kicks, P #1 punts,
   and on punts and kicks the center at C #2 snaps), so choosing one of them changes his depth row, and the panel says
   so. The club record also stores a kicker and a long snapper slot; the game does not use them to pick who plays, and
   the panel shows them for reference. The chosen holder takes field goals and extra points. **Use the punter as
   the default holder** fills empty or inherited assignments while building a disc. The build summary lists custom
   holders it preserves. Rebuilding an older SOFTDRINK disc upgrades its holder rule. Releasing, signing, moving
   or swapping players keeps every role on the same player. A role becomes empty when its player leaves the club. One undo takes the whole change back.

   **Export depth chart / Import depth chart** (right-click a club, or **Tools ▾**) read and write Finn's own `.2k5dc`
   file, so a chart moves between his editor and the Studio. Like Finn's editor, the file matches players by their place
   in the club's list and their position, so it belongs to the club it came from; the import lists every change, and
   players whose position no longer matches are left alone. The Studio applies it through its own depth chart and
   special teams rules: rows stay unique, a moved player keeps his new row through the weekly roster pass, and a
   returner from the file takes his returner lock with him. **Back up punt returners / Restore punt returners** do the
   same with Finn's `.NFL2k5PR` file for every club (a returner must be a WR, CB, FS, SS or RB, as in Finn's editor).

   **Team settings…** is Finn's Options tab for a club in an Xbox roster or franchise save: the **stadium** it
   plays home games in, its **default jersey** (only the club's own styles), its **playbook**, the **team
   play-by-play** name call and the **defensive front** (4-3, 3-4 or both, which decides the depth chart pages).
   Each choice points the club at something the save already holds (another club's stadium, playbook or announcer
   id), so nothing shared is rewritten; the bytes are the ones a signed save the game loaded carried. The logo is
   shown but not offered: changing it also switches the club's whole uniform and helmet set to the donor club's. On a
   disc, stadiums and uniforms come from the Studio's Build steps. One undo per Apply; **Show my changes** lists it;
   **Save Xbox save copy…** writes it.

   **Clear his career stats…** (right-click a player in an Xbox save or a PS2 roster save) empties his season and career stats, the
   clubs on his history card and his own honors; **Clear career stats of all … shown…** does the same for the
   whole filtered list. League records, award lists and every other player are kept. Flying Finn's Clear Stats
   writes an empty history link, which crashed the game when it averaged that player's yards. The Studio instead
   gives him a new six-word history with zero yards, the same words the game itself writes, so he reads zero
   everywhere and earns new stats as he plays. Each player uses six words of the save's career-stat pool (50,000
   words in a 32-club league). The same command repairs a selected player's damaged history link. Use Undo to restore his previous history.

   **Several players at once.** Shift-click or Ctrl-click players in the grid, or press Ctrl+A (or right-click →
   **Select all … shown**) to take every player in the list. With more than one selected, **Release … selected**
   (under the grid or right-click) frees all of them in one step: it is checked for the whole group first, so if
   any club would fall under 42, the free-agent list has no room, or someone is already a free agent or on injured
   reserve, nothing changes and the message names who or which club. One Undo puts every player back. Right-click →
   **Clear career stats of the … selected…** does the same for the selection, and the Global Attribute Editor has
   **Only the selected players (…)**. The one-player buttons (Copy, Paste, Swap, Move, the arrows, Place on IR) wait
   until one player is selected, and their tips say so.
   The Studio checks for enough free space before it changes the save.

   **Copy team, Paste team, Export team, Import team** (right-click a club in the list, or **Tools ▾**) move a
   whole club: its players in order (names, ratings, contracts, appearance, college, birth date), its depth chart
   rows with the SOFTDRINK depth and returner locks, and its special-teams slots. Xbox saves and PS2 roster saves also offer team
   settings and head coach edits (name, ratings, play-calling). **Export team…** writes a `.2k5team` file that
   **Import team…** reads on another roster or save. The paste goes player for player into the club's own records,
   so both clubs need the same number of active players and of reserves; the Studio names both counts when they
   differ. Each record keeps its player kind, pool, injury and IR state and star tag, and a club with a player on
   injured reserve is refused until he is activated. A lock that would collide on a Pro Bowl or legends squad with
   the original player is left off the copy and listed. A package from a differently shaped roster is converted
   where the meaning is the same (a retail OLB becomes LB on a one-pool roster, birth years are re-encoded for the
   season, a stadium or playbook is matched by its id or key) and refused with the reason where it is not. The
   preview lists every conversion before you paste; one undo takes it all back.

   **Open PS2 save…** opens a PS2 roster save (SLUS-20919: a `.psu`, an extracted `BASLUS-20919…` folder or one
   save on a `.ps2` memory card) on every page described here. **Save PS2 save copy…** writes a new `.psu`, or a
   copy of the card when the save came from one, with the PS2 checksum; the Studio's independent verifier rereads
   the copy (matching roster edits, checksum, every roster table in place, and on a card every page's error check and every
   other save unchanged) before it is published. PS2 franchise saves are not opened here yet, and how the PS2 game
   reads the edits has not been checked in PCSX2.
4. **Right**: the header card, then the cards: **Athletic / Skills / Mental / Style / Appearance /
   Identity / Contract**. A numeric card is a value, a spin box and a bar: click or drag the bar,
   ← → nudge by one, ↑ ↓ jump to the next card. Enum cards are dropdowns built from the tables lifted
   out of Finn's binary, so no value order is guessed.

**Position scheme.** A patched disc does not necessarily have the retail seventeen positions, so the
page asks the source which table it is on before it labels anything. Two Build patches change what a
position *means*: the **EDGE rename** prints EDGE / Edge Rusher everywhere the game said Defensive
End (the codes do not move), and the **one-pool** pass: `position_pools` in Advanced, plus the ROST
reclassify: makes 16 EDGE, 15 the interior (the 3-4 nose is simply DT #1), 11 LB and **retires 10**:
no player on a reclassified roster carries OLB any more. For a disc image the page reads the disc's
own `edge_rename` / `scheme_labels` / `position_pools` states; for an Xbox save or a loose roster body
it infers the scheme from the records, where an **empty OLB code in the main player pool** is the
reclassify signature (retail ships 191 OLBs; the 68 class-generator templates are not counted,
because the pass leaves those keyed one per position on purpose). A save carries no executable, so it
**cannot** show the EDGE rename, that patch lives in the executable (its text and the position badge), and the page says so instead of
guessing. The **Position scheme** selector next to the source row tells you what was detected and
why, and lets you set it yourself. Everything that names a position follows it: the grid, the header,
the chips (one pool gains its own **EDGE** chip, and DL becomes the interior), the Position picker,
the Global Attribute Editor and the CSV. Everything that *means* a position stays keyed by the
position code the way the game keys its own rating labels, so a one-pool LB is still rated on the
linebacker card set and an EDGE on the defensive-end one, jersey ranges follow the pool, and the
depth chart is grouped per code. The picker greys out a code the scheme retired and refuses to write
it, and a CSV that brings OLB rows onto a one-pool roster maps them to LB and lists every row it
moved. Nothing in your roster is renamed by any of this: only what the editor shows you.

**What you can edit.** First and last name, college, position, jersey number, years pro (it counts the season you are in, so a rookie is 1 and the game prints R), hand,
height, weight, date of birth, the play-by-play name id and the portrait id; skin, face, face mask,
face shield, body type, dreads, eye black, mouthpiece, turtleneck, sleeves, neck roll, both gloves,
wrists, elbows and shoes, and the helmet; all 28 rating bytes; the depth chart rows (rank and side, through the
arrows); and the
**contract**: value, type, signing-bonus tier, length and years remaining, with the penalty shown
derived the way Finn showed it.

**The Style tab.** Three of the 28 rating bytes are style channels, not scalars, and they get
first-class controls:

* **Power Run Style** (`+0x4D`): a **Finesse / Balanced / Power** segmented control writing the
  game's own 1 / 50 / 99, with the raw byte on a card beneath. The game decodes it below 33, below
  66, else, and reads it in play as a blend weight.
* **Signature release** (the low bit of **Scramble**, `+0x4F`; in retail only Vick, Gannon and Rivers carry it): the only bit test on any rating byte
  anywhere in the executable. It picks which family of directional animation sets a player uses;
  believed, not proved, to be the throw and release motion. The toggle moves **only** that bit, and
  the Scramble slider (presets Pocket 10 / Balanced 50 / Scrambling 90) moves the magnitude while
  preserving it. Scramble is a real rating the Player Card never prints but the game's own roster
  editor does; with Agility it also picks the mobile-quarterback family.
* **Kicking Style** (`+0x4B`): **EXPERIMENTAL**. The game names it and holds it at 99 for every
  kicker, 1 for every punter and 49 for everyone else, but no consumer is proved. Presets are those
  three values.

**Best Hand** is on the Appearance tab: `+0x18` bit 1, the row the game's own editor toggles. It is
not related to the Scramble parity bit.

**Names share strings.** The player-name pool is packed solid: 65,120 bytes holding 5,094 strings
with **no free space**, so it cannot grow. Typing a name that already exists anywhere in the roster
points this player at that string: Finn's own trick for beating the rename limit, and it always
works. A brand-new longer name needs a free block, which appears when some other name is shortened;
when there is none the edit is refused with the number of bytes it needed. The status line under the
name fields always says how much room is left.

**Tools.** **Global Attribute Editor** takes an attribute (including the style channels; **More attributes**
applies the same rule to several at once), a rule (set / add / percent), a scope (positions, this team, a
**Teams** list where a club includes its reserves, rookies only) and an optional condition
"every QB with Speed ≥ 80 → signature release", "all HBs with Break Tackle ≥ 75 → Power": and shows
**every affected player before it changes anything**. **Copy player** and **Paste ▾**
(player / attributes only / photo only) follow Finn's rules: a paste never carries names, college,
play-by-play or photo unless you ask for the photo. On top of Finn's rules, a paste keeps what belongs
to the player's roster spot rather than to the player: his depth rank and side, his depth and returner
locks (KR1, KR2, PR), his injury and IR state, his player kind (NFL player, prospect, MyCareer) and the
star tag. Carrying those could give a club two KR1s or a player who claims to be on IR without an IR
slot. Abilities and their tier stay too unless you tick **Include abilities and tier** in the Paste
menu. If the paste changes his position, he goes to the bottom of that position's depth order,
unlocked, the same as a position edit. **Paste exact copy** (Finn's Paste Player-Exact Copy) also copies the first and last name, the college, the play-by-play id and the photo id. Another player who shares his old last name keeps it (Finn's version renames all of them), and he keeps his own career history (Finn's version points both players at one stats stream, so they would share every future stat). **Heal player** and **Heal all N hurt players shown** are in the right-click menu: they clear the injury, the weeks left and the status the way the game's own recovery does, and skip anyone on injured reserve. **Tools ▾** advances years pro for the
league or the list (Finn's Advance year), restores height, weight and date of birth to what the roster shipped with,
and sets **Body type from weight** or **from BMI** with Finn's thresholds (Skinny below 200 lb, Normal from 200,
Large from 270, Extra Large from 300; by BMI 26, 30 and 35), showing every player it would change first. **Open on
this list next time** is Finn's Default Team. The contract cards keep Finn's rule: years remaining cannot be more
than the contract length, and a shorter length takes the years remaining down with it.
**CSV ▾** exports the list or the whole league and reads it back: it also reads Finn's
semicolon-delimited export, and a spreadsheet with three columns is a legal edit. Files exported
by Bad_AL's NFL2K5Tool import directly, matched by team and name with position and jersey as
tie-breakers. They import ratings only by default, so a community ratings sheet for another
roster cannot change faces, gear, height, weight, college, photo or PBP ids; the preview counts
the ignored columns, and its **Also import appearance and bio columns** box imports them too.

**Teams.** Under the grid: **Release to free agency**, **Sign to ▾** / **Move to ▾** a team,
**Swap with…** another rostered player. These are Finn's operations done his way: the team's pointer
list and its count byte, the free-agent list and its count: with his limits: a club must keep 42,
may hold 54, and the free-agent list is full at 2,500 (the game's own ceiling). The draft class is
off limits, because the game regenerates it into a fixed window of records every time it loads a
roster; edit prospects in place. A player who joins a team lands at the bottom of his position's
depth chain. Every move undoes, shows up in **Show my changes** as text, travels in the roster-edits
document (Build replays it) and can be done from a spreadsheet through the CSV's `team` column.

**Check & repair.** When a roster loads, the Checks tab lists every mechanical repair the page
can prove: the "headless" bit (Finn cleared it silently; the retail disc itself has one), a player
on a position the loaded scheme retired, a team count byte that overstates its list, a duplicate
list entry: and changes nothing until you press **Repair (N)**. You get an itemised receipt and an
undo. **Check this roster** flags jerseys outside the NFL range for a position, ratings above 99,
impossible heights and dates, clubs under 42 or over 54, and the headless bit. **Show my changes**
lists every field you changed against the roster you loaded.

**Templates, pickers, backups.** **Template ▾** applies one of the game's own 36
create-a-player templates (Pocket QB, Speed WR, Power HB, …; the player's three first; C, G, T, DT
and DE have none in the game's table) exactly as the game does. The play-by-play and portrait cards
have a **…** button that opens a searchable list: the play-by-play ids this roster uses, the
jersey-number call-outs and the recorded surname bank; the 4,303 portraits on the disc with the
players that wear them, with the picture of the chosen id beside the list. The player's photo also shows in
the header above his name. Portraits 0000-9999 are read from your original disc, so open it in the Studio
(top right) to see them; a portrait your project replaces shows after Build. The real NFL headshots
(30000 and up) and the draft faces come with the Studio and appear in the game when the disc is built with
the Rookie faces option. An id with no picture says "No photo", as the game draws its no-photo image. **CSV ▾** also exports and restores Finn's **`.PlayerData`** backups, matched
back by name and play-by-play index, so a community backup restores here. Before a restore you choose what comes
back, as in Finn's restore dialog: ratings, abilities, appearance, body, contract, number and position,
play-by-play and photo ids, college. **Roster spot** (depth rows, depth and returner locks, injury and IR state)
is off unless you tick it: a backup from another time or another save would bring back an old team's depth and a
kick returner lock another player holds now. **CSV ▾ → Export this list as a web page** is Finn's Export as HTML: the
list shown, with the grid's columns, in its current order.
**CSV ▾ → Print this list…** is Finn's File > Print: it sends that same table to your printer.
**Clear photo** (right-click a player, or the small button under his photo at the top) is Finn's Clear Photo: it writes
65535 into his Photo id and changes nothing else, and the game then shows its own no-photo picture. Undo puts the old
id back. Finn's "Clear User Photos" for the whole league is not here on purpose, because it would wipe the SOFTDRINK
portraits. **PBP last name only** is the box Finn put beside the jersey number (on the Identity tab, under the number).
Checked writes 5 into the player type word and unchecked writes 4; nothing else changes and he stays an NFL player.
The game does ask for a different recording of his name when it is checked, but nobody has listened to what that
recording says, so the Studio does not promise that the announcer says only his last name. If the word is anything
other than 4 or 5 the box is greyed out and its tooltip tells you the value, the same as Finn's editor.

**Moving a roster between projects.** Open the source disc and choose **Tools ▾ → Export complete
roster with faces…**. Open the destination disc, choose **Tools ▾ → Load complete roster with
faces…**, then export roster edits for Build or save a disc copy. The transfer carries the complete
player roster, face textures, head shapes and portraits. A CSV, `.PlayerData` backup or Xbox save
contains player fields but does not contain the disc's face artwork; copying its photo number alone
can select a different person's face in another project. The source and destination need matching
player and team capacities. This transfer is proved offline and has no gameplay witness yet.

**Coming from Flying Finn's editor.** The same jobs, in these places:

| Finn | Rosters |
|---|---|
| File > Open (an Action Replay zip) | **Open Xbox save (Finn's zip)…** (Ctrl+O in the Studio opens a game disc) |
| Search > Find Player (Ctrl+F) | **Find…** or Ctrl+F: every team, the reserves, the free agents and the draft class |
| Edit Player (double-click) | Select the player; the editor on the right is always open, with his photo in the header. PgUp / PgDn there move to the previous or next player |
| Photo box and photo list | The **…** button on the Photo card: every portrait with its picture beside the list |
| Change Name `…` list | Type the name. A name that already exists is shared, which needs no free space |
| Depth Chart (Ctrl+D) | Ctrl+D shows the selected player's position in depth chart order; **↑ Move up / ↓ Move down** change his row (the stored depth rank the game reads) |
| Depth Chart > Special Teams | **Special teams…**: returners and holder; kicker, punter and long snapper through the depth chart |
| Team > Options (stadium, playbook, default jersey, team play-by-play, defensive front) | **Team settings…** in Xbox saves and PS2 roster saves |
| Clear Stats | Right-click **Clear his career stats…** or **Clear career stats of all … shown…** in an Xbox save or PS2 roster save |
| Team menu: Copy Team, Paste Team, Export Team, Import Team | Right-click a club: the same four, with a preview of what converts or refuses |
| Depth Chart > Export / Import (`.2k5dc`) | Right-click a club (or **Tools ▾**): **Export depth chart** / **Import depth chart**, in Finn's own file format |
| Tools > Backup and Restore > Backup / Restore Punt Returners (`.NFL2k5PR`) | Right-click a club (or **Tools ▾**): **Back up punt returners** / **Restore punt returners**, Finn's file |
| Tools > Auto-update > Clear Rookie Stats | **Tools ▾ → Clear rookie stats (every club)…**: Finn's choice of players (years pro 0 or 1), the Studio's safe clear |
| Open a PS2 save (`.max`, `.psu`) | **Open PS2 save…**: `.psu`, a `BASLUS-20919` folder or a `.ps2` card (roster saves; `.max` not yet) |
| The player grid (every rating as a column, click to sort) | **Columns ▾**, then click a heading |
| Copy Player (Ctrl+C), Paste Player (Ctrl+V), Paste Attributes Only (Ctrl+Alt+A) | Same keys, or **Copy player** and **Paste ▾** |
| Tools > Global Editor | **Global Attribute Editor…** |
| Edit > Select All (Ctrl+A), then Global Edit or Release on the selection | Ctrl+A or Shift/Ctrl click in the grid, then **Global Attribute Editor… → Only the selected players** or **Release … selected** |
| Tools > Auto-update > Advance year | **Tools ▾ → Add a year pro to everyone (Advance year)** |
| Tools > Auto-update > Body type from weight / from BMI | **Tools ▾ → Body type from weight / from BMI (Auto-update)…** |
| Tools > Options > Default Team | **Tools ▾ → Open on this list next time** |
| File > Export as HTML | **CSV ▾ → Export this list as a web page (HTML)…** |
| File > Print | **CSV ▾ → Print this list…** |
| Edit > Clear Photo | Right-click → **Clear photo**, or the **Clear photo** button under his photo |
| "PBP Last Only" box | **PBP last name only**, under the jersey number on the Identity tab |
| Tools > Backup and Restore | **CSV ▾ → .PlayerData backup (Finn's format)** |
| Place on IR (right-click) | Right-click → **Place on IR…** opens **Franchise → Injured Reserve** with him chosen |
| Heal Player(s) | Right-click → **Heal player**, or **Heal all N hurt players shown**. It clears the injury the way the game's own recovery does, so the game stops counting injury weeks (Finn's Heal leaves it counting). A player on injured reserve is skipped: use **Franchise → Injured Reserve → Activate** for him |
| Paste Player-Exact Copy | **Paste ▾** or right-click → **Paste exact copy (names, college, PBP, photo too)** |
| Manage Salary Cap | **Franchise → Overview → Salary cap** |
| Franchise Stats tab (team statistics) | **Franchise → Team Stats**: Finn's 31 columns for every club, plus W-L-T and games played; click a heading to sort |
| Boxscore | **Franchise → Schedule**: select a played game and press **Box score…** (or double-click it) |
| Tools > Backup and Restore > Export Coaches / Import Coaches | **Franchise → Coaches → Export coaches… / Import coaches…** (also on a roster save's Coaches tab); the same `.Coaches` file |
| Clear Cap Penalty | **Franchise → Overview**: pick a club in the salary table and press **Clear cap penalty…** |
| Save (writes the zip back) | **Save Xbox save copy…** writes a new signed copy; your original is never changed |

Ctrl+Z and Ctrl+Y undo and redo on this page (Finn had no undo). Ctrl+/ lists the keys.

**Writing.** Your source is never touched.

* **Export roster edits (.json)…** writes a small JSON document. The Build tab picks it up as the
  **roster edits** step, and Share packs it into a `.2k5patch` as an asset, so an edit travels
  without the disc. A build holds one roster file, so with **SOFTDRINK 2K28 (recommended)** your file takes the
  place of the 2026 rosters. To change players on a SOFTDRINK disc, use **Save disc copy…** on the finished disc.
* **Save disc copy…** copies the disc image and edits the copy; for a save, **Save Xbox save copy…** asks for a
  folder and writes a **re-signed** copy there: `<your zip name> (edited).zip` for an Action Replay zip, or a
  `<save folder> (edited)` folder for an extracted save, with a number added if that name is taken. Every other
  member (`SaveMeta.xbx`, `TYPE`, the images) is copied byte for byte. Renaming or dropping those is what makes
  the game call a save corrupt, so they are never rebuilt. Finn's editor saved over the zip you opened; the
  Studio never does, so put the new copy on your Xbox in place of the old one, or copy its `SAVEGAME.DAT`
  and `EXTRA` into your save. Those two files only work as a pair.

In a build, the roster-edits step runs **last** of the roster passes, so the star tags, the real team
history, the modern prospect names and the one-pool positions all survive it. Unwitnessed in game.

**Franchise saves.** Open a franchise save and the page grows a second tab, **Franchise**,
beside **Roster**. Flying Finn's editor already turned into a franchise editor when you loaded a
franchise save; this is the studio's version of that page, which it did not have before. **Overview** has the
season year (the game stores `year − 2004`; the rule is printed next to the box), the stage and week
read-only, a checkable list of the user-controlled teams, the salary cap in millions with the raw
$1000-unit value the game keeps, and every team's salary against the cap. **Schedule** shows the
22 × 17 grid week by week (away, home, date, kick-off, played, score); pick a game, change the teams,
date or time and press **Apply to this game**, or **Swap home/away**. A game that has been played is
refused with the reason unless you tick **Allow editing played games**. **Box score…** (or a double-click on a
played game) is Finn's Boxscore: both clubs' points in each quarter and overtime, with the finals. Change a number
and press **Apply**. The game counts every club's wins, losses and ties from these numbers, so the standings follow
the change. **Also keep season totals, win streaks and head coaches' records in step** (ticked by default) does what
the game itself does after every game: both clubs' points scored, points allowed and games played are counted again
from all their box scores (playoff games count too), each club's win streak is counted again, and when a
regular-season result changes, both head coaches' season and career records move by one game. Before you press
**Apply** the dialog lists everything else that changes and what stays as it is: yards and the other season numbers,
a counter that already disagreed with the box scores (it is named), and the playoff bracket, which a regular-season
change does not re-seed. A playoff game can change its quarters but not its winner, because the bracket has already
moved the winner on. **Swap home/away** on a played game swaps the two
score lines too, so each club keeps its own points. Finn's week tools are there too, for
regular-season weeks: **Add game to this week** (the teams, date and kick-off set above; refused if either team
already plays that week or the week is full), **Remove this game** (the week's later games move up one place) and
**Clear this week**; a week with a played game needs the same tick. Playoff rounds keep their games, because the
bracket keeps its seeds by position. Under the week list, **Season check** is Finn's Home/Away table: every club's
home and away games, with a plain note for any club that is not at the season's count (16 in 17 weeks, 17 in 18),
whose home and away differ by more than one, or that plays twice in a week. These edits change this season's grid;
the next season starts from the schedule template as usual. **Coaches** lists every coach
record with his team: seasons, wins / losses / ties, winning seasons, Super Bowls (roster: the appearances
the roster gives him; Super Bowls played in the franchise count in his Super Bowl wins and losses), playoff and Super
Bowl records, the photo and body ids, the run % playcalling split, then the 23 ratings and the ten
formation shares on the same bars as the player cards (two sets of five: how often his run calls and his
pass calls come from shotgun / pistol / empty, split backs, I form, one back or no back; each set adds up to
100 for the game's own coaches, and the page says what yours adds up to); names and the three info lines
are pooled strings and stay read-only. **Injured Reserve** shows each team's five slots; **Place on IR…** picks
one of the team's rostered players and does exactly Finn's move (his own save is reproduced byte for
byte), and **Activate** is the inverse, labeled **Not seen in the game yet** because nobody has watched the game accept
it; a free agent or a draft prospect is refused in Finn's words. **Team Stats** is Finn's Stats tab: every club
with its W-L-T (counted from the box scores, the way the game's standings count it), games played and Finn's 31
season columns in his order (total yards, passing and rushing yards and averages, yards allowed, first downs,
third and fourth downs, red zone, penalties, turnovers, points scored and allowed, pass and run plays), then the
two-point counters. It is read-only, as Finn's is, and **Export as CSV…** saves it. W-L-T includes playoff games, as
the game's standings count them (a coach card shows the regular season only). The two averages, marked **(Studio)**,
are the Studio's own arithmetic: they divide by the season's pass plays and rushing plays, the numbers the save
keeps, so they can differ a little from the game's own box score, which divides by attempts and carries, and from
Finn's, whose rounding is not known. **Checks** prints the file map by
PROVED / HYPOTHESIS / OPAQUE, what the page may edit, and every franchise edit since load in plain words
with the byte ranges it touched. Each tab undoes per action and the header counts the unwritten edits.
**Save Xbox save copy…** writes one re-signed copy carrying the roster edits first and the franchise edits on
top, so the two never fight over the arena. In game, check the salary cap edit first (the cap projection
is the game's own arithmetic), then a moved user team, then a schedule change; everything but the year
rule and the IR move is unwitnessed. A box score edit was loaded by the game's own save loader in an offline
check and its standings followed; nobody has watched it on the Xbox yet.

**Coaches in a roster save.** Finn's editor edits coaches in any save, and so does this page: open a roster save
(not a franchise) and a **Coaches** tab appears beside **Roster**. It is the Franchise page's Coaches screen: every
coach's numbers, the 23 ratings, the ten formation shares, and the head-coach moves (swap, fire and hire, hire).
Each change undoes with the page's Undo, is listed by **Show my changes**, and is written by **Save Xbox save copy…**
together with your player edits into one signed copy. Not seen in the game yet. (For a game disc, the **Coaches**
tab is the build's staff plan instead.)

**Coach files (Finn's Export and Import Coaches).** On the Coaches tab, **Export coaches…** writes every club's head coach
to a `.Coaches` file in Finn's own format: a text file with one `[Nickname]` section a club (First, Last, Body, Photo,
the career numbers, the 23 ratings and the ten formation shares). **Import coaches…** reads a `.Coaches` or `.2k5Coaches`
file and shows every change (club, coach, field, now, becomes) before you press **Apply**. Apply is one step in Undo.
A section goes to the club's head coach as he is now, not to a list position, so it still works after coaches have
moved. A missing section or key changes nothing. A number that is not a whole number or is out of range (ratings 0 to 99,
formation shares 0 to 100) refuses the whole file and names the club and the key. A coach that two clubs lead is listed
and left alone. Names are written the way **Fire and hire** writes them; if this save's coach text cannot be rewritten,
the numbers still apply and the names are listed as skipped. Not seen in the game yet.

**Clear cap penalty.** On **Franchise → Overview** the salary table has a **Dead cap** column (this season; hover for all
seven seasons). Pick a club and press **Clear cap penalty…** to zero its dead cap in every season after you confirm the
amounts. It is one step in Undo. Only clubs a person controls ever pile up dead cap in the game. The button is greyed out
when the club has none. Finn's button clears only this season and next season; this one clears all seven.

## Models: every model out to Blender and back

1. Load your XISO, open **Models** (below the categories) and press **List the models**.
   Every 3D model on the disc appears; filter by group (Players, Helmets & face masks,
   Balls & field props, Officials, Cheerleaders & crowd, Sideline props, Stadiums, Trophy
   room, Cutscenes, The Crib, Menus) or search by name.
2. Pick a model and press **Export selected**. You get `<model>.gltf`, `<model>.bin` and a
   README in the export folder. Open the `.gltf` in Blender (File → Import → glTF 2.0).
   Units are metres; keep the scaled root node.
3. Edit: move vertices, sculpt, proportional-edit. Keep the vertex count and the triangles;
   do not decimate, merge or add geometry (the game's allocation is fixed).
4. Export from Blender (File → Export → glTF 2.0) and tick **Include → Data → Mesh →
   Attributes** so the `_NFL_VERTEX_INDEX` and `_NFL_COLOR` lanes come along; `.glb` or
   `.gltf` both work.
5. Back in Models, select the same model, choose the edited file and press **Check the
   edited file**. The report says how the file was matched, how many vertices moved, how many
   normals / UVs / vertex colours changed, whether an encodable range (positions or UVs) was
   widened, and whether the model still fits its space on the disc.
6. Choose the source image and where to write the copy, then **Write the copy**. The source
   is never touched; a receipt is written beside the copy. Share → Apply can turn that copy
   into a `.2k5patch`.

**UVs.** Texture coordinates follow the game's own rule: every mesh stores a scale and
offset in its shape record (`+0x30`), the vertex shaders compute `uv = lane × scale + offset`,
and there is no V flip. Tiled surfaces (seat rows, crowd, concrete, ad boards; 242 of 282
stadium meshes, up to 12 repeats) legitimately run past 0..1 in Blender and repeat, and each
mesh's tiling is listed in the README and in the mesh extras (`nfl2k5_uv_scale`,
`nfl2k5_uv_offset`). Beta 56 used one fixed formula for every model, which squeezed tiled
surfaces onto one repeat and mirrored V: the "scrambled stadium textures" people saw in
Blender. **Write UVs from the file** on import inverts through the same per-mesh constant;
a UV moved outside a mesh's range widens that mesh's constant for you (one axis at a time)
when **Widen the range** is ticked. UVs stay off by default on import.

**A whole player body at once.** A player is not one model: the game draws `hi_body` up
close, swaps in `lo_body` at distance and draws `hi_head` as its own scene, so a body edit made
on only one of them changes shape when the camera pulls back. Select any of the three (they are
in the Players group, or search `body`) and the **Player body set** box lights up:

1. **Export the body set** writes all three into the export folder as `hi_body_o3c114.gltf`,
   `lo_body_o3c113.gltf` and `hi_head_o3c115.gltf` (each with its `.bin` and README) plus a
   `player-body-set-README.txt` for the set.
2. Edit them in Blender the usual way, and make the same change to both bodies - they are
   different meshes with different vertex counts, so a lattice or shrinkwrap over both at once
   is the usual way to keep them in step. Keep the file names (the `_o<pack>c<chunk>` tail is
   how each file is matched back to its scene).
3. Point **Edited folder** at that folder and press **Check the folder**. All three are fitted
   and reported together, and **if any one of them no longer fits its space on the disc,
   nothing is written at all** - the whole set is refused before the disc is copied. A file you
   did not touch is simply skipped and said so in the report, so editing only the head (or only
   the two bodies) works; a folder where nothing changed is refused.
4. **Write the copy** puts all three into ONE copy of the disc in a single pass, with one
   receipt beside it. Every model's place on the disc is located and checked before the first
   byte moves, so a set never lands half-applied.

Single-model export and import are unchanged; the set is a convenience, not a different writer.
A folder that is missing one of the three is refused rather than half-applied.

**How much room a body edit has.** The two bodies are packed to within 16 bytes of their space on
the disc (`hi_body` 202,224 of 202,240 compressed bytes, `lo_body` 135,792 of 135,808 after a
120-vertex nudge), so keep edits smooth and local: moving a contiguous run of vertices repacks
inside the budget, while a scattered edit (every tenth vertex, say) does not - one measured attempt
needed 623 bytes more than `hi_body` has and the whole set was refused. If that happens, undo the
noisiest part of the sculpt and check the folder again; nothing was written.

**Vertex colours.** The game's per-vertex colour is baked lighting that multiplies the texture
in game. The export carries it as the `_NFL_COLOR` attribute (r g b a, 0..1; see it in the
Spreadsheet or paint it with an Attribute node), so textures show at full brightness in
Blender. Tick **Bake vertex colours into COLOR_0** in the export box for the darker in-game
look. Paint `_NFL_COLOR` and it comes back with **Write vertex colours from the file** (on by
default; an unedited file writes nothing).

**Textures and the Stadiums page.** Every embedded image is named after the material that maps
it and carries its `nfl2k5_texture_id` (materials and textures carry it too), so a stadium
exported here, edited in Blender and re-exported can be handed to the Stadiums page's texture
write-back, and the community Blender add-on's part handles find the same `source_*` extras the
Stadiums export has. The Stadiums page's own export is still positions only.

What you cannot change (yet): the number of vertices or triangles, bones, weights, animations,
and the body-type / face morph deltas (their channels are listed in the export). The player
body and head are shared base meshes; editing them changes every player.

## Build & Share: the SOFTDRINK patch

Open your disc image (File → Open), go to **Build & Share → Build**, and press
one of the three preset buttons: **Basic** keeps the game in 2004 and ticks only
the 2K5 fixes (throw ceiling 80 with realistic flight, real Catching and
Interception sliders, draft and free-agency AI, real returners, kicking power);
**Advanced** adds everything that modernises the game (EDGE, modern kicking and
overtime, acceleration, progression, arc by distance, scheme
labels, one-pool positions, the paired Standard and Far cameras with the new Standard as the
default, Franchise Auto Save, the 2026 franchise);
**Experimental** adds widescreen hor+ (set xemu's Display aspect to 16x9), the
dynamic-kickoff line-up, the ESPN scorebar, and the new menus and in-game panels in its look
(128 MB and widescreen). Untick anything you do not want, choose where the
patched **copy** goes, and Build. The original is never touched; a receipt is
written beside the copy. The **Install & Share** tab turns that copy into a `.2k5patch`
file anyone can check and apply to their own image.

For a ready-made LITE (64 MB) disc, install the v0.10 pack with 64MB in its name. To build your own LITE disc from v0.10 sources, use the recommended profile below. [Both packs](https://github.com/cruuz/softdrink-2k28/releases/tag/v0.10)

**Console memory** appears at the top of **Make my disc**. **Full (128 MB, recommended: xemu set to 128 MB)** is the
default and the main build, with every option and the Complex 4627 BIOS. **LITE (64 MB: xbased, original Xbox, Android)**
makes a disc for 64 MB machines. It is experimental; we have not tested it on a real Xbox or on Android. It
turns off and greys out every option that needs 128 MB or the real Xbox kernel (each says why), leaves out the 128 MB
and 4627 BIOS start-up checks, shows what each remaining option costs in memory, and says whether the selection is
predicted to fit at the hardest stadium or what to turn off. **Use the recommended LITE set** applies the memory
model's suggestion, and **Make my disc** refuses a selection that is predicted not to fit. A selection that fits only
with the default uniforms is made with a warning: a player-picked alternate kit at the heaviest stadium may not fit, so
if a game loops on the stadium shots, use the default uniforms. Roster edits that make the roster file bigger (the
SOFTDRINK 2K28 2026 rosters do) are fitted to the original game's roster size at 64 MB: the free agents beyond the
original game's count are left out, and franchise draft-pick ownership and the backfield labels fall back to the 2004
game's. The memory fit is an estimate. In xemu, use 128 MiB for the standard edition.
When you customize a downloaded pack, leave **Build for** on **Use the selected pack's edition** to keep its
authored settings, including the calendar and salary cap. To convert a standard pack for 64 MB, choose the
64 MB target before clicking **Customize SOFTDRINK 2K28…**. To use a 64 MB pack at 128 MiB, choose the 128 MB
target. Its existing feature choices stay selected, and you can enable additional features on the Build tab.

Modern overtime (in Advanced and Experimental) is the current NFL rule: a 10-minute
period (scaled from your quarter length), both teams get a possession unless the first
possession ends in a safety, a first-possession field goal or touchdown is answered by a
kickoff to the other team, and after both have possessed the next score wins; regular
season games can still end tied after one period, playoff games play on.

**Modern defensive positions** (Advanced and Experimental): the depth chart's slots become
4-3 EDGE / DT / SAM / MIKE / WILL and 3-4 EDGE / NT / DE / MIKE / WILL, and the four retail
front-seven roster positions become three pools - EDGE (4-3 ends and 3-4 outside backers),
DT (every interior lineman) and LB (every off-ball backer). The old OLB code is retired: it
still behaves exactly like an LB, but the build's roster pass moves every stock player out of
it, so after a Build no team has one. **It keeps its own name.** The roster, draft,
free-agency, trade and scouting screens each own a fixed position-filter list with one row per
roster code, and beta 58 renamed both linebacker rows "Linebackers", which is why those screens
listed "Linebackers" twice in a row. Only the real LB code is renamed now, so each screen shows
one "Linebackers" row; the retired "Outside Linebackers" row is still there and lists nobody,
the same way "Fullbacks" lists nobody on a team without one. (That was how it worked before;
the current release removes the empty row after a complete roster scan, see "Merge positions and remove the
empty OLB group" below.) If you import a roster
that still carries OLB players, they show up under "Outside Linebackers" with the OLB badge
instead of hiding inside a second "Linebackers".

**TEAM column on the Player Card** (Gameplay group, in Basic, Advanced and Experimental; the Build tab calls it
"Show each season's team on the Player Card"): the
franchise Player Card's season-by-season stats gain a TEAM column next to Yr, showing
which team each season was played for. **On the original 2004 rosters this one option also fills every past
season** (the real team history described next), so the column is complete from the first day of a new franchise;
before beta 80 a second option, "Past teams in Player Card stats", was needed and Basic left it off, which is why the
column read "--" in every past row of a Basic build (reported as "Team Card still empty"). The 2026 SOFTDRINK roster
carries its own history and needs nothing extra. The row for the season in progress shows the club
the player is on right now, so a trade shows up there at once (a player on injured reserve
or released shows the club he last played for). Every game he plays records his club in the
season he is playing, so a completed season shows the club of the **last game he played in
it**: after a mid-season trade, signing or release the row names the club he ended the year
with (or left). Seasons already played before the patch was in the save, the folded "pre"
row and the Total row read "--". Revision 2 (b77) fixes the earlier column, which looked
the club up in a roster field the game never fills, so seasons played in a franchise never
got a team (only the history baked into the roster did). The offensive-line Player Cards
have no stats table in the retail game and still have no TEAM column. MyCareer's MyPlayer
card is the same card and shows the column too. A season split between two clubs shows
only the later club. Saves stay loadable with or without the patch. Unwitnessed in game so far: it is executed against the game's own
code under an emulator in the test suite, so please report what you see.

**The ESPN scorebug** (Build tab and Presentation, EXPERIMENTAL only since the current release; disc images
only; the current release replaces this bar with the v3 static bar and adds Scorebar Studio, both described
below, so the rest of this paragraph describes older versions): one horizontal ESPN-style bar at
the bottom centre that never swaps sides: ESPN mark,
both abbreviations and scores, down & distance, quarter, clock, play clock: replacing the
retail two-row bug, its drive-direction side swap and the drop-box animations. It is built
entirely from your own disc: the retail scorebug scene and the frame, mark and digit atlases
are read out of your image (each checked against its known retail SHA-256 first), the modern
art is generated from them, and both are kept in the studio's private cache so later builds
are instant. Nothing retail travels in the download, which is why the studio needs your image
here and cannot do this step from a loose `default.xbe`.

Two things to expect. The shared digit sheet is drawn with the DejaVu Sans Bold font; if your
system does not have it the digits are left retail and the receipt says so. And the ticker
band under the bar (the "Bottom Line" strip) keeps its retail art in a build: that one atlas
was hand painted and there is no way to regenerate it from your disc. If you want it, apply the
published `SOFTDRINK patch advanced` `.2k5patch` from **Share** instead, which carries it.

**Real team history** (part of the TEAM column above since beta 80; before that a separate Build tab option, on in
ADVANCED and EXPERIMENTAL only; disc images only): the retail
roster already carries season-by-season stats for 1,325 players back to 1982, and the TEAM
column above can only learn teams from the seasons a patched disc plays. This step writes
the real club of those past seasons into the roster template from nflverse-data (CC-BY-4.0):
1,148 of the 1,325 players match by name and birth date and the data places 5,042 season rows.
**Every remaining row is filled with that player's own 2004 club** rather than left
blank, so 5,746 of the 5,838 rows the card can show name a team instead of 5,042 - the column
reads the same all the way down a career instead of dropping to "--" every few seasons. An
inferred row is a good guess, not a record: a player who changed teams in 2001 shows his 2004
club for 2001 unless the data (or your own CSV) covers that season. The build receipt counts
the two separately (`seasons_written` from the data, `seasons_inferred` from the 2004 club) and
`data/nfl2k5_retail_team_history.match.log` says which seasons the shipped data actually covers.
Only three things still read "--": the folded "pre" row and the Total row, a season the roster
carries no stats for (the card draws no row at all), and the 2004 free agents - 41 players, 92
rows - who are on no club, so there is nothing to infer. Only a franchise CREATED from the copy
shows any of it - an existing save keeps its own roster - and each row costs one dword of the
game's 50,000-dword history pool (36,866 -> 42,612), so the game's automatic folding of the
oldest seasons into the "pre" row starts a little earlier. To use your own data, or to correct
an inferred season, point the "Team history CSV" field at a UTF-8 CSV with the columns
`last_name,first_name,birth_date,season,team` (birth date `YYYY-MM-DD`; `position` and
`roster_index` optional; team = a 2004 abbreviation such as `ARZ`, `STL`, `TEN` or an nflverse
code such as `RAI`, `RAM`, `PHX`, `HOU` for the Oilers up to 1996). One line per season is
enough and a CSV row always wins over the 2004-club fill. Players are matched by name and birth
date, then last name and birth date, then name and position; a season is only written when the
roster has stats for it (the receipt lists every row that could not be used). In this cut
relocated franchises show the 2004 abbreviation (a 1990 Oilers season reads TEN). The history always counts
back from the original roster's own 2004 season, also in a build that starts the franchise in 2026: the
2026 option moves the calendar, not a retail player's seasons (beta 79 and earlier passed 2026 here, so an
Advanced or Experimental build kept none of the real rows and showed every player's 2004 club in every season).
The step only runs on the original roster: when the roster was replaced (the 2026 SOFTDRINK roster) or changed
so it no longer matches, the Build log and the receipt say why nothing was written and the build goes on.

**Modern draft-prospect names** (Build tab and Gameplay Patches, ADVANCED and EXPERIMENTAL; disc
images only): retail names every generated rookie and free agent from the 1990 US Census lists,
so draft classes are full of Harolds and Walters, a fifth of them with a Hispanic-origin name, and
no Jalen, Jordan or Isaiah ever turns up. The toggle rewrites the 485 first names and 485 surnames
of the roster template's name pool with the most common names of 2015-2025 NFL players
(nflverse-data, CC-BY-4.0; `data/nfl2k5_modern_names.csv`). The announcer rule: the game calls a
generated player by a recorded surname bank indexed by pool position, so the 433 surnames the bank
knows (Smith, Johnson, Jackson...) keep their slot and are still called by name, while the 52 slots
that held Hispanic-origin or developer names take modern surnames (Diggs, Chubb, Kamara...) and a
rookie with one of those is announced by jersey number instead of a wrong name (a small executable
cave decides per surname, so the executable and the disc's roster template must come from the
same build). Only a franchise CREATED from the copy sees the new names: an existing save carries
its own roster copy. To use your own list, point the "Prospect names CSV" field at a UTF-8 CSV with
the columns `first,last` (485 rows in pool order; an `index` column is optional; `#` comment lines
allowed): ASCII letters plus `' - .`, 1-12 characters each, no empty names, and the whole list must
fit the pool's 13,238 UTF-16 bytes (the built-in list uses all of them; shorter names buy room). A
surname equal to the retail one at its index keeps its call-out, any other surname is announced by
number; the build receipt lists every slot as kept or replaced. Unwitnessed in game: please report
whether a drafted Smith is called by name and a drafted Diggs by number.


## Optional gameplay changes

Most of these experiments have not been seen in the running game yet; MyCareer and the 16 reserves have. Build exposes weight/speed collisions independently of movement, paired read-option controls, a second screen-pass experiment, Guardian overlays, MyCareer setup, 16 reserves and two extra created teams. All are off in every preset. The Crib movie cut and the Sprite scorebug are on in Experimental. Diagnostic scorebug probes are CLI-only.

Create a Play now includes an Info reference; the wizard retains its Rules page. Gameplay includes Senior Bowl preparation, with native simulation disabled. The 2026 franchise rules option remains unavailable until its owner supports saved counters and native player outcomes. MyCareer prepares a created player called MyPlayer at any of the 17 positions and supplies the paired setup to Build. Larger roster saves require the matching disc and an explicit signed-copy migration on Rosters; no team automatically receives a seventeenth reserve.

[Modern mode names](modern_2k_mode_names.md) previews Play Now, MyNFL and MyPlayer in Game Text. The checkbox shares the source binding with Build, and Experimental enables it only when every current manifest span fits. Use the original source to restore retail names. [Animation import](nfl2k5_animation_import.md) exposes the bounded clip and limb workflows. [Stadium Blender textures](nfl2k5_stadium_blender_workflow.md) exports PNG textures with UV coordinates and stages only changed pixels; it does not import changed UVs or geometry.

Hi-res Build has six selectable families. Its worker checks the modeled texture cost before encoding and disc copying, and rejects stale replies after a folder or selection changes. A result below the ceiling does not prove whole-game fit; headroom is unknown. The 128 MiB target remains disabled because the game limits texture addresses to the first 64 MiB.

## Scorebar Studio

**Scorebar** is a new page in the sidebar, between MyCareer and Build & Share, for the people who asked
for an easy scorebug editor. The game's bar is one small picture cut into eight fixed cells; this page
paints those cells and the game draws everything else (team names, scores, down and distance, quarter,
clock and play clock in its own fonts, the team with the ball in yellow). Pick a preset on the right
(**Reference (v10)**, the **Fable ESPN template**, **Plain dark**, or **Retail-like**, an approximation
from colours alone), press **Start from this preset**, then click a part on the left and use **Colour**,
**Blend two or three colours**, **Corner rounding**, **Draw a border** and **Opacity**, or **Use my
image...** to fit your own picture into the part. The preview updates at once, at 4:3 or 16:9, in four
sample states, and the line under it counts the colours against the limit and estimates the game's
2,400-byte slot; undo and redo work on every step. **Save folder...** writes a complete template folder
(the same format the Build tab's scorebar folder field takes), **Open folder...** reads one back
losslessly, and **Use in Build** fills that field for you; you still tick **Experimental ESPN scorebar**
on the Build tab and build a disc copy. Limits, stated on the page: one bar for every team (team colours
are preview only), no live fonts, cells or timeout marks, and nothing painted here has been seen in a game
yet. The two-minute guide with pictures is `docs/mod_editor/scorebug_studio.md`.

## Rosters > NFL Moments, and "Use saved NFL Moments edits"

The 25 NFL Moments do not use the live teams: each side loads one of 35 shared historic
roster files on the disc (53 players each), matched by team name and year. Open a game disc (an Xbox save
has no scenarios) and **Rosters** grows an **NFL Moments** subtab: pick a moment and a side, read
which historic file it loads and which other moments share it, tick the acknowledgement that every use of
that historic roster will change, then edit the 53 players in the grid, **Import roster CSV** in the
Rosters format (**Export roster CSV** gives you a starting file), or paste scenario edits (scores, clock,
field position, sides, conditions) as JSON in the box. **Save build edits** validates the plan and writes
it; on the Build tab tick **Use saved NFL Moments edits** and choose that plan. It runs last, after
every other resource pass, refuses a plan whose source bytes no longer match the disc, and cannot be
combined with the merged position pools or the roster arena growth. Editing a historic roster changes that
team wherever the game uses it, not only in that moment. This page edits the original 25 moments; a plan with more is refused. The 26 added ones come with
**NFL Moments: more moments** on the Build tab. Never part of a preset; unwitnessed in game.

## Historic moments: real rosters

**Historic moments: real rosters** (Build tab and Gameplay Patches; disc images only; off in the Basic, Advanced and Experimental
presets, on in the SOFTDRINK 2K28 release) uses Pro Football Reference box-score starters and season jersey numbers with the nflverse
roster base (CC-BY), keeping each retail slot's position, ratings and appearance. All 22 starters are
placed at starting depth for each file's chosen moment; 12 moments share a file with another season,
so their missing starters are listed in the roster report. Across the 35 files, 1,732 numbers are
supported by the season pages and 123 remain unknown; the fixed roster mix still needs 105 reserves
from other seasons. Box-score starters do not establish every player on the field for a particular
snap. It needs the retail position layout (it refuses the merged position pools) and cannot be
combined with a saved NFL Moments plan in the same build. Experimental.

## Team Kit import into another project, and the receipt

A Team Kit bundle exported from one project now imports into another project made from the same source.
The importer decides per component: a PNG that still equals its export baseline is skipped and never
overwrites an edit already in your project (a number sheet, another style's jersey); a PNG you changed is
imported, and if your project already had a different edit in that slot the import goes through and says
so. Choose the matching team, style and sides in Team Kit before importing. Under the private-export
warning the page keeps a receipt of the last import (imported, skipped unchanged, overwritten), the status
line repeats it, and the dialog's **Details** list every component by set, group and label. Bad bundles
(wrong team or style, missing or duplicate files, wrong size or format) still refuse before anything
changes. Big projects save fast again: a 351-edit save takes a tenth of a second instead of 23 seconds.
On an older build, export a fresh bundle from the main project, copy your edited PNGs over it and import
that.

## Number sheets and encoded preview

Use a transparent PNG with the ten digits in order: one row (0 to 9), one
column, or two rows with 0-4 above 5-9. With 64x64 cells that is 640x64,
64x640, 320x128 or 128x320, and larger cells work too. Detect layout finds
the layout itself, including sheets with margins, gaps or tall cells and
canvases such as 1024x512, as long as the digits do not touch; the preview
says how the sheet was cut. A sheet that cannot be read says what it saw and
how to fix it. A flat fill with one outline colour fits most slots and one flat
colour fits the smallest; gradients and shadows fit roomy slots as drawn and
are simplified, never the outline, when a slot is too small. Leave out labels
and guides.

Choose the uniform, digit family, layout and Match retail size. Each glyph
is fitted inside the original digit's box without changing its aspect.
As authored keeps your placement for expert work. The encoded preview shows
what the build will write above the retail comparison at every level, plus
a 57 pair at an estimated small size. KEPT RETAIL badges and the Import
button count any digits that cannot fit, and the notes say why and by how
many bytes. Check my images predicts the same
outcome when the game source is loaded. Save the project and inspect front,
back and shoulder numbers in play. Camera lighting and appearance remain
unwitnessed until played. See [the number sheet guide](number_sheets.md).

## Franchise Auto Save

**Franchise Auto Save** (Build tab and Gameplay Patches; on in Advanced and Experimental,
off in Basic) turns the First Person Football rows in Franchise setup and in Coach's Desk > Options >
Franchise Options into an **Auto Save** switch, Off or On. It starts Off, or On in a new MyNFL when
**New MyNFL: Existing Injuries, Auto Save On** is ticked (Experimental and the pack). Save or load the franchise once
by hand so the game knows the slot; then, with the switch On, it saves to that slot, without a
question, when you are back at the Coach's Desk, after a game or after simulated weeks. Go back to the
Coach's Desk before you switch off. If a save fails, the game says so. Manual saves still show the
game's prompts, and a notice appears if the slot is gone. The setting lives in the save's old First Person
Football word, so saves keep their size and signing. A disc that carries the earlier Auto Save (v0.9 and the beta 81
previews) cannot get the new one in place; build from your retail disc to get the weekly save. Both saves
were seen in the emulator at the Coach's Desk; long sessions and a lost destination are untested.

## Merge positions and remove the empty OLB group

The one-pool positions option is now called **Merge positions and remove the empty OLB group** (Build tab;
on in Advanced and Experimental). It still creates the EDGE, interior-line and linebacker pools, and after
the last roster writer it scans every roster on the disc: only a complete scan proving no outside
linebacker remains removes the empty "Outside Linebackers" group from the roster, draft, free-agency,
trade and scouting screens; any player still carrying the position keeps his group, and Fullbacks and
every other group are unchanged. If you will load an older or custom roster or franchise save on the
disc, also tick **Keep Outside Linebackers for existing saves** (off in every preset) so those players
stay selectable. The build receipt says which happened. Unwitnessed in game.

## MyCareer: create MyPlayer, then play him in the game

What ships: the **MyCareer** page (below the categories) creates MyPlayer from a signed Franchise save at
the NFL Draft. Choose the save, a first and last name, a position (any of the 17; C, G, T, DT and DE take
the generated prospect ratings, the others one of that position's three retail templates), the controller,
a Standard or Far camera, optionally **Lock MyPlayer as a starter at his first club**, and an output
folder, then press **Create MyPlayer**. It writes a signed `MyCareer.zip`, its JSON and a receipt; tick
**MyCareer** on the Build tab and point it at that setup (an older setup without a position
is refused with a message to create MyPlayer again). In the built game, MyCareer sits on the Game Modes
row where First Person Football was and opens the native Load and Save screen; a build without a setup
only explains itself. The CPU calls plays, snaps and kicks and manages the club; input stays on MyPlayer's
body. Off in every preset. The in-game mode ships behind the Build caption "MyCareer: draft and
upgrades": create MyPlayer on the game's own screen, sign as an undrafted free agent or enter the
draft, live in the MyCareer Hub, earn XP and buy upgrades. Six positions were played in the running game on test discs
of the 128 MB release, which has it on. Senior Bowl preparation has not been seen in the game.
