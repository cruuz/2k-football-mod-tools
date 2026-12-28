# Editor fixes and common questions

These answers describe the Discord bugs update after its protected UI wiring is
integrated. The accompanying report distinguishes shipped code from that handoff.
No new game behavior has been witnessed in this work.

- **B3, update notice:** The updater compares known RC version labels with their
  matching beta release tags. If the notice still appears after restarting,
  check the version and folder of the copy you opened. Update now is available
  only when the release includes the matching SHA-256 verification file.
- **B7, repeated choices:** Selecting the same option in Gameplay and Build does
  not queue the patch twice. Both views use one choice after this update. Review
  the source, output and selected changes before making the disc.
- **B9, unchanged output:** A build that produces identical bytes says
  "No changes written". Check whether the patches are already installed on the
  source and whether you opened the output named in the receipt.
- **B22, saved Gameplay choices:** Gameplay choices are saved with your project
  after this update. Review them after reopening an older project, because
  choices missing from an old file cannot be recovered automatically.
- **B17, disabled buttons:** Open a disc and make a project edit or select a
  Gameplay change before making a disc. Check my images checks staged images;
  selecting only Gameplay changes gives it no images to check. The button's
  help text explains what is missing or whether another operation is running.
- **B11, stock textures after reopening:** Open your original disc and load
  your saved .2k5mod project to continue editing. A modified archive that the
  editor cannot read is refused instead of being shown with cached stock art.
- **B14, short first names:** Use the native Rosters editor. It supports names
  up to 15 characters when the shared name pool has room, and can reuse an
  existing name. If the pool is full, the message gives the required space and
  suggests reusing a name or shortening another name.
- **B16, WinError 193:** Extract the Windows xemu download and choose xemu.exe
  in Set up xemu. Choose a build for your PC's CPU type. A 64-bit xemu needs
  64-bit Windows; a shortcut, archive or program for another operating system
  cannot be launched as xemu.
- **B12, missing portraits:** A player's Photo ID chooses a numbered portrait;
  changing the name does not change the picture. Replace that portrait and
  include both your portrait project and roster edits in the same disc build.
  An existing game save keeps its own Photo ID and may need editing too.
- **B10, Photoshop imports:** Photoshop PNGs are supported, including RGB,
  RGBA, indexed, grayscale, 16-bit and interlaced PNGs. Keep the exported
  texture's exact dimensions. DDS import is not supported in this PNG lane;
  export the base image as PNG while keeping its alpha channel. The error
  identifies a wrong size, corrupt file or other unsupported input.

## Replace a roster player's portrait

1. Open your original disc. In Rosters, select the player and record the Photo
   ID. Choose an existing ID in the portrait picker when assigning a picture.
2. In Find player images or the portrait asset browser, find that numbered
   portrait. For example, Photo 1234 selects Portrait 1234. The historical name
   on its label is only a description of the original owner.
3. Export the portrait, edit the 128x128 image and import the PNG into the
   project. The game stores a palette image, so Check my images can report
   color reduction needed to fit its fixed slot.
4. Export the roster edits to Build and check the roster edits option. Save
   your .2k5mod project, which contains the authored portrait replacement and
   Build choices. Custom roster JSON, playbook packs, artwork folders and other
   files referenced by Build choices must remain available at their saved paths;
   saving choices does not embed those external files.
   A build holds one roster file, so with SOFTDRINK 2K28 (recommended) your
   file takes the place of the 2026 rosters. To change players on a SOFTDRINK
   disc, use Save disc copy on the finished disc.
5. Make the disc from the open project. The confirmation must list the shared
   project and roster edits, along with the Gameplay choices you want. Keep
   the output receipt and use its output path when launching.
6. For an existing roster or franchise save, edit its Photo ID too and save
   a signed copy. A changed disc roster affects a new game roster; it does not
   rewrite an existing save. Check the picture in game after integration.

PNG color profiles are accepted as metadata. The importer does not perform ICC
color conversion. It converts 16-bit channels to the high eight bits and keeps
transparency comparisons at full precision before that conversion.


## Reopening a modded 2K5 disc in xemu

- **Does it need to be .iso, not .xiso?** No. A valid Xbox disc image may be named `.xiso`, `.iso` or `.xiso.iso`. Renaming the file does not convert its contents. The Studio's `.xiso.iso` output name is fine.
- **Where is my disc after closing the tool?** Your disc: ~/2K5 Mod Studio Builds/NFL 2K5 Modded.xiso.iso. To play again later: open xemu, then Machine > Load Disc. The Launch footer gives the actual file and folder if you selected another destination.
- **Why did standalone Flatpak xemu lose access?** Older builds allowed the build folder for one launch only. Launch now remembers a read-only folder override for `app.xemu.xemu` and tells you when it adds one. If that command fails, the current launch still receives its existing permission and the message explains that later launches may need the folder allowed in Flatpak settings.
- **Which xemu settings are updated?** Only `[sys.files] dvd_path`. The Studio uses xemu's SDL preference location: Linux `$XDG_DATA_HOME/xemu/xemu/xemu.toml` (default `~/.local/share`), macOS `~/Library/Application Support/xemu/xemu/xemu.toml`, Windows `%APPDATA%/xemu/xemu/xemu.toml`, or an existing `xemu.toml` beside the Windows executable for portable mode. Flatpak uses `~/.var/app/app.xemu.xemu/data/xemu/xemu/xemu.toml`. An explicit `-config_path` takes priority. Existing settings and comments are retained; an unusual hand-authored TOML layout that cannot be edited safely is reported rather than overwritten.
