"""Revision 1 of nfl2k5_accelerated_clock, as shipped from beta 65 through beta 81.1 (v0.10.1). Recognition only (hotfix 81.2):
nfl2k5_accelerated_clock reads an installed copy as "previous" and upgrades it in place. Do not regenerate."""

CODE = bytes.fromhex(
    "e8fcffffff9c833d00000000010f857f01000060833d00000000000f8570010000c7050000000001"
    "000000833db802e6000c0f8559010000a1b402e60083e80383f8010f87480100008b3dc402e60085"
    "ff0f8e3a0100008b1d9402e6008b358c02e60085db0f842601000085f60f841e010000f643180c0f"
    "85140100008b43103d000020420f87060100008b46103d00401c460f87f80000008b150400000083"
    "fa050f82e900000083fa190f87e000000083ec440f1104240f114c24100f115424200f115c24300f"
    "ae5c2440f30f2adaf30f1043100f2ec30f8698000000f30f5cc3f30f104e100f28d183ff01740583"
    "ff037514a1b002e6003d00401c467776f30f5815b002e600b878000000f30f2ac80f2ed17660f646"
    "180e7555833db402e60004754ca18002e60085c074488b400c85c074418b400c85c0743af74004c0"
    "014000752cf30f104e10f30f5cc80f57d2f30f5fca83ff02740583ff03760db878000000f30f2ad0"
    "f30f5fcaf30f114e10f30f115b100fae5424400f1004240f104c24100f105424200f105c243083c4"
    "44619dc39c833d00000000017514817c240415700b00750ac70500000000000000009d8b0d9402e6"
    "00e9fcffffff9c833d0000000001750ac70500000000010000009da1b002e600e9fcffffff9c833d"
    "0000000001750ac70500000000010000009d538b1d8402e600e9fcffffff"
)
RELOCATIONS = (
    (1, 2, 'native_restart', 0),
    (8, 1, 'options', 0),
    (22, 1, 'latch', 0),
    (35, 1, 'latch', 0),
    (155, 1, 'options', 0),
    (407, 1, 'options', 0),
    (426, 1, 'latch', 0),
    (449, 1, 'options', 0),
    (458, 1, 'latch', 0),
    (480, 1, 'options', 0),
    (489, 1, 'latch', 0),
    (442, 2, 'stop_tail', 0),
    (473, 2, 'period_tail', 0),
    (506, 2, 'no_huddle_tail', 0),
)
LABELS = {
    'code_end': 510,
    'complete': 0,
    'complete_flags': 402,
    'complete_regs': 401,
    'complete_simd': 374,
    'half_add': 244,
    'half_ready': 264,
    'no_huddle': 477,
    'no_huddle_original': 497,
    'period_original': 466,
    'period_reset': 446,
    'play_only': 369,
    'stop_clock': 404,
    'stop_original': 434,
    'store_clock': 364,
    'warning_floor': 351,
}
