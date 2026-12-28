"""Compile the creator pages with the menu core. code(base, state) -> (bytes, labels); needs gcc and binutils (32 bit)."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "menu_look"
sys.path.insert(0, str(CORE))
import importlib.util
_spec = importlib.util.spec_from_file_location("menu_look_build", CORE / "build.py")
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)


CAREER_FLAGS = ("-m32 -Oz -ffreestanding -fno-builtin -fno-pic -fno-stack-protector -fno-asynchronous-unwind-tables "
                "-fomit-frame-pointer -fno-jump-tables -mpreferred-stack-boundary=2 -mno-sse -mno-mmx -fshort-wchar "
                "-ffunction-sections -fdata-sections -w -c").split()
ENTRIES = ("create_native", "create_team", "create_team_scene", "create_team_man", "create_team_star", "create_page", "page_end", "keyboard", "page_event", "create_career_hook")


def shared(tmp):
    """The core with its 128 bytes of state at a place we name; its own build lays them out by itself."""
    text = (CORE / "core.c").read_text()
    if text.count("\nState state;\n") != 1:
        raise SystemExit("the core keeps its state in another way now")
    path = Path(tmp, "core.c")
    path.write_text(text.replace("\nState state;\n", "\nextern State state;\n"))
    return path


def code(base, state, sources=("create", "native", "keyboard", "team"), *_, career=None):
    """career: labels of the installed Career Home section and its MyCareer, plus career_loaded (address of the
    section's count of users); None = a build without MyCareer."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["as", "--32", CORE / "look.s", "-o", "look.o"], cwd=tmp, check=True)
        files = [shared(tmp), *(HERE / f"{n}.c" for n in sources)]
        for f in files:
            subprocess.run(["gcc", *core.FLAGS, "-I", CORE, "-DNO_LOADING_LOGOS", "-fno-zero-initialized-in-bss", "-ffunction-sections", "-fdata-sections", f, "-o", f"{f.stem}.o"], cwd=tmp, check=True)
        names, defs = [f"{f.stem}.o" for f in files], []
        if career:
            subprocess.run(["gcc", *CAREER_FLAGS, HERE / "career.c", "-o", "career.o"], cwd=tmp, check=True)
            names.append("career.o")
            own = set(subprocess.check_output(["nm", "--defined-only", "-j", *names], cwd=tmp, text=True).split())
            defs = [f"--defsym={k}={v:#x}" for k, v in {**career, "career_handler": career["creator_handler"]}.items()
                    if k not in own and isinstance(v, int)]
        Path(tmp, "code.ld").write_text("SECTIONS { . = start; .text : SUBALIGN(4) { *(.text*) *(.rodata*) *(.data*) } /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) } }")
        subprocess.run(["ld", "-melf_i386", "--gc-sections", "-T", "code.ld", f"--defsym=start={base:#x}", f"--defsym=state={state:#x}", f"--defsym=room_state={state + 128:#x}",
                        *defs,
                        *(f"--undefined={n}" for n in ENTRIES if career or n not in ("create_career_hook", "page_event")), "-z", "noexecstack", "--no-warn-rwx-segments",
                        "-e", "create_native", "look.o", *names, "-o", "all.elf"], cwd=tmp, check=True)
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", "all.elf", "body"], cwd=tmp, check=True)
        rows = subprocess.check_output(["nm", "--defined-only", "all.elf"], cwd=tmp, text=True)
        labels = {k: int(v, 16) for v, t, k in map(str.split, rows.splitlines())}
        bss = subprocess.check_output(["size", "-A", "all.elf"], cwd=tmp, text=True)
        assert not any(r.startswith(".bss") and int(r.split()[1]) for r in bss.splitlines()), "own writable data"
        return Path(tmp, "body").read_bytes(), labels
