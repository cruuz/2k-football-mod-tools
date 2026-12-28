# Only 25 NFL history games, or missing field art

You see only the original 25 NFL history games, field artwork is missing, or the screen is black with unnamed players.
The cause is almost always the edition of the disc, the way it was built, or the emulator's graphics renderer,
not a patch that silently wrote a partial disc.

## Only the original 25 games

The 26 extra NFL Moments and the 51 NFL Moments field files are part of the **Full edition (128 MB) of SOFTDRINK
2K28 v0.10**. They are deliberately left out of:

* the **LITE edition (64 MB)**, which is smaller on purpose, and
* **Build & Share** presets (Basic, Advanced and Experimental). A build preset makes your own disc from your own
  choices; it does not turn on the released disc's extra moments and named historic players unless you select them.

To get all 51 history games, use **Install SOFTDRINK 2K28** with the Full edition, or turn on **NFL Moments:
more moments** and **NFL Moments: named previews and period fields** in your build. A custom build with those options off is working as intended,
not damaged.

## Missing field art or a black screen with unnamed players

If the history games are there but the fields are missing, or the game shows a black screen with uniformed players
who have no names, check the runtime first:

* Play the image in **xemu** with its own graphics renderer. Third-party renderers and Android ports (2K5Remade DX12,
  hakuX and similar) can drop field textures or name plates.
* Make sure xemu loads the new image the Studio saved, not a raw dump, a `.chd`, or a partly copied file.
* Open **Help → Check my SOFTDRINK disc…** and select the image. Its report now ends with two plain lines:

      - NFL history games: 51 (the 26 extra moments are on this disc).
      - NFL Moments field art: present (51 field files).

  The report still says 50 and 25. The disc has 51 games, 26 of them extra.

  If it says **25** and **not present**, the image is the LITE edition or the build-preset disc described above. If it says
  **partial** or the disc is called damaged or cut short, make a fresh copy and check again before installing.

The check reads the image only. It never changes the disc, and an unrecognized `default.xbe` is reported as "could not
be told", not as damage.

## What to post

Include the two lines above, the edition or workflow you used (Install SOFTDRINK 2K28, LITE, or Build & Share), your
emulator and graphics renderer, and whether a fresh copy of the image behaves the same.
