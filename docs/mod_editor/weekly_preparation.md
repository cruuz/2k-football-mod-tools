# Weekly preparation evidence

EXPERIMENTAL / UNWITNESSED. These are decoded facts from the pinned USA retail XBE, not a played witness. Reproduce with `python3 -m mod_editor.core.nfl2k5_weekly_prep audit default.xbe`. The audit validates the native code and table hashes before decoding.

Since hotfix 81.2 (revision 3) the plan's points are never stored on a roster record. The original game adds them on the desk and, after the next game, works them out again and takes them from every man on the club at that time, so a man who joined in between (back from injured reserve, signed, traded for) lost points he never got. Now they are on the records only while the game copies both rosters for a game or while a preparation screen measures them, and the records are put back from a copy. Saved plan states: 0 none, 1 started, 2 final with the points on the records (older discs, still taken off the old way), 3 final, 4 final with its practice injuries still to be dealt.

The activity table at `0x51D358` has 173 rows of 32 bytes: string key, category, subtype, float intensity, injury/body mask, attribute mask, behavior flags, injury flags. String keys are lookup identifiers, not guessed activity names. Categories dispatch through `0xACD728`.

## Attribute bit order

| Bit | Field | Player byte | Native getter | Native setter |
| --- | --- | --- | --- | --- |
| 0 | speed | +0x36 | 0x2a85b0 | 0x2a85c0 |
| 1 | agility | +0x37 | 0x2a85e0 | 0x2a85f0 |
| 2 | strength | +0x3C | 0x2a8750 | 0x2a8760 |
| 3 | jumping | +0x3D | 0x2a8780 | 0x2a8790 |
| 4 | catch | +0x44 | 0x2a88d0 | 0x2a88e0 |
| 5 | pass_accuracy | +0x42 | 0x2a8870 | 0x2a8880 |
| 6 | pass_arm_strength | +0x38 | 0x2a8610 | 0x2a8620 |
| 7 | kick_power | +0x3A | 0x2a86b0 | 0x2a86c0 |
| 8 | kick_accuracy | +0x4A | 0x2a89f0 | 0x2a8a00 |
| 9 | stamina | +0x39 | 0x2a8680 | 0x2a8690 |
| 10 | hold_onto_ball | +0x47 | 0x2a8960 | 0x2a8970 |
| 11 | durability | +0x3B | 0x2a8720 | 0x2a8730 |
| 12 | break_tackle | +0x41 | 0x2a8840 | 0x2a8850 |
| 13 | pass_read_coverage | +0x43 | 0x2a88a0 | 0x2a88b0 |
| 14 | run_route | +0x3F | 0x2a87e0 | 0x2a87f0 |
| 15 | run_blocking | +0x45 | 0x2a8900 | 0x2a8910 |
| 16 | pass_blocking | +0x46 | 0x2a8930 | 0x2a8940 |
| 17 | tackle | +0x40 | 0x2a8810 | 0x2a8820 |
| 18 | pass_rush | +0x48 | 0x2a8990 | 0x2a89a0 |
| 19 | run_coverage | +0x49 | 0x2a89c0 | 0x2a89d0 |
| 20 | coverage | +0x3E | 0x2a87b0 | 0x2a87c0 |
| 21 | composure | +0x4E | 0x2a8af0 | 0x2a8b00 |
| 22 | consistency | +0x50 | 0x2a8b50 | 0x2a8b60 |
| 23 | leadership | +0x4C | 0x2a8a90 | 0x2a8aa0 |
| 24 | power_run_style | +0x4D | 0x2a8ac0 | 0x2a8ad0 |
| 25 | scramble | +0x4F | 0x2a8b20 | 0x2a8b30 |
| 26 | kicking_style | +0x4B | 0x2a8a20 | 0x2a8a30 |
| 27 | aggressiveness | +0x51 | 0x2a8b80 | 0x2a8b90 |

The native prep getter/setter dispatch at `0xACD760` uses this order, which differs from the serialized rating byte order. All 28 channels, including style channels, pass through the native calculation.

## All activity rows

| ID | String key | Category | Subtype | Intensity | Attribute mask | Attribute fields | Body mask | Behavior | Injury |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0xfb043412 | blank | 36 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 1 | 0x93412dc2 | weights | 36 | 0.5 | 0x20400 | hold_onto_ball, tackle | 0x7e00 | 0x0 | 0x1ffe00 |
| 2 | 0x668fd6f0 | weights | 36 | 0.7 | 0x40 | pass_arm_strength | 0x2310 | 0x0 | 0x1ffe00 |
| 3 | 0x761fd7bd | weights | 36 | 0.8 | 0x18000 | run_blocking, pass_blocking | 0x390 | 0x0 | 0x1ffe00 |
| 4 | 0x4cbca381 | weights | 36 | 0.8 | 0x1089 | speed, jumping, kick_power, break_tackle | 0x30000 | 0x0 | 0x1ffe00 |
| 5 | 0x70d4977b | weights | 36 | 1 | 0x10b | speed, agility, jumping, kick_accuracy | 0x380000 | 0x0 | 0x1ffe00 |
| 6 | 0x21188edf | aerobic | 0 | 0.3 | 0x800 | durability | 0x1e0000 | 0x0 | 0x1ffe00 |
| 7 | 0xb23dc299 | aerobic | 0 | 0.3 | 0x800 | durability | 0x80700 | 0x0 | 0x1ffe00 |
| 8 | 0x15104c73 | aerobic | 0 | 0.4 | 0x0 | none | 0x1e0000 | 0x0 | 0x1ffe00 |
| 9 | 0x4d2c3272 | aerobic | 1 | 0.5 | 0x0 | none | 0x1e0000 | 0x0 | 0x1ffe00 |
| 10 | 0xef7e7ce1 | aerobic | 1 | 0.6 | 0x0 | none | 0xe0100 | 0x0 | 0x1ffe00 |
| 11 | 0x21b95e33 | aerobic | 1 | 0.7 | 0x0 | none | 0x1e0000 | 0x0 | 0x1ffe00 |
| 12 | 0x4c113d9 | aerobic | 2 | 0.8 | 0x2 | agility | 0xe0000 | 0x0 | 0x1ffe00 |
| 13 | 0xa63122af | aerobic | 2 | 0.9 | 0x4 | strength | 0x80700 | 0x0 | 0x1ffe00 |
| 14 | 0x22dc56ee | aerobic | 2 | 1 | 0x3 | speed, agility | 0x1e0000 | 0x0 | 0x1ffe00 |
| 15 | 0x2ac00b8f | alternative | 0 | 1 | 0x800 | durability | 0x0 | 0x0 | 0x1ffe00 |
| 16 | 0x74182ae2 | alternative | 0 | 1 | 0xa00000 | composure, leadership | 0x0 | 0x3 | 0x20 |
| 17 | 0x8c67ac42 | alternative | 0 | 1 | 0x800000 | leadership | 0x0 | 0x0 | 0x0 |
| 18 | 0xbac1f80c | alternative | 1 | 0.6 | 0x202 | agility, stamina | 0x0 | 0x80 | 0x1ffe00 |
| 19 | 0xf566e9a1 | alternative | 1 | 0.6 | 0x806 | agility, strength, durability | 0x0 | 0xa0 | 0x1ffe00 |
| 20 | 0x941e86ae | alternative | 1 | 0.6 | 0x800202 | agility, stamina, leadership | 0x0 | 0x3 | 0x1ffe20 |
| 21 | 0x6356894 | alternative | 2 | 0.3 | 0x800 | durability | 0x0 | 0x0 | 0x0 |
| 22 | 0xde7c9a84 | alternative | 2 | 0.5 | 0x800 | durability | 0x7fffe0 | 0x0 | 0x1fff80 |
| 23 | 0x734d73ba | alternative | 2 | 0.3 | 0x800a06 | agility, strength, stamina, durability, leadership | 0x0 | 0xa1 | 0x1ffe20 |
| 24 | 0x7f8e96c | alternative | 0 | 1 | 0x0 | none | 0x0 | 0x40 | 0x0 |
| 25 | 0x501b4b5a | alternative | 0 | 0.1 | 0x0 | none | 0x0 | 0x400 | 0x0 |
| 26 | 0x89f34c7e | alternative | 1 | 0.1 | 0x0 | none | 0x0 | 0x28 | 0x0 |
| 27 | 0xc3f9284c | alternative | 1 | 0.3 | 0x0 | none | 0x0 | 0x28 | 0x0 |
| 28 | 0x15ea5ebd | alternative | 2 | 1.5 | 0x0 | none | 0x0 | 0x28 | 0x0 |
| 29 | 0xba37ae2b | rehab | 0 | 1 | 0x0 | none | 0x7fffe0 | 0x0 | 0x1ffe00 |
| 30 | 0x6fda8c3e | rehab | 0 | 1 | 0x0 | none | 0x7fffe0 | 0x0 | 0x1e00000 |
| 31 | 0x611e3f2a | rehab | 1 | 1.8 | 0x0 | none | 0x7fffe0 | 0x0 | 0x3ffe00 |
| 32 | 0x1a5dd27c | rehab | 1 | 1.8 | 0x0 | none | 0x7fffe0 | 0x0 | 0x1e0fe00 |
| 33 | 0xc2cac2d0 | rehab | 2 | 2.5 | 0x0 | none | 0x7fffe0 | 0x0 | 0x1ffc000 |
| 34 | 0x455bafa1 | rehab | 2 | 2.5 | 0x0 | none | 0x7fffe0 | 0x0 | 0x3f80 |
| 35 | 0xc6ef58dd | position drill | 3 | 1 | 0x2020 | pass_accuracy, pass_read_coverage | 0x0 | 0x0 | 0x0 |
| 36 | 0xedc20b1e | position drill | 3 | 1 | 0x202000 | pass_read_coverage, composure | 0x0 | 0x0 | 0x0 |
| 37 | 0xf4d93a5f | position drill | 3 | 1 | 0x60 | pass_accuracy, pass_arm_strength | 0x0 | 0x0 | 0x0 |
| 38 | 0xbb98ac98 | position drill | 3 | 1 | 0x2000002 | agility, scramble | 0x0 | 0x0 | 0x0 |
| 39 | 0xa51b72dd | position drill | 8 | 1 | 0x8000 | run_blocking | 0x0 | 0x0 | 0x0 |
| 40 | 0x8e36211e | position drill | 8 | 1 | 0x10000 | pass_blocking | 0x0 | 0x0 | 0x0 |
| 41 | 0x972d105f | position drill | 8 | 1 | 0x4010 | catch, run_route | 0x0 | 0x0 | 0x0 |
| 42 | 0xd86c8698 | position drill | 8 | 1 | 0x1400 | hold_onto_ball, break_tackle | 0x0 | 0x0 | 0x0 |
| 43 | 0xc177b7d9 | position drill | 8 | 1 | 0x3 | speed, agility | 0x0 | 0x0 | 0x0 |
| 44 | 0xb09160ef | position drill | 9 | 1 | 0x8000 | run_blocking | 0x0 | 0x0 | 0x0 |
| 45 | 0x9bbc332c | position drill | 9 | 1 | 0x10000 | pass_blocking | 0x0 | 0x0 | 0x0 |
| 46 | 0x82a7026d | position drill | 9 | 1 | 0x4010 | catch, run_route | 0x0 | 0x0 | 0x0 |
| 47 | 0xcde694aa | position drill | 9 | 1 | 0x1400 | hold_onto_ball, break_tackle | 0x0 | 0x0 | 0x0 |
| 48 | 0xd4fda5eb | position drill | 9 | 1 | 0x3 | speed, agility | 0x0 | 0x0 | 0x0 |
| 49 | 0x95d41ab4 | position drill | 10 | 1 | 0x8000 | run_blocking | 0x0 | 0x0 | 0x0 |
| 50 | 0xbef94977 | position drill | 10 | 1 | 0x10000 | pass_blocking | 0x0 | 0x0 | 0x0 |
| 51 | 0xa7e27836 | position drill | 10 | 1 | 0x18002 | agility, run_blocking, pass_blocking | 0x0 | 0x0 | 0x0 |
| 52 | 0xe8a3eef1 | position drill | 10 | 1 | 0x8004 | strength, run_blocking | 0x0 | 0x0 | 0x0 |
| 53 | 0xf1b8dfb0 | position drill | 10 | 1 | 0x10000 | pass_blocking | 0x0 | 0x0 | 0x0 |
| 54 | 0x930a6601 | position drill | 11 | 1 | 0x8000 | run_blocking | 0x0 | 0x0 | 0x0 |
| 55 | 0xb82735c2 | position drill | 11 | 1 | 0x10000 | pass_blocking | 0x0 | 0x0 | 0x0 |
| 56 | 0xa13c0483 | position drill | 11 | 1 | 0x4010 | catch, run_route | 0x0 | 0x0 | 0x0 |
| 57 | 0xee7d9244 | position drill | 11 | 1 | 0x1400 | hold_onto_ball, break_tackle | 0x0 | 0x0 | 0x0 |
| 58 | 0xf766a305 | position drill | 11 | 1 | 0x3 | speed, agility | 0x0 | 0x0 | 0x0 |
| 59 | 0x35653c1 | position drill | 6 | 1 | 0x4000 | run_route | 0x0 | 0x0 | 0x0 |
| 60 | 0x287b0002 | position drill | 6 | 1 | 0x10 | catch | 0x0 | 0x0 | 0x0 |
| 61 | 0x31603143 | position drill | 6 | 1 | 0x4004 | strength, run_route | 0x0 | 0x0 | 0x0 |
| 62 | 0x7e21a784 | position drill | 6 | 1 | 0x1400 | hold_onto_ball, break_tackle | 0x0 | 0x0 | 0x0 |
| 63 | 0x673a96c5 | position drill | 6 | 1 | 0x8000 | run_blocking | 0x0 | 0x0 | 0x0 |
| 64 | 0xc8be06e2 | position drill | 12 | 1 | 0x40002 | agility, pass_rush | 0x0 | 0x0 | 0x0 |
| 65 | 0xe3935521 | position drill | 12 | 1 | 0xc0000 | pass_rush, run_coverage | 0x0 | 0x0 | 0x0 |
| 66 | 0xfa886460 | position drill | 12 | 1 | 0xa0000 | tackle, run_coverage | 0x0 | 0x0 | 0x0 |
| 67 | 0xb5c9f2a7 | position drill | 12 | 1 | 0x40000 | pass_rush | 0x0 | 0x0 | 0x0 |
| 68 | 0xacd2c3e6 | position drill | 12 | 1 | 0x1c0000 | pass_rush, run_coverage, coverage | 0x0 | 0x0 | 0x0 |
| 69 | 0x21517c27 | position drill | 13 | 1 | 0xc0000 | pass_rush, run_coverage | 0x0 | 0x0 | 0x0 |
| 70 | 0xa7c2fe4 | position drill | 13 | 1 | 0x20000 | tackle | 0x0 | 0x0 | 0x0 |
| 71 | 0x13671ea5 | position drill | 13 | 1 | 0xa0000 | tackle, run_coverage | 0x0 | 0x0 | 0x0 |
| 72 | 0x5c268862 | position drill | 13 | 1 | 0x40000 | pass_rush | 0x0 | 0x0 | 0x0 |
| 73 | 0x453db923 | position drill | 13 | 1 | 0x100000 | coverage | 0x0 | 0x0 | 0x0 |
| 74 | 0x6e10eae0 | position drill | 13 | 1 | 0x100010 | catch, coverage | 0x0 | 0x0 | 0x0 |
| 75 | 0xf8716e8b | position drill | 7 | 1 | 0x100002 | agility, coverage | 0x0 | 0x0 | 0x0 |
| 76 | 0xd35c3d48 | position drill | 7 | 1 | 0x100000 | coverage | 0x0 | 0x0 | 0x0 |
| 77 | 0xca470c09 | position drill | 7 | 1 | 0x100004 | strength, coverage | 0x0 | 0x0 | 0x0 |
| 78 | 0x85069ace | position drill | 7 | 1 | 0x20000 | tackle | 0x0 | 0x0 | 0x0 |
| 79 | 0x9c1dab8f | position drill | 7 | 1 | 0x100010 | catch, coverage | 0x0 | 0x0 | 0x0 |
| 80 | 0xb730f84c | position drill | 7 | 1 | 0xa0000 | tackle, run_coverage | 0x0 | 0x0 | 0x0 |
| 81 | 0xae2bc90d | position drill | 7 | 1 | 0x40000 | pass_rush | 0x0 | 0x0 | 0x0 |
| 82 | 0x52e9b944 | position drill | 4 | 1 | 0x4000100 | kick_accuracy, kicking_style | 0x0 | 0x0 | 0x0 |
| 83 | 0x79c4ea87 | position drill | 4 | 1 | 0x4200100 | kick_accuracy, composure, kicking_style | 0x0 | 0x0 | 0x0 |
| 84 | 0x60dfdbc6 | position drill | 4 | 1 | 0x4000080 | kick_power, kicking_style | 0x0 | 0x0 | 0x0 |
| 85 | 0x2f9e4d01 | position drill | 4 | 1 | 0x20000 | tackle | 0x0 | 0x0 | 0x0 |
| 86 | 0x3bf84b1c | position drill | 5 | 1 | 0x4000100 | kick_accuracy, kicking_style | 0x0 | 0x0 | 0x0 |
| 87 | 0x10d518df | position drill | 5 | 0.7 | 0x4200180 | kick_power, kick_accuracy, composure, kicking_style | 0x0 | 0x0 | 0x0 |
| 88 | 0x9ce299e | position drill | 5 | 1 | 0x4000080 | kick_power, kicking_style | 0x0 | 0x0 | 0x0 |
| 89 | 0x468fbf59 | position drill | 5 | 1 | 0x20000 | tackle | 0x0 | 0x0 | 0x0 |
| 90 | 0x99c0081a | seven on seven | 36 | 0.3 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 91 | 0x83ed8144 | seven on seven | 36 | 0.5 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 92 | 0xb9de1fc0 | seven on seven | 36 | 1 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 93 | 0x9bd00908 | full drill | 15 | 0.3 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 94 | 0x81fd8056 | full drill | 15 | 0.5 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 95 | 0xbbce1ed2 | full drill | 15 | 1 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 96 | 0x70e7b20b | full drill | 16 | 0.3 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 97 | 0x6aca3b55 | full drill | 16 | 0.5 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 98 | 0x50f9a5d1 | full drill | 16 | 1 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 99 | 0x9f25d935 | full drill | 17 | 0.3 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 100 | 0x8508506b | full drill | 17 | 0.5 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 101 | 0xbf3bceef | full drill | 17 | 1 | 0x400000 | consistency | 0x0 | 0x0 | 0x0 |
| 102 | 0x9cbbb408 | day off | 36 | 0.5 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 103 | 0xeb990e3d | day off | 36 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 104 | 0x941b60b2 | coaching | 18 | 1 | 0x1a000 | pass_read_coverage, run_blocking, pass_blocking | 0x0 | 0x0 | 0x0 |
| 105 | 0x5ca9fc9c | coaching | 18 | 1 | 0x6020 | pass_accuracy, pass_read_coverage, run_route | 0x0 | 0x0 | 0x0 |
| 106 | 0xcf38c83a | coaching | 18 | 1 | 0x12000 | pass_read_coverage, pass_blocking | 0x0 | 0x0 | 0x0 |
| 107 | 0x8bc36dbb | coaching | 18 | 1 | 0x9000 | break_tackle, run_blocking | 0x0 | 0x0 | 0x0 |
| 108 | 0x128f121c | coaching | 19 | 0.6 | 0x1a000 | pass_read_coverage, run_blocking, pass_blocking | 0x0 | 0x0 | 0x0 |
| 109 | 0xda3d8e32 | coaching | 19 | 0.6 | 0x6020 | pass_accuracy, pass_read_coverage, run_route | 0x0 | 0x0 | 0x0 |
| 110 | 0x49acba94 | coaching | 19 | 0.6 | 0x12000 | pass_read_coverage, pass_blocking | 0x0 | 0x0 | 0x0 |
| 111 | 0xd571f15 | coaching | 19 | 0.6 | 0x9000 | break_tackle, run_blocking | 0x0 | 0x0 | 0x0 |
| 112 | 0xd9d3c1b9 | coaching | 20 | 0.4 | 0x1a000 | pass_read_coverage, run_blocking, pass_blocking | 0x0 | 0x0 | 0x0 |
| 113 | 0x11615d97 | coaching | 20 | 0.4 | 0x6020 | pass_accuracy, pass_read_coverage, run_route | 0x0 | 0x0 | 0x0 |
| 114 | 0x82f06931 | coaching | 20 | 0.4 | 0x12000 | pass_read_coverage, pass_blocking | 0x0 | 0x0 | 0x0 |
| 115 | 0xc60bccb0 | coaching | 20 | 0.4 | 0x9000 | break_tackle, run_blocking | 0x0 | 0x0 | 0x0 |
| 116 | 0xc9717ce4 | coaching | 21 | 1 | 0x100000 | coverage | 0x0 | 0x0 | 0x0 |
| 117 | 0xddec3535 | coaching | 21 | 1 | 0x20000 | tackle | 0x0 | 0x0 | 0x0 |
| 118 | 0x9252d46c | coaching | 21 | 1 | 0x80000 | run_coverage | 0x0 | 0x0 | 0x0 |
| 119 | 0x243cdeae | coaching | 21 | 1 | 0x40000 | pass_rush | 0x0 | 0x0 | 0x0 |
| 120 | 0x4fe50e4a | coaching | 22 | 0.6 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 121 | 0x5b78479b | coaching | 22 | 0.6 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 122 | 0x14c6a6c2 | coaching | 22 | 0.6 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 123 | 0xa2a8ac00 | coaching | 22 | 0.6 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 124 | 0x84b9ddef | coaching | 23 | 0.4 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 125 | 0x9024943e | coaching | 23 | 0.4 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 126 | 0xdf9a7567 | coaching | 23 | 0.4 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 127 | 0x69f47fa5 | coaching | 23 | 0.4 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 128 | 0x5e06e7c3 | film | 24 | 1 | 0x418000 | run_blocking, pass_blocking, consistency | 0x0 | 0x0 | 0x0 |
| 129 | 0x96b47bed | film | 24 | 1 | 0x406000 | pass_read_coverage, run_route, consistency | 0x0 | 0x0 | 0x0 |
| 130 | 0x5254f4b | film | 24 | 1 | 0x618020 | pass_accuracy, run_blocking, pass_blocking, composure, consistency | 0x0 | 0x0 | 0x0 |
| 131 | 0x41deeaca | film | 24 | 1 | 0x406000 | pass_read_coverage, run_route, consistency | 0x0 | 0x0 | 0x0 |
| 132 | 0xb863f4d8 | film | 25 | 1 | 0x500000 | coverage, consistency | 0x0 | 0x0 | 0x0 |
| 133 | 0xb710d12 | film | 25 | 1 | 0x440000 | pass_rush, consistency | 0x0 | 0x0 | 0x0 |
| 134 | 0xa178c599 | film | 25 | 1 | 0x480000 | run_coverage, consistency | 0x0 | 0x0 | 0x0 |
| 135 | 0xd98cb54a | film | 25 | 1 | 0x580000 | run_coverage, coverage, consistency | 0x0 | 0x0 | 0x0 |
| 136 | 0x4de98079 | conference | 26 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 137 | 0x7fdfe2fb | conference | 26 | 0.5 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 138 | 0x309e743c | conference | 26 | 0.3 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 139 | 0x2985457d | conference | 26 | 0.1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 140 | 0x2a816be | conference | 26 | -0.3 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 141 | 0x1bb327ff | conference | 26 | -0.5 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 142 | 0x85300a71 | conference | 26 | -1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 143 | 0x734e18e5 | conference | 27 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 144 | 0x76cd9c73 | conference | 27 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 145 | 0xc28b8030 | conference | 28 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 146 | 0xc70804a6 | conference | 28 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 147 | 0x1dab94f7 | conference | 29 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 148 | 0x18281061 | conference | 29 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 149 | 0x688dfada | conference | 30 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 150 | 0xa5d7f444 | conference | 30 | 0.3 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 151 | 0xdd238497 | conference | 30 | 0.6 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 152 | 0x6d0e7e4c | conference | 30 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 153 | 0xf6c6052 | meeting | 31 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 154 | 0x3d5a02d0 | meeting | 31 | 0.5 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 155 | 0x721b9417 | meeting | 31 | 0.3 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 156 | 0x6b00a556 | meeting | 31 | 0.1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 157 | 0x402df695 | meeting | 31 | -0.1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 158 | 0x5936c7d4 | meeting | 31 | -0.5 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 159 | 0xc7b5ea5a | meeting | 31 | -1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 160 | 0x2d476940 | meeting | 32 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 161 | 0x28c4edd6 | meeting | 32 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 162 | 0x2ad6ebf5 | meeting | 33 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 163 | 0x2f556f63 | meeting | 33 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 164 | 0xdba63755 | meeting | 34 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 165 | 0xde25b3c3 | meeting | 34 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 166 | 0xec85ac16 | meeting | 35 | 1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 167 | 0xc7a8ffd5 | meeting | 35 | 0.7 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 168 | 0xdeb3ce94 | meeting | 35 | 0.3 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 169 | 0x88e96912 | meeting | 35 | -0.2 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 170 | 0xa3c43ad1 | meeting | 35 | 0 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 171 | 0xbadf0b90 | meeting | 35 | -1 | 0x0 | none | 0x0 | 0x0 | 0x0 |
| 172 | 0x3d47175f | meeting | 35 | -0.7 | 0x0 | none | 0x0 | 0x0 | 0x0 |

## Interpretation limits

Table masks are inputs to category routines, not the complete resulting credit. The common drill routine `0x2A9AB0` also uses the position mask for full and seven-on-seven drills, native random draws, fatigue, morale and current ratings. Initial losses, rounding and the native positive caps (+5 for position attributes, +3 otherwise) explain why equal booked hours do not promise identical changes for different players. Getters and setters retain retail clamps.

TE position 9 passes subtype 11 and its five activity rows (54..58) have the same intensity, masks and flags as HB (39..43) and FB (44..48). DB subtype 7 tests only position 4 in retail and drops FS 5 and SS 6. The patch admits all three. No TE-specific cause is asserted.
