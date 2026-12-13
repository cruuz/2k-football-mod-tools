.intel_syntax noprefix
.code32
# b81 stream-franchise I07 (FIX-FIRST): two locked players never released.
#
# The depth-lock owner's weekly sort (docs/mod_editor/nfl2k5_depth_locks.S, sort_settle) frees a rank-locked
# starter only when an UNLOCKED teammate is 3+ points better. The 2026 roster refresh locks every club player, so
# when the better man was locked too (a locked backup who improved, a locked incumbent behind a declining starter)
# the worse locked starter kept rank row 0 for good: D+ Gordon over B+ Achane, D Herman over B+ Larson. The sort's
# in-place span has 3 spare bytes, and a rule that knows the starter's rating does not fit there.
#
# The weekly auto-depth's first instruction (0x2BDCF0, sub esp,0x24; push esi; xor esi,esi) jumps here. For every
# club the game's own user-club test (0x13EC30, the call the auto-depth loop itself makes) says a computer runs, each
# position's rank-locked player charted at rank row 0 is compared with every rank-locked teammate charted below
# him (native rating 0x246D80, edx = 1, 0..1). When a teammate is 0.03 (3 overall points, the retail constant at
# 0x4F0F48, the sort's own margin) or more better, both lose their rank and side locks (bits 0..1 of +0x52;
# returner bits 2..4 stay), and the sort that follows seats them by rating. Everything else is untouched: a locked
# man with no locked rival, unlocked players, and a club a person runs while his Auto Update Depth Chart setting is
# off (his own depth chart choices). A club a person runs WITH Auto Update on ([0xE60140] != 0, the setting retail's
# weekly pass itself reads at 0x2BDD24 before sorting a user's club) gets the pass too: the streamed user's own Dolphins, 2027
# Week 1 and again after the 2028 preseason (review D4). Scratch lives on the stack (17 starters' records and
# ratings); no data is written into code pages.
#
# The owner (nfl2k5_front_office_delegation) embeds the bytes and appends "jmp 0x2BDCF6". Position independent
# (the game routines are called through EAX, which none of them takes as an argument).
.text
depth:
 pushfd
 pushad
 sub esp,0x88
 mov eax,0xc4be0
 call eax
 mov ebp,eax
 xor ebx,ebx
club:
 cmp ebx,ebp
 jge finish
 cmp ebx,32
 jae finish
 mov ecx,ebx
 mov eax,0xc4c50
 call eax
 mov edi,eax
 mov ecx,eax
 mov eax,0x13ec30
 call eax
 test eax,eax
 jz computer_club
 cmp dword ptr [0xe60140],0
 je next_club
computer_club:
 # [esp+4*p] the locked rank-0 player of position p (0: none), [esp+0x44+4*p] his rating
 xor eax,eax
 mov ecx,34
zero:
 mov dword ptr [esp+ecx*4-4],eax
 loop zero
 xor esi,esi
starters:
 movzx eax,byte ptr [edi+0x11c]
 cmp esi,eax
 jae rivals_start
 mov ecx,dword ptr [edi+esi*4]
 test ecx,ecx
 jz starters_next
 test byte ptr [ecx+0x52],1
 jz starters_next
 test byte ptr [ecx+0x29],0x1c
 jnz starters_next
 movzx eax,byte ptr [ecx+0x35]
 cmp eax,16
 ja starters_next
 mov dword ptr [esp+eax*4],ecx
 push eax
 push 1
 pop edx
 mov eax,0x246d80
 call eax
 pop eax
 fstp dword ptr [esp+eax*4+0x44]
starters_next:
 inc esi
 jmp starters
rivals_start:
 xor esi,esi
rivals:
 movzx eax,byte ptr [edi+0x11c]
 cmp esi,eax
 jae next_club
 mov ecx,dword ptr [edi+esi*4]
 test ecx,ecx
 jz rivals_next
 test byte ptr [ecx+0x52],1
 jz rivals_next
 test byte ptr [ecx+0x29],0x1c
 jz rivals_next
 movzx eax,byte ptr [ecx+0x35]
 cmp eax,16
 ja rivals_next
 cmp dword ptr [esp+eax*4],0
 je rivals_next
 push eax
 push ecx
 push 1
 pop edx
 mov eax,0x246d80
 call eax
 pop ecx
 pop eax
 fld dword ptr [esp+eax*4+0x44]
 fadd dword ptr [0x4f0f48]
 fcomp st(1)
 fnstsw ax
 fstp st(0)
 sahf
 ja rivals_next
 movzx eax,byte ptr [ecx+0x35]
 and byte ptr [ecx+0x52],0xfc
 mov edx,dword ptr [esp+eax*4]
 and byte ptr [edx+0x52],0xfc
rivals_next:
 inc esi
 jmp rivals
next_club:
 inc ebx
 jmp club
finish:
 add esp,0x88
 popad
 popfd
 sub esp,0x24
 push esi
 xor esi,esi
