.intel_syntax noprefix
.code32
.section .text
# Revision 6 (b81 W^X): all mutable runtime state for clinical, positions, stability and context
# lives on Page 2 (bank + 0x2000..0x2FFF), which carries zero executable code so QEMU/xemu TCG
# never triggers 4 KiB self-modifying-code invalidation on x87 stores or state updates.
.set POS_CLASS_COUNT, 14
.set STAB_CLASS_COUNT, 13
.set ONE, 0x3f800000

.balign 4
# clinical.S mutable state (ordinary_opps..commits stay immediately before private_rng)
.global season_year, season_week, club_a, club_b, game_key, sequence_no, gate_sample
.global ordinary_opps, special_opps, gate_hits, commits, private_rng
season_year: .long -1
season_week: .long -1
club_a: .long -1
club_b: .long -1
game_key: .long 0
sequence_no: .long 0
gate_sample: .long 0
ordinary_opps: .long 0
special_opps: .long 0
gate_hits: .long 0
commits: .long 0
private_rng: .zero 448

.balign 4
# positions.S mutable state
.global pos_year, pos_week, pos_club_a, pos_club_b, pos_key, pos_seq, pos_hash, pos_sample
.global pos_wide, pos_class, victim_side, victim_slot, accept_ptr, pos_plays
.global pos_hits, pos_commits, pos_effective
pos_year: .long -1
pos_week: .long -1
pos_club_a: .long -1
pos_club_b: .long -1
pos_key: .long 0
pos_seq: .long 0
pos_hash: .long 0
pos_sample: .long 0
pos_wide: .quad 0
pos_class: .long 0
victim_side: .long 0
victim_slot: .long 0
accept_ptr: .long 0
pos_plays: .long 0
pos_hits: .zero 4*POS_CLASS_COUNT
pos_commits: .zero 4*POS_CLASS_COUNT
pos_effective: .zero 4*POS_CLASS_COUNT

.balign 4
# stability.S mutable state (stab_count must immediately follow stab_sum: one loop clears both)
.global stab_factor, stab_sum, stab_count
stab_factor: .rept STAB_CLASS_COUNT
    .long ONE
    .endr
stab_sum: .zero 4*STAB_CLASS_COUNT
stab_count: .zero 4*STAB_CLASS_COUNT

.balign 4
# context.S mutable state
.global active
active: .byte 0
.balign 4
.section .note.GNU-stack,"",@progbits
