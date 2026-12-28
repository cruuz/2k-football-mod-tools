"""The packers give the same bytes and counts where NumPy counts in 32 bits by default (NumPy 1.26 on Windows), without the compiled helper."""
import hashlib, json, os, random, subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
# the sums of a run that counted in 64 bits
RIGHT = {
    "greedy 3000 3 11": "8c9f907f24c65940",
    "greedy 3000 3 12": "b6329edb3d430876",
    "greedy 3000 3 13": "68300cbac5922f2e",
    "greedy 3000 40 11": "3e3f27a1918860a3",
    "greedy 3000 40 12": "325000630e425f7f",
    "greedy 3000 40 13": "1bde8270286630c8",
    "shortest 3000": "043e3742293bd542",
    "greedy 60000 3 11": "4fdfa691c08c2417",
    "greedy 60000 3 12": "ca5630334e90cbd3",
    "greedy 60000 3 13": "28c36f0036ddfcf8",
    "greedy 60000 40 11": "41073b8797221364",
    "greedy 60000 40 12": "bc464de5b35e45c6",
    "greedy 60000 40 13": "8df9957d0d61b060",
    "shortest 60000": "586bf478f37d1360",
    "greedy 250000 3 11": "6b67cbffcc016be3",
    "greedy 250000 3 12": "d43b5589be846bd8",
    "greedy 250000 3 13": "b31cf87ffced67cc",
    "greedy 250000 40 11": "e890bafaeafbb86b",
    "greedy 250000 40 12": "41f839e21ea92dc6",
    "greedy 250000 40 13": "b33606e74d7fc424",
    "shortest 250000": "4e6f5bfc3fe1d510",
    "swizzle": "1e7cfe6c8a0af987",
}


def work():
    sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
    import nfl_txtr as tx
    from mod_editor.core import nfl2k5_equipment_lz as lz
    out, rng = {"default": str(tx_default(tx))}, random.Random(5)

    def summed(packed):
        return [hashlib.sha256(packed[0]).hexdigest()[:16], repr(packed[1])]        # the bytes and the comparisons a limit is set on

    for size in (3_000, 60_000, 250_000):
        for colours in (3, 40):
            data = bytes(rng.randrange(colours) for _ in range(size))
            for bits in (11, 12, 13):
                out[f"greedy {size} {colours} {bits}"] = summed(tx.compress_vc_lz(data, offset_bits=bits, max_candidate_comparisons=1 << 40))
        out[f"shortest {size}"] = hashlib.sha256(lz.compress_equipment_optimal(data, stream_tag=1, offset_bits=12, max_encoded_size=1 << 21,
                                                 max_candidate_comparisons=1 << 40, timeout=None)).hexdigest()
    picture = bytes(rng.randrange(256) for _ in range(256 * 256 * 4))
    out["swizzle"] = hashlib.sha256(tx.swizzle_2d(picture, 256, 256, 4)).hexdigest()
    return out


def tx_default(tx):
    """The width a count without a dtype has inside the packer's module."""
    import numpy as np
    space = {"np": np, "__name__": "probe"}
    build = getattr(__import__("builtins"), "__wi_build", None)
    text = "width = np.cumsum(np.ones(3, bool)).dtype"
    exec(build(text, "probe") if build else text, space)
    return space["width"]


class Int32Default(unittest.TestCase):
    def test_same_bytes_with_a_32_bit_default(self):
        import numpy
        if int(numpy.__version__.split(".")[0]) >= 2:
            self.skipTest("NumPy 2 counts in 64 bits on every system")
        def run(narrow):
            done = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "work", str(int(narrow))], capture_output=True, text=True,
                                  timeout=400, cwd=ROOT, env={**os.environ, "NFL2K5_DISABLE_NATIVE_LZ": "1"})
            self.assertEqual(done.returncode, 0, done.stderr[-3000:])
            return json.loads(done.stdout.splitlines()[-1])
        # against fixed sums: on Windows the usual run counts in 32 bits as well, and two wrong results could be equal
        for narrow in (False, True):
            found = run(narrow)
            width = found.pop("default")
            if narrow:
                self.assertEqual(width, "int32")
            with self.subTest(width=width):
                self.assertEqual({k: hashlib.sha256(json.dumps(v).encode()).hexdigest()[:16] for k, v in found.items()}, RIGHT)


if __name__ == "__main__":
    if sys.argv[1:2] == ["work"]:
        if sys.argv[2] == "1":
            sys.path.insert(0, str(HERE))
            import _int32_default
            _int32_default.install(str(ROOT))
        print(json.dumps(work()))
    else:
        unittest.main()
