# Install SOFTDRINK 2K28 in 5 steps

1. Download and open **2K5 Mod Studio beta 81.1**. It downloads the SOFTDRINK patch for you in step 4. On a Mac, on Linux and on the Steam Deck you need Python 3.11, 3.12 or 3.13 first. [Studio downloads](https://github.com/cruuz/2k-football-mod-tools/releases/tag/beta-81)
2. On **Home**, press **Install SOFTDRINK 2K28** and choose your **unmodified ESPN NFL 2K5 USA Xbox disc image**. Use the original image for each update.
3. Leave **Full** selected (128 MB, recommended), or choose **LITE** (64 MB). The page shows the size, the address, the folder and the free space it needs.
4. Press **Download and install** and wait for **Your disc is ready**. The Studio downloads the patch, checks it and makes the **new image**. After a break or **Cancel**, press the button again and the download goes on where it stopped.
5. In xemu, choose **Machine → Load Disc** and select that **new image**, or click **Play in xemu** in Studio. In the game, **start a fresh franchise**: the new players are already on the disc. Existing franchises keep their saved rosters.

If you downloaded the `.2k5patch` file yourself, press **I already have the SOFTDRINK download** on **Home** and choose it as downloaded. Do not unzip it. [Full and LITE](https://github.com/cruuz/softdrink-2k28/releases/tag/v0.10)

To change something first, press **Customize** on **Home**, then **SOFTDRINK 2K28 (recommended)** under **Starting point**. Every option starts as in the release. Uncheck or change what you like, then **Make my disc**.

For the **Full edition**, choose **128 MiB** in xemu and use the tested **COMPLEX 4627** Flash ROM. For the **LITE edition (64 MB)**, choose **64 MiB**. A franchise saved on the Full edition shows as **Damaged** in LITE. Do not delete it; it still loads on the Full edition. After a memory or BIOS change, close xemu completely and reopen it. A startup message on the Full edition gives the detected kernel number when it needs a different BIOS. [Recommended xemu settings](recommended_xemu_settings.md) · [Startup message guide](2k5_mod_studio_faq.md)

To report a freeze, open **Help → Check my SOFTDRINK disc…** and select your finished game. Include its result, the pack version and memory variant, your platform and renderer, the in-game screen or play, and whether it happens in a fresh franchise or only after loading a save. For a custom build, include the Studio build receipt. On Steam Deck, the same xemu settings apply. PC and Android ports and XBased use different runtimes. Identify the runtime when reporting an issue.
