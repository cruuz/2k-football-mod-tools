# When the game freezes: check your disc, then capture the freeze

When the picture stops, commentary may repeat the last audio the emulator played. That symptom can accompany an incomplete copy, a custom edit, a particular save, an emulator issue or a game bug. Check your disc first. If the freeze repeats, capture where it happens and include the save, game mode and emulator settings you used.

## 1. Check your SOFTDRINK disc

In Studio, open **Help → Check my SOFTDRINK disc…** and select your finished game image. Studio compares the game files with its list of released discs. You can copy the result into a bug report.

Linux, Steam Deck and macOS (open a terminal in the 2K5 Mod Studio folder):

    python3 -m mod_editor.core.nfl2k5_disc_check "/path/to/SOFTDRINK 2K28 v0.10.xiso.iso"

Windows (installed Studio: open a Command Prompt in the Studio's `app` folder):

    ..\runtime\python.exe -m mod_editor.core.nfl2k5_disc_check "D:\Games\SOFTDRINK 2K28 v0.10.xiso.iso"

The check reads the game files across the entire disc and can take several minutes.

* **The files match.** If the game freezes, include the screen and last input in your report.
* **A file is cut short.** The image ends before the game can read the whole file. Install from your clean disc again and check the new image.
* **Some files differ.** The report names the files and shows the affected ranges in MiB. An intentional edit to a playbook or the game executable can produce this result. Compare it with your Build summary. If you expected the official game, use **Install SOFTDRINK 2K28** and check the new image.
* **The disc differs more broadly.** Customize and other build options can change file sizes or contents. To check the release, select an image made with the official patch.
* **It is the retail disc.** An image whose game file (default.xbe) is the original ESPN NFL 2K5 (USA) one is checked against the retail disc instead. A clean copy is named as the retail disc; use **Install SOFTDRINK 2K28** with it. If other files differ from retail, the report lists them: make a new copy of your disc before you install.
* **The Xbox Live update programs are missing.** update.xbe and dashupdate.xbe are on every pressed disc, but many good dumps leave them out or carry a small stand-in. 2K5 Mod Studio does not read them, and the game uses them only in its Xbox Live code. When they are missing or not the original size the report names them and the disc still matches; **Install SOFTDRINK 2K28** works with it. If one of them is the original size but its bytes differ, the report lists it as a difference: the game's Xbox Live code can restart the console into dashupdate.xbe when the console's own dashboard is missing or older, so make a new copy if you did not change it yourself.

For a script, pass `--json` to the same command. The existing `damaged` state covers both small differences and truncation. A nonempty `cut_short` list identifies a file that actually runs past the end of the image.

The report also names the **NFL history games** count and whether the **Anniversary field art** files are present. These explain the difference between the 128 MB SOFTDRINK install (50 games, 51 field files), the 64 MB edition and a Build & Share preset (25 games, original fields) without calling a smaller edition damaged. See [Only 25 NFL history games, or missing field art](troubleshooting_history_field_art.md).

## 2. Capture a freeze

xemu has a built-in debugger port. When it is on, the capture tool can ask a frozen game where it stopped
and write a short text file to post with your report. It is off unless you turn it on, and it listens on your
own computer only.

**If you start the game from the Studio** (Play latest disc in xemu), turn it on once:

    python3 -m mod_editor.core.nfl2k5_freeze_capture --enable 1234

(Windows: `..\runtime\python.exe -m mod_editor.core.nfl2k5_freeze_capture --enable 1234`.) Turn it off again
with `--disable`.

**If you start xemu yourself**, add the debugger option to its command line:

* Linux Flatpak: `flatpak run app.xemu.xemu -gdb tcp:127.0.0.1:1234`
* Linux AppImage or Steam Deck: `./xemu.AppImage -gdb tcp:127.0.0.1:1234`
* Windows: make a shortcut to `xemu.exe` and add ` -gdb tcp:127.0.0.1:1234` after the program path.

Then play as usual. **When the game freezes**, leave xemu open and run:

    python3 -m mod_editor.core.nfl2k5_freeze_capture --port 1234

(Windows: `..\runtime\python.exe -m mod_editor.core.nfl2k5_freeze_capture --port 1234`.)

It samples where the processor is, reads the calls that led there and the game's play state (game mode, play
calling option, down, who has the ball, how many plays), lets the game run on, and writes
`2k5-freeze-capture-<date>-<time>.txt` in your home folder. Post that file, say what was on the screen, and
which disc you play (the released SOFTDRINK disc or your own build).
