# What the ESPN pop-ups say: the text sources, the rule for state-bound layers and the narrowing of long lines (beta 81).
# It lies in the retail function that drew a question's rows (0x1BDDA0 to 0x1BE1EF), which no scene asks for any more.
# Build: python3 tools/espn_popups/build.py   (writes the bytes into mod_editor/core/nfl2k5_espn_cards.py)
.intel_syntax noprefix
.code32
.set BASE, 0x1BDDA0
.set DRIVE, 0x118203                     # " Drive", behind the penalty question (nfl2k5_espn_cards.DRIVE)
.macro rel32 op, target
 .byte \op
 .long \target - (BASE + . - start + 4)
.endm
start:
 ret 0x14                                # the old function's own call: nothing is drawn

# --- one text: ECX the pop-up, EDX  op | row << 8 | column << 16,  [ESP+4] the buffer, [ESP+8] its size in letters ---
# EBX is the pop-up's table: its kind at -8 (1 table, 2 question, 3 sentence), cells a group at -4, groups at 0, the first cell's words at 12.
.set P, -0x230                           # from the table back to the pop-up
source:
 push ebp
 mov ebp, esp
 push ebx
 push esi
 push edi
 push edx                                # op [ebp-16], row [ebp-15], column or offset [ebp-14]
 push ecx                                # the pop-up [ebp-20]
 lea ebx, [ecx-P]
 mov edi, [ebp+8]
 mov eax, [ebp+12]
 lea eax, [edi+eax*2-14]
 mov [ebp+12], eax                       # room for one gap and the end
 mov esi, [ebx-8]
 movzx eax, dl
 movzx ecx, dh
 push offset BASE + done - start         # every op below returns to it
 jmp dword ptr [eax*4+BASE+ops-start]
ops:
 .long BASE+head-start, BASE+sentence-start, BASE+numbers-start, BASE+value-start, BASE+value-start, BASE+value-start
 .long BASE+plain-start, BASE+asked-start, BASE+choice-start, BASE+club-start
done:
 xor eax, eax
 stosw
 lea esp, [ebp-12]
 pop edi
 pop esi
 pop ebx
 pop ebp
 ret 8

# A table: groups of +0x22C cells, one group a number: its heading, then the number of every player.  +0x230 says how many groups.
value:                                   # number [ebp-14] (3), its heading (4), or a time alone (5): the strip needs no heading for it
 dec esi
 jz number
 inc esi                                 # a question: what answer [ebp-14] means (3 chosen, 4 not), see choice
 and al, 1
 xchg al, [ebp-14]
 xchg ecx, eax
choice:                                  # an answer ECX, [ebp-14] = 1 chosen, 0 not.  The coin toss says what an answer means in a text of its own
 cmp esi, 2
 jne 9f
 cmp ecx, [ebx]
 jge 9f
 cmp ecx, [ebx-4]
 sete al
 cmp al, byte ptr [ebp-14]
 jne 9f
 imul ecx, ecx, 0x228
 lea edx, [ebx+ecx+8]
 mov esi, [ebx+ecx+0x228]
 cmp byte ptr [ebp-16], 8
 jne explained
 test bl, bl                             # the coin toss's table, not the penalty's (nfl2k5_espn_cards._texts)
 jns part                                # a penalty's answer: everything in one line
 push 1
 pop esi
 jmp part
explained:
 test bl, bl
 jns 9f
 dec esi
next:
 add edx, 0x88
part:
 dec esi
 js 9f
 call gap
 push edx
 call copy
 pop edx
 jmp next
9:
 ret

number:
 call first
 movzx ecx, byte ptr [ebp-14]
 add ecx, esi
 cmp ecx, [ebx]
 jge 9f
 add esi, 3
 cmp esi, [ebx]
 jl 9f                                   # more than three stand together, see numbers
 cmp byte ptr [ebx+0x48+P], 3
 jne plain_value
 push eax
 xor eax, eax
 call place
 pop eax
 cmp dword ptr [edx], 0x00690054         # "Time", not "Times"
 jne 1f
 cmp word ptr [edx+8], 0
1:
 sete dl
 cmp al, 5
 sete dh
 cmp dl, dh
 jne 9f
plain_value:
 and eax, 1                              # the number (3, 5) or its heading (4)
 push eax
 call put
 pop eax
 xor eax, 1
 je 9f
 call place
 cmp dword ptr [edx], 0x31               # the number is "1"
 jne 9f
 cmp edi, [ebp+8]
 je 9f
one:                                     # "1 Play", "1 Tackle"; "Catches", "Penalties", "For Loss" stay as they are
 cmp byte ptr [edi-2], 0x73
 jne 9f
 mov eax, [edi-6]
 and al, 0xFE                            # i or h, then e
 cmp eax, 0x00650068
 je 9f
 shr eax, 16
 cmp al, 0x73
 je 9f
 dec edi
 dec edi
9:
 ret

first:                                   # ESI: 1 when the first group is the players' names (it has no heading), else 0
 xor esi, esi
 cmp [ebx+12], si
 jne 9f
 inc esi
9:
 ret

numbers:                                 # the first three numbers of player ECX, after the column that names him
 dec esi
 jnz enough
 cmp ecx, [ebx-4]
 jge enough
 call first
 mov ecx, esi
 add esi, 3
 cmp byte ptr [ebx+0x48+P], 3
 ja two
 cmp esi, [ebx]                          # one player and the strip have places for three, see value: more of them stand here, in one line
 jl to_the_end
enough:
 ret
two:
 cmp esi, [ebx]
 jle compose
to_the_end:
 mov esi, [ebx]
compose:                                 # numbers ECX to ESI - 1 of player [ebp-15], every one with its heading
 cmp ecx, esi
 jge enough
 cmp edi, [ebp+12]
 jae enough
 call gap
 push edi
 movzx eax, byte ptr [ebp-15]
 call put
 push 0x20
 pop eax
 stosw
 xor eax, eax
 call put
 pop edx
 cmp dword ptr [edx], 0x00200031         # "1 TD", not "1 TDs"
 jne many
 call one
many:
 inc ecx
 jmp compose

head:                                    # "Buccaneers Drive", "Season Redzone TDs", or the title
 mov ecx, [ebp-20]
 lea edx, [ecx+0x4c]
 cmp dword ptr [edx], 0x00720044         # "Dr"
 jne season
 call nickname
 mov edx, DRIVE
 jmp copy
season:                                  # the strip's numbers can be the season's: the original said so in a line of its own
 dec esi
 jne copy                                # a sentence says it itself
 cmp byte ptr [ecx+0x48], 3
 jne copy
 cmp dword ptr [ecx+0xf18], 1
 jne copy
 mov ecx, edx
1:
 mov eax, [ecx]
 inc ecx
 inc ecx
 cmp eax, 0x00610047                     # "Ga": "Passing Per Game" needs no season
 je copy
 test ax, ax
 jne 1b
 push edx
 mov edx, 0xE85AA4                       # the game's own word
 call copy
 push 0x20
 pop eax
 stosw
 pop edx
 jmp copy

sentence:
 cmp esi, 3
 mov edx, ebx
 je copy
 ret
asked:                                   # words of the pop-up when it asks
 cmp esi, 2
 je field
 ret
plain:                                   # words of the pop-up, unless it asks
 cmp esi, 2
 je back
field:
 movzx edx, word ptr [ebp-14]
 add edx, [ebp-20]
 jmp copy

place:                                   # EDX the cell of player EAX, 0 the heading, in number ECX
 mov edx, ecx
 imul edx, [ebx-4]
 add eax, edx
 imul eax, eax, 0x88
 lea edx, [ebx+eax+12]
 ret
put:                                     # what stands there
 call place
 cmp dword ptr [edx-8], 0
 je copy
 mov edx, [edx]
copy:                                    # EDX words
 mov ax, [edx]
 test ax, ax
 je back
 cmp edi, [ebp+12]
 jae back
 stosw
 inc edx
 inc edx
 jmp copy

gap:
 cmp edi, [ebp+8]
 je back
 mov eax, 0x00200020
 stosd
 stosw
back:
 ret

club:
 mov eax, 0x1C05A0
 call name
 push 0x20
 pop eax
 stosw
nickname:
 mov eax, 0x1C0550
name:
 xor edx, edx
 push 0x40
 push edi
 mov ecx, [ebp-20]
 call eax
end:
 cmp word ptr [edi], 0
 je back
 inc edi
 inc edi
 jmp end

# --- a layer named "best" + two letters: @ + a mask of the states it belongs to, and the answer (9 any) ---
# states: 0 penalty, 1 coin toss, 2 a penalty's question, 3 the coin toss's question.  ECX the pop-up, [ESP+4] the material
# the letter P: the mark, that is the club's, or the league's shield on a message of the booth (kind 3)
layer:
 mov eax, [esp+4]
 mov eax, [eax]
 mov edx, [eax+10]
 cmp dl, 0x40
 jb 9f
 cmp dl, 0x50
 .byte 0x0f                              # je: the mark, in the bytes the sentence's plate leaves (nfl2k5_espn_cards.MARK_AT)
 rel32 0x84, 0x1BD8EA
 xor eax, eax
 cmp dword ptr [ecx+0x228], 2
 sete al
 add eax, eax
 cmp dword ptr [ecx+0xf18], 2
 jne penalty
 inc eax
penalty:
 bt edx, eax
 mov al, 1
 jnc set
 shr edx, 16
 cmp edx, 0x39
 je show
 sub edx, 0x30
 cmp edx, [ecx+0x22c]
 jne set
show:
 xor eax, eax
set:
 mov ecx, [esp+4]
 and dword ptr [ecx+8], -2
 or [ecx+8], eax
 push 1
 pop eax
 ret 4
9:                                       # the module adds the jump to the older rule for the halftime table
