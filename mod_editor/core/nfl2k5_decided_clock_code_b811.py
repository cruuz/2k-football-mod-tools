"""Revision 2 of nfl2k5_decided_clock, as shipped from v0.9 through beta 81.1 (v0.10.1). Recognition only (hotfix 81.2):
nfl2k5_decided_clock reads an installed copy as "previous" and upgrades it in place. Do not regenerate."""

CODE = bytes.fromhex(
    "e814000000a1b402e600e9fcffffffe805000000e9fcffffff9c60833d183aa800030f85b1000000"
    "833d80ffe500080f84a4000000833dc402e600040f8597000000833db402e600040f858a000000a1"
    "b802e60083f812740583f80c757b8b358002e60081fe20fce500740f81fe60fce5007565bf20fce5"
    "00eb05bf60fce500393d8402e60075518b76088b7f0885f6744785ff74438b068b173dff00000077"
    "3881faff000000773029d03b05000000007c268b358c02e60085f6741cf646180c75168b461085c0"
    "740f3b05040000007707c7461000000000619dc3"
)
RELOCATIONS = (
    (173, 1, 'options', 0),
    (204, 1, 'options', 0),
    (11, 2, 'huddle_tail', 0),
    (21, 2, 'native_lineup', 0),
)
LABELS = {
    'dead': 94,
    'dead_ball': 15,
    'decide': 25,
    'done': 217,
    'home': 123,
    'huddle': 0,
    'teams': 128,
}
