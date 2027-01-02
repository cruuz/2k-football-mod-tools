/* MyNFL captains: the five places the game comes in.  Every register the game still needs is kept. */
.intel_syntax noprefix
.code32
.text
/* 0x2B85B9 (call, nop), retail: mov eax,[esp+0x24]; test eax,eax.  The popup's rows are complete; add ours. */
.global captain_row_site
captain_row_site:
 lea ecx,[esp+4]
 mov edx,ebx
 call captain_row
 test eax,eax
 ret
/* 0x2B85F0, retail: call 0x14E440 (ret 0x18), the popup itself.  Rows 0 to 10 are the game's own, 11 to 13 ours. */
.global captain_pick_site
captain_pick_site:
 .rept 6
 push DWORD PTR [esp+0x18]
 .endr
 call 0x14e440
 lea ecx,[eax-11]
 cmp ecx,2
 ja 1f
 push eax
 lea ecx,[esp+0x20]
 mov edx,ebx
 call captain_pick
 or eax,-1
1:
 ret 0x18
/* 0x2BD260 (jmp, nop): the jersey routine every signing, trade and draft pick runs before the club's list grows */
.global captain_join_site
captain_join_site:
 push ecx
 push edx
 call captain_join
 pop edx
 pop ecx
 jmp jersey_next
/* retail 0x2BD260 to 0x2BD265 for a disc without the modern jersey numbers */
.global jersey_retail
jersey_retail:
 mov eax,DWORD PTR [esp+4]
 test eax,eax
 jmp 0x2bd266
/* 0x247CFD, retail: jmp 0x247B20 with ecx = 1, the last step of the rollover */
.global captain_rollover_site
captain_rollover_site:
 pushad
 call captain_rollover
 popad
 jmp 0x247b20
/* 0x2BF8B0, retail: mov eax,[0xB72918].  The preseason step calls this routine (the next draft class) once, after the
 * last cuts, right before the regular season; nothing else calls it. */
.global captain_season_site
captain_season_site:
 pushad
 call captain_season
 popad
 mov eax,DWORD PTR ds:0xb72918
 jmp 0x2bf8b5

.section .note.GNU-stack,"",@progbits
