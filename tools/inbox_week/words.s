# The words the game puts in the place of a [TOKEN] of an inbox topic or mail (0x35FF90, the cases of its jump table).
# In place of 0x360044..0x3601B6, the table 0x3601F4 leads here.  Every case but WEEK gives what the game of 2004 gave;
# they are written shorter, and in the room that leaves WEEK names the preseason and the Hall of Fame week.
#   python3 tools/inbox_week/build.py prints the two pieces for nfl2k5_b81_text_fit (GNU as and ld, 32 bit).
# ebx: where the next letter goes (0xCC1414 is the start of the text); edi, ebp, esi belong to the caller; [esp+0x10] is the value.
    .intel_syntax noprefix
    .text
own_name:       call 0x13ec80
                mov eax, [eax + 0x104]
                jmp words
own_city:       call 0x13ec80
                mov eax, [eax + 0x14c]
                mov eax, [eax]
                jmp words
own_other:      call 0x13ec80
                mov eax, [eax + 0x14c]
                mov eax, [eax + 4]
                jmp words
first_name:     mov eax, ds:[0xcc1abc]
                jmp name
first_city:     mov eax, ds:[0xcc1abc]
                jmp city
second_name:    mov eax, ds:[0xcc1ac0]
name:           mov eax, [eax + 0x104]
                jmp words
second_city:    mov eax, ds:[0xcc1ac0]
city:           mov eax, [eax + 0x138]
                jmp words
man_first:      mov eax, ds:[0xcc1a18]
                mov eax, [eax + 0x10]
                jmp words
man_last:       mov eax, ds:[0xcc1a18]
                mov eax, [eax + 0x14]
                jmp words
man_place:      mov ecx, ds:[0xcc1a18]
                movzx ecx, byte ptr [ecx + 0x35]
                call 0xe5fb0
                jmp words
# "Week [WEEK] Injury Report", "Week [WEEK] Power Rankings": the only two texts with it, "Week " stands in the buffer already.
# In the preseason (stage 7) the longer words go over it.  Row 0 is the Hall of Fame week when it holds one game: the row's
# first game counts, its second is the end mark (7); then the league's count is the row, otherwise the row and one.
week:           mov eax, ds:[0xe576b4]
                cmp dword ptr ds:[0xe576a4], 7
                jne plain
                lea ebx, [ebx - 10]
                mov edx, offset preseason
                cmp byte ptr ds:[0xe57c40], 7
                je count
                cmp byte ptr ds:[0xe57c48], 7
                jne count
                test eax, eax
                jne value
                mov eax, offset hall
                jmp words
plain:          mov edx, 0xeb684c
count:          inc eax
                jmp value
year:           call 0x247ac0
                jmp words
integer:        mov eax, ds:[0xcc1b3c]
                mov edx, 0xeb684c
                jmp value
plural:         mov eax, 0xeb6854
                cmp dword ptr ds:[0xcc1b3c], 1
                je words
                mov al, 0x58
                jmp words
unknown:        lea eax, [esp + 0x14]
                mov edx, 0xeb685c
                jmp value
preseason:      .string16 "Preseason Week %d"
hall:           .string16 "Hall of Fame Week"
# the end of all cases: these three lines lie at the end of the room, right before the game's own print at 0x3601B7
                .org 0x3601a9 - 0x360044, 0x90
words:          mov edx, 0xeb6844
value:          mov [esp + 0x10], eax
                lea eax, [esp + 0x10]
                push eax
