"""Linux: which system files the Studio's window still needs, and the one line that installs them (hotfix 81.2).

PyQt5 brings Qt, but not the small X11 libraries Qt's window plugin ("xcb") is linked to, and a fresh Ubuntu has only some of
them. Qt then says "Could not load the Qt platform plugin xcb ... even though it was found". Both launchers run this file with
the Studio's own Python. It prints nothing when all is there.

    python3 -I packaging/linux_libraries.py [--venv]      --venv: this Python could not make a private runtime either
"""
from __future__ import annotations

import ctypes
import glob
import importlib.util
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

DISCORD = "https://discord.gg/FkNSKRAKch"
#: library: its package on (Debian, Ubuntu, Mint), (Fedora), (Arch), (openSUSE)
PACKAGES = {
    "libxcb-icccm.so.4": ("libxcb-icccm4", "xcb-util-wm", "xcb-util-wm", "libxcb-icccm4"),
    "libxcb-image.so.0": ("libxcb-image0", "xcb-util-image", "xcb-util-image", "libxcb-image0"),
    "libxcb-util.so.1": ("libxcb-util1", "xcb-util", "xcb-util", "libxcb-util1"),
    "libxcb-keysyms.so.1": ("libxcb-keysyms1", "xcb-util-keysyms", "xcb-util-keysyms", "libxcb-keysyms1"),
    "libxcb-render-util.so.0": ("libxcb-render-util0", "xcb-util-renderutil", "xcb-util-renderutil", "libxcb-render-util0"),
    "libxcb-xinerama.so.0": ("libxcb-xinerama0", "libxcb", "libxcb", "libxcb-xinerama0"),
    "libxcb-xkb.so.1": ("libxcb-xkb1", "libxcb", "libxcb", "libxcb-xkb1"),
    "libxcb-randr.so.0": ("libxcb-randr0", "libxcb", "libxcb", "libxcb-randr0"),
    "libxcb-shape.so.0": ("libxcb-shape0", "libxcb", "libxcb", "libxcb-shape0"),
    "libxcb-shm.so.0": ("libxcb-shm0", "libxcb", "libxcb", "libxcb-shm0"),
    "libxcb-sync.so.1": ("libxcb-sync1", "libxcb", "libxcb", "libxcb-sync1"),
    "libxcb-xfixes.so.0": ("libxcb-xfixes0", "libxcb", "libxcb", "libxcb-xfixes0"),
    "libxcb-render.so.0": ("libxcb-render0", "libxcb", "libxcb", "libxcb-render0"),
    "libxcb.so.1": ("libxcb1", "libxcb", "libxcb", "libxcb1"),
    "libxkbcommon-x11.so.0": ("libxkbcommon-x11-0", "libxkbcommon-x11", "libxkbcommon-x11", "libxkbcommon-x11-0"),
    "libxkbcommon.so.0": ("libxkbcommon0", "libxkbcommon", "libxkbcommon", "libxkbcommon0"),
    "libX11-xcb.so.1": ("libx11-xcb1", "libX11-xcb", "libx11", "libX11-xcb1"),
    "libX11.so.6": ("libx11-6", "libX11", "libx11", "libX11-6"),
    "libSM.so.6": ("libsm6", "libSM", "libsm", "libSM6"),
    "libICE.so.6": ("libice6", "libICE", "libice", "libICE6"),
    "libGL.so.1": ("libgl1", "libglvnd-glx", "libglvnd", "Mesa-libGL1"),
    "libEGL.so.1": ("libegl1", "libglvnd-egl", "libglvnd", "Mesa-libEGL1"),
    "libfontconfig.so.1": ("libfontconfig1", "fontconfig", "fontconfig", "libfontconfig1"),
    "libfreetype.so.6": ("libfreetype6", "freetype", "freetype2", "libfreetype6"),
    "libdbus-1.so.3": ("libdbus-1-3", "dbus-libs", "dbus", "libdbus-1-3"),
    "libglib-2.0.so.0": ("libglib2.0-0", "glib2", "glib2", "libglib-2_0-0"),
    "libgthread-2.0.so.0": ("libglib2.0-0", "glib2", "glib2", "libgthread-2_0-0"),
}
#: the words of /etc/os-release that say which of the four it is, and the command that installs there
FAMILIES = (({"debian", "ubuntu", "linuxmint"}, "sudo apt install -y"), ({"fedora", "rhel", "centos"}, "sudo dnf install -y"),
            ({"arch", "manjaro"}, "sudo pacman -S --needed"), ({"suse", "opensuse", "sles"}, "sudo zypper install -y"))


def system(path: str = "/etc/os-release") -> set[str]:
    """The names this Linux gives itself: {"linuxmint", "ubuntu", "debian"}, for example."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    found = set()
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key in ("ID", "ID_LIKE"):
            found.update(word.lower().split("-")[0] for word in " ".join(shlex.split(value)).split())
    return found


def missing() -> list[str]:
    """The libraries Qt's window needs and this computer does not have."""
    spec = importlib.util.find_spec("PyQt5")
    folder = Path(next(iter(spec.submodule_search_locations or ()), "")) if spec else None
    plugin = folder / "Qt5/plugins/platforms/libqxcb.so" if folder else None
    if plugin is None or not plugin.is_file():          # before the packages are installed, or a PyQt5 of the system's own
        return [name for name in PACKAGES if not _loads(name)]
    found: dict[str, None] = {}
    for binary in (plugin, *(Path(item) for module in ("QtWidgets", "QtGui", "QtCore")
                             for item in glob.glob(str(folder / f"{module}*.so")))):
        try:
            done = subprocess.run(["ldd", str(binary)], capture_output=True, text=True, timeout=60,
                                  env={**os.environ, "LC_ALL": "C"})
        except (OSError, subprocess.SubprocessError):
            return [name for name in PACKAGES if not _loads(name)]
        found.update(dict.fromkeys(re.findall(r"(\S+) => not found", done.stdout)))
    return list(found)


def _loads(name: str) -> bool:
    try:
        ctypes.CDLL(name)
    except OSError:
        return False
    return True


def command(names: list[str], ids: set[str], *, venv: bool = False, image: bool = False) -> str:
    """The one line for this Linux, or "" where there is none (SteamOS keeps its system locked; an unknown system)."""
    if "steamos" in ids:
        return ""
    for index, (words, line) in enumerate(FAMILIES):
        if ids & words:
            packages = ["python3-venv"] if venv and index == 0 else []
            packages += [PACKAGES[name][index] for name in names if name in PACKAGES]
            if index == 1 and image:
                line = "sudo rpm-ostree install"        # Bazzite, Silverblue: the system is an image
            return f"{line} {' '.join(dict.fromkeys(packages))}" if packages else ""
    return ""


def message(names: list[str], ids: set[str], *, venv: bool = False, image: bool = False) -> str:
    if not names and not venv:
        return ""
    line = command(names, ids, venv=venv, image=image)
    unknown = [name for name in names if name not in PACKAGES]
    if not line:
        if not names:
            return ""
        return ("Your Linux does not have all the system files that the window of the Studio needs:\n\n    " + "\n    ".join(names)
                + f"\n\nPlease ask on the Discord ({DISCORD}) and send this text.")
    return ("Your Linux needs a few small system packages before the Studio can run.\n"
            "Open a terminal, paste this line and press Enter:\n\n"
            f"    {line}\n"
            + ("\nThen restart the computer.\n" if image and "rpm-ostree" in line else "")
            + (f"\nStill missing after that: {', '.join(unknown)}. Please ask on the Discord: {DISCORD}\n" if unknown else ""))


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        text = message(missing(), system(), venv="--venv" in sys.argv[1:], image=Path("/run/ostree-booted").exists())
        if text:
            print(text.rstrip("\n"))
