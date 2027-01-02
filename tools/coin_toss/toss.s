# The coin toss of beta 81.2: what the winner gets is said in words, and a deferral is one answer.  Written inside the 2004 game's own toss code (0x25E1C0 to 0x25E9AF), whose six
# answers were six copies of one routine; no new space, the same in every edition.
# Build: python3 tools/coin_toss/build.py   (writes the bytes into mod_editor/core/nfl2k5_coin_toss_code.py)
#
# The rule stands in the game's own words: [KICKER] is the team that kicks off the game, and 0x158620 kicks off the second
# half with the other one.  Nothing here or in nfl2k5_coin_defer changes that word afterwards.
.intel_syntax noprefix
.code32
.set HOME, 0xE5FC20                     # a team's record: its first word is the other team's
.set HOME_CLUB, 0xB30864
.set AWAY_CLUB, 0xB30A58
.set MODE, 0xE5FF80                     # 8: a moment; its club names end in a year
.set SITUATION, 0xE6014C
.set POSSESSION, 0xE60280               # before a kickoff: who kicks; the next word: who receives
.set PERIOD, 0xE602C4                   # 0 before the opening kickoff, 5 and more in overtime
.set KICKER, 0xE602F0                   # who kicks off the game (or an overtime)
.set FLAGS, 0xE602FC                    # cleared with every game; its highest bit is free: the winner deferred
.set WINNER, 0xB72684
.set MENU, 0xC38490
.set FACE, 0xC39188                     # the face called, 1 heads
.set KICKS, 0xC39190                    # 1 when the winner kicks off: a question of the booth's director
.set LINE, 0xC39194
.set COIN_TOSS, 0xE8B43C                # "Coin Toss"
.set OVERTIME_RULE, 0xA130F             # 0xA1 here: 2004's sudden death
.set HUMAN, 0x25DFC0                    # EAX: does somebody steer side EDI (1 home, 2 away)
.set NOTICE, 0x25DFE0                   # club, title, line, what follows; EDI the second line
.set EVENT, 0x67DF0
.set ANSWERED, 0xB82B0
.set SIDE_CHOSEN, 0xB82F0
.set TOSS_OVER, 0xB8200
.set COPY, 0x30AE0
.set FORMAT, 0x4A400
.set SHORT_NAME, 0x20C620
.set ADD_CELL, 0x1BE240
.set SHOW, 0x8ACF0

# ---------------------------------------------------------------------------------------------------- 0x25E1C0
.section .sides, "ax"
.global north, south, side_question, kick, receive, heads, tails, heading, rows
north:
 push 1
 mov eax, 0xE8B3FC                       # "%s defend north goal"
 jmp side

# EAX the team that picks its goal, EDI its side.  The opening toss: the team that kicks off, whether it deferred or the
# other team took the ball (NFL rule 4-2-2).  In overtime nobody defers: the team that lost the toss.
chooser:
 mov eax, [KICKER]
 cmp dword ptr [PERIOD], 0
 je which
 mov eax, [WINNER]
 mov eax, [eax]
which:
 push 1
 pop edi
 cmp eax, offset HOME
 je 9f
 inc edi
9:
 ret

side:                                    # EAX the words, [ESP] 1 north or 0 south
 pop ecx
 push esi
 push edi
 mov esi, eax
 call chooser
 push eax
 cmp eax, [KICKER]                       # the game keeps the goal of the team that kicks off
 je 1f
 xor ecx, 1
1:
 call SIDE_CHOSEN
 call HUMAN
 mov edx, offset TOSS_OVER

# The end of an answer that names a club: EAX whether a person gave it (then nothing is announced), EDX what follows,
# ESI the words with the club's name; on the stack the club's team, EDI and ESI of the caller.
announce:
 test eax, eax
 pop eax
 jnz 8f
 sub esp, 0x104
 push edx
 push eax
 lea edi, [esp+12]
 mov [esp+8], edi
 call name
 lea eax, [esp+8]
 push eax
 mov edx, esi
 mov ecx, offset LINE
 call FORMAT
 pop eax
 call club
 push offset LINE                        # what follows lies there already
 push offset COIN_TOSS
 push eax
 xor edi, edi
 call NOTICE
 add esp, 0x104
 mov edx, offset 9f
8:
 pop edi
 pop esi
 jmp edx

club:                                    # EAX a team's record -> the club's
 cmp eax, offset HOME
 mov eax, offset HOME_CLUB
 je 9f
 mov eax, offset AWAY_CLUB
9:
 ret


words_you:    .asciz "You"
words_your:   .asciz "your"
words_they:   .asciz "They"
words_their:  .asciz "their"
.org 0xD0
south:                                   # 0x25E290
 push 0
 mov eax, 0xE8B450                       # "%s defend south goal"
 jmp side

name:                                    # the name of team EAX to EDI, which then stands at its end
 call club
 push 0x40
 cmp dword ptr [MODE], 8
 jne 1f
 cmp dword ptr [SITUATION], 0
 jne 1f
 mov ecx, eax
 mov edx, edi
 call SHORT_NAME
 jmp 2f
1:
 mov edx, [eax+0x104]
 mov ecx, edi
 call COPY
2:
 cmp word ptr [edi], 0
 je 9b
 inc edi
 inc edi
 jmp 2b

# The sentence ESI to EDI (wide, ended; EDI then stands at its end).  EBX is the team that has the ball first (or now).
# 1 stands for that team, 2 for the other, 3 for "your" or "their", 4 for the last words " after halftime.".  EBP is the team of the one person playing: it is "You"
# and the other "They"; 0 when nobody or both are played by people: then both have their names.
compose:
 xor eax, eax
 lodsb
 cmp al, 4
 ja letter
 jne 1f
 mov esi, offset say_after
 jmp compose
1:
 mov [edi], ax
 test al, al
 jz 9f
 push esi
 mov edx, ebx
 cmp al, 2
 jne 1f
 mov edx, [ebx]
1:
 mov esi, offset words_you
 cmp edx, ebp
 je 2f
 mov esi, offset words_they
2:
 cmp al, 3
 jne 3f
 add esi, 4                              # from "You" to "your"; from "They" to "their" one more
 cmp edx, ebp
 je 4f
 inc esi
 jmp 4f
3:
 test ebp, ebp
 jnz 4f
 mov eax, edx
 call name
 jmp 5f
4:
 call compose
5:
 pop esi
 jmp compose
letter:
 stosw
 jmp compose
9:
 ret

person:                                  # EBP: the team of the one person playing, or 0
 push edi
 push 1
 pop edi
 call HUMAN
 mov ebp, eax
 inc edi
 call HUMAN
 pop edi
 sub ebp, eax
 jz 9f
 mov ebp, offset HOME
 test eax, eax
 jz 9f
 add ebp, 0x40
9:
 ret
say_won:      .asciz "\1 won the toss"
.org 0x1A0

# ---------------------------------------------------------------------------------------------------- 0x25E360
.section .question, "ax"                 # which goal: the head of the game's own question; its words and the wind stay
side_question:
 sub esp, 0x20C
 push esi
 push edi
 call chooser
 push eax
 push edi
 lea edi, [esp+0x1C]
 call name
 pop edi
 pop eax
 call club
 mov esi, eax
 jmp side_words
say_plain:    .asciz "\1 get the ball first."
head_kick:    .asciz "\2 will kick"
.org 0x74
side_words:                              # 0x25E3D4

# ---------------------------------------------------------------------------------------------------- 0x25E580
.section .answers, "ax"
kick:
 push 1
 jmp answer

answer:                                  # [ESP] 1: the winner kicks off (and has the ball after halftime); 0: he receives
 pop eax
 push ebx
 push esi
 push edi
 push ebp
 sub esp, 0x200
 mov ebx, eax
 mov [KICKS], eax
 push 0x7D
 pop ecx
 sub ecx, eax
 call EVENT
 mov ecx, ebx
 call ANSWERED
 mov esi, offset head_receive
 dec ebx
 jnz 1f
 mov esi, offset head_kick
1:
 cmp dword ptr [PERIOD], 0
 jne 3f
 shl dword ptr [FLAGS], 1                # the free bit: the winner deferred
 inc ebx                                 # back to 1 or 0
 shr ebx, 1
 rcr dword ptr [FLAGS], 1
 test byte ptr [KICKS], 1
 jz 3f
 mov esi, offset head_defer
3:
 call person
 cmp ebp, [WINNER]
 je own_answer                           # the one person playing chose it himself
 mov ebx, [KICKER]
 mov ebx, [ebx]
 push ebp
 xor ebp, ebp
 lea edi, [esp+4]
 call compose                            # the headline names the club
 pop ebp
 mov esi, offset say_names
 cmp dword ptr [PERIOD], 0
 je 4f
 call overtime_words
 jmp 5f
4:
 test ebp, ebp
 jz 5f
 mov esi, offset say_first
 cmp ebp, ebx
 je 5f
 mov esi, offset say_half
5:
 lea edi, [esp+0x100]
 call compose
 lea edi, [esp+0x100]
 mov ecx, esp
 mov eax, [WINNER]
 call club
 push offset side_question
 push ecx
 push offset COIN_TOSS
 push eax
 call NOTICE
 call restore
 ret
.org 0xE0
receive:                                 # 0x25E660
 push 0
 jmp answer
own_answer:
 call restore
 jmp side_question

restore:                                 # the registers from above 0x200 bytes of words; the way back stays on top
 pop eax
 add esp, 0x200
 pop ebp
 pop edi
 pop esi
 pop ebx
 jmp eax

overtime_words:                          # ESI: what the team with the ball first gets in an overtime
 mov esi, offset say_plain
 cmp dword ptr [MODE], 8                 # a moment plays by the rules of its season
 je 9f
 cmp byte ptr [OVERTIME_RULE], 0xA1
 je 9f
 mov esi, offset say_next
9:
 ret
head_receive: .asciz "\1 will receive"
head_defer:   .asciz "\2 deferred"
say_names:    .asciz "\1 get the ball first, \2\4"
say_first:    .asciz "\1 get the ball first. \2 get it\4"
say_half:     .asciz "\2 get the ball\4"
say_after:    .asciz " after halftime."
say_next:     .asciz "\1 get the ball first. \2 get it next."
row_receive:  .asciz "Your ball first. Theirs\4"      # short enough to stand beside the answer
row_defer:    .asciz "You kick off now. Your ball\4"
.org 0x200

# ---------------------------------------------------------------------------------------------------- 0x25E7BC
.section .heading, "ax"                  # the winner's question: who won, in place of "It is heads"
heading:
 pushad
 call person
 mov ebx, esi
 mov edi, offset LINE
 mov esi, offset say_won
 call compose
 popad
 jmp 1f
.org 0x28
1:

# ---------------------------------------------------------------------------------------------------- 0x25E830
.section .faces, "ax"
heads:
 push 1
 mov eax, 0xE8B674                       # "%s choose heads"
 mov edx, 0xA2580
 jmp face

face:                                    # the visitors call it: EAX the words, EDX what follows, [ESP] 1 heads or 0 tails
 pop ecx
 push esi
 push edi
 mov esi, eax
 push offset HOME + 0x40
 push edx
 mov [FACE], ecx
 xor ecx, 1
 add ecx, 0x76
 call EVENT
 push 2
 pop edi
 call HUMAN
 pop edx
 jmp announce

# Behind the winner's two rows: what each answer gives; the chooser is "You".  In place of the call that hands a question of the
# toss (ECX) to the screen: what is added later is not drawn, the screen has a copy.
rows:
 cmp byte ptr [MENU+12], 0x80            # the first answer is KICK, 0x25E580: not the coin's or the goal's question
 jne 9f
 pushad
 sub esp, 0x100
 mov ebp, [WINNER]
 mov ebx, ebp
 mov esi, offset row_receive
 cmp dword ptr [PERIOD], 0
 je 1f
 call overtime_words
1:
 push 1                                  # Receive
 call cell
 mov ebx, [ebx]                          # the other answer: the other team has the ball first
 mov esi, offset row_defer
 cmp dword ptr [PERIOD], 0
 je 2f
 mov esi, offset label_kick              # nobody defers in overtime
 mov edi, offset MENU + 0x10
 call compose
 call overtime_words
2:
 push 0
 call cell
 add esp, 0x100
 popad
9:
 jmp SHOW
label_kick:   .asciz "Kick off"
.org 0xC0
tails:                                   # 0x25E8F0
 push 0
 mov eax, 0xE8B698                       # "%s choose tails"
 mov edx, 0xA2590
 jmp face

cell:                                    # the sentence ESI behind row [ESP+4]
 lea edi, [esp+8]
 push edi
 call compose
 pop eax
 mov edx, [esp+4]
 push 1
 push eax
 mov ecx, offset MENU
 call ADD_CELL
 ret 4
.org 0x180
