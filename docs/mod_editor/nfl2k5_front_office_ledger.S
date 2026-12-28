.intel_syntax noprefix
.code32
# b81 stream-franchise I12: the Transactions ledger keeps this league year's trades (review D5: per phase).
#
# The retail ledger at 0xE3F070 is a fixed 600-row ring (12-byte rows, cursor 0xE3F06C) that the writer 0x2BFDF0
# overwrites oldest-first. At beta 81's volume (IR moves, injuries, cuts, signings) it wraps in about six in-season
# weeks, so the Transactions screen lost the season's early trades. The ring and the save layout stay as they are.
#
# The writer's first instruction (0x2BFDF0, mov eax,[0xE3F06C]) jumps here. When the row the writer is about to
# overwrite (row c, the oldest) is a trade (kind 7) of the current league year, the rows c .. j-1 move up one row and
# row j, the oldest row that is not a trade, is the one that goes; the order of the ring is kept. The two SportsCenter
# window starts (0xE3F064, 0xE3F068) inside (c, j] move up with their rows. A ring of nothing but trades loses its
# oldest trade, as retail does.
#
# Only trades of the current KEEP PERIOD are kept: the preseason (stage 7, 0xE576A4) of a league year, or the rest of it
# (the regular season, stage 8, the playoffs after it and any other stage, until the league year 0xE576B8 changes or
# the next preseason starts).
# At the first write of a new period every trade in the ring is counted as old, and the next that many trade rows the
# cursor reaches are overwritten as retail (they are the oldest trades, reached first). Review D5: the CPU trade owner
# (nfl2k5_cpu_trades) reads the whole ring for its ledger limit (3 trade groups) and "just traded"; keeping a whole year
# made that a 3-per-YEAR cap (3 preseason trades shut a club out of the regular season). Now a trade kept past retail's
# 600 rows is always of the current preseason or regular season, so while it is kept every row retail's ring holds is of
# that phase too and the ledger count equals the phase's own count: the owner's 3-per-phase decisions are retail's. The
# preseason's trades leave the ring early in the regular season as retail; every regular-season trade (the deadline's
# included) stays for the rest of the league year. After a save is loaded (the cursor is not where this code left it)
# every trade the ring holds is kept until the next period. State (16 bytes, the owner's RW allocation, never the code
# page): +0 the period key last seen (year * 2, + 1 in the preseason), +4 the cursor after the last write, +8 old
# trades still to overwrite.
#
# The owner (nfl2k5_front_office_delegation) embeds the bytes, patches the data address (0x0BADDA7A) and appends
# "jmp 0x2BFDF5". Registers and flags are preserved for the writer.
.text
ledger:
 pushfd
 pushad
 mov ebx,0x0BADDA7A
 mov eax,dword ptr [0xE3F06C]
 mov edx,dword ptr [0xE576B8]
 add edx,edx
 cmp dword ptr [0xE576A4],7
 jne keyed
 inc edx
keyed:
 cmp eax,dword ptr [ebx+4]
 jne resync
 cmp edx,dword ptr [ebx]
 je tracked
 mov dword ptr [ebx],edx
 xor ecx,ecx
 mov esi,0xE3F070
count:
 mov edi,dword ptr [esi]
 and edi,0x1f
 cmp edi,7
 jne count_next
 inc ecx
count_next:
 add esi,12
 cmp esi,0xE40C90
 jb count
 mov dword ptr [ebx+8],ecx
 jmp tracked
resync:
 mov dword ptr [ebx],edx
 and dword ptr [ebx+8],0
tracked:
 cmp eax,600
 jae finish
 lea esi,[eax+eax*2]
 mov ecx,dword ptr [esi*4+0xE3F070]
 and ecx,0x1f
 cmp ecx,7
 jne advance
 cmp dword ptr [ebx+8],0
 je protect
 dec dword ptr [ebx+8]
 jmp advance
protect:
 mov edi,eax
 mov ecx,599
scan:
 inc edi
 cmp edi,600
 jb scan_row
 xor edi,edi
scan_row:
 lea edx,[edi+edi*2]
 mov edx,dword ptr [edx*4+0xE3F070]
 and edx,0x1f
 cmp edx,7
 jne found
 loop scan
 jmp advance
found:
 push edi
shift:
 mov edx,edi
 dec edi
 jns shift_copy
 mov edi,599
shift_copy:
 lea esi,[edi+edi*2]
 lea esi,[esi*4+0xE3F070]
 lea edx,[edx+edx*2]
 lea edx,[edx*4+0xE3F070]
 mov ecx,dword ptr [esi]
 mov dword ptr [edx],ecx
 mov ecx,dword ptr [esi+4]
 mov dword ptr [edx+4],ecx
 mov ecx,dword ptr [esi+8]
 mov dword ptr [edx+8],ecx
 cmp edi,eax
 jne shift
 pop edi
 sub edi,eax
 jns span
 add edi,600
span:
 mov esi,0xE3F064
window:
 mov edx,dword ptr [esi]
 cmp edx,600
 jae window_next
 sub edx,eax
 jns window_offset
 add edx,600
window_offset:
 jz window_next
 cmp edx,edi
 ja window_next
 mov edx,dword ptr [esi]
 inc edx
 cmp edx,600
 jb window_store
 xor edx,edx
window_store:
 mov dword ptr [esi],edx
window_next:
 add esi,4
 cmp esi,0xE3F06C
 jb window
advance:
 inc eax
 cmp eax,600
 jb advance_store
 xor eax,eax
advance_store:
 mov dword ptr [ebx+4],eax
finish:
 popad
 popfd
 mov eax,dword ptr [0xE3F06C]
