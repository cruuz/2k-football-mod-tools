# The messages of a challenge and of an injury (beta 82), in the place of the game's own three functions.  They stand on the
# penalty's bar: the club's mark over the whole height (the league's shield when the booth decides), a yellow tag, what it is
# about in large letters and one line under it.  The game never entered the club here.
.intel_syntax noprefix
.set copy, 0x30AE0        # ecx to, edx from, pushed: room
.set format1, 0x4A400     # ecx to, edx format, pushed: arguments
.set format, 0x4A410      # ecx to, edx room, pushed: arguments, format
.set close_all, 0x8A3F0
.set card_new, 0x8A270
.set card_club, 0x8A2E0   # ecx card, edx club
.set card_closed, 0x8AC30 # ecx card, edx function
.set card_show, 0x8ACF0

# the words in the place of the game's own three sentences (WORDS in build.py)
.set overturned, 0xE71EC0 # Ruling overturned
.set after, 0xE71EE4      # After replay review
.set stands, 0xE71F10     # Ruling stands
.set charged, 0xE71F60    # %s are %scharged a timeout

.globl _start
_start:
# 0x117310: ecx the club that challenges or 0 for the booth, edx the reason
    push ebx
    push esi
    push edi
    push ebp
    mov edi, ecx
    mov ebp, offset ruling            # no reason named
    test edx, edx
    je 1f
    mov ebp, [edx*4+0xA97ED0]
1:  mov esi, 0xE71E68                 # The booth is reviewing the play
    test edi, edi
    je 2f
    push [edi+0x104]
    mov eax, esp
    mov esi, 0xBA5DA0
    push eax
    mov edx, offset challenge
    mov ecx, esi
    call format1
    pop eax
2:  push 0x40C00000
    push 0x1172F0
    push 0xBA5D98
    call decision
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret

# the tag of a challenge or of the booth's review; the rest as for message
decision:
    mov ebx, 0xBA4E78
    mov eax, 0xE71EA8                 # Challenge
    test edi, edi
    jne message
    mov eax, offset review
    jmp message
    .balign 2, 0x90
challenge:
    .short '%','s',' ','c','h','a','l','l','e','n','g','e',' ','t','h','e',' ','r','u','l','i','n','g',0
ruling:
    .short 'R','u','l','i','n','g',' ','o','n',' ','t','h','e',' ','f','i','e','l','d',0
review:
    .short 'R','e','v','i','e','w',0
    .org 0xE0, 0x90
sizes:                                # each club's mark, by art code: half its side in sixteenths of the scene's steps, so that what
                                      # is drawn in it fills 59 by 40 units (tools/message_cards/sizes.py measures the pictures)
    .byte 136,126,175,190,178,141,227,139,175,173,220,163,192,204,197,131,175,138,214,202,160,183,167,177,187,187,187,162,162,195,203,128,128,128,128,128,128,137
    .org 0x10E, 0x90

    .org 0x120, 0x90
# 0x117430: ecx the club that challenged or 0 for the booth, edx whether the ruling is overturned
    push ebx
    push esi
    push edi
    push ebp
    sub esp, 0x100
    mov edi, ecx
    mov ebp, offset overturned
    mov eax, 0xE71F50                 # not
    test edx, edx
    jne 1f
    mov ebp, offset stands
    mov eax, 0xE71F5C                 # nothing
1:  mov esi, offset after
    test edi, edi
    je 2f
    mov esi, esp
    push eax
    push [edi+0x104]
    mov eax, esp
    push eax
    mov edx, offset charged
    mov ecx, esi
    call format1
    pop eax
    pop eax
2:  push 0x40C00000
    push 0x117300
    push 0xBA5D9C
    call decision
    add esp, 0x100
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret

# ebx card, edi club or 0, eax tag, ebp large line, esi second line; pushed: word that it is up, function for its end, seconds
message:
    push eax
    call close_all
    mov eax, [esp+8]
    mov dword ptr [eax], 1
    mov ecx, ebx
    call card_new
    push 3
    pop eax                           # the booth: the league's shield
    test edi, edi
    je 1f
    mov edx, edi
    mov ecx, ebx
    call card_club
    push 1
    pop eax                           # as a penalty
1:  mov [ebx+0xF18], eax
    pop edx
    mov eax, [esp+12]
    mov [ebx+8], eax
    push 0x40
    lea ecx, [ebx+0x4C]
    call copy
    push 0x40
    mov edx, ebp
    lea ecx, [ebx+0xCC]
    call copy
    push 0x40
    mov edx, esi
    lea ecx, [ebx+0x23C]
    call copy
    mov dword ptr [ebx+0x48], 14
    mov edx, [esp+8]
    mov ecx, ebx
    call card_closed
    mov ecx, ebx
    call card_show
    ret 12
    .org 0x202, 0x90
# 0x117512: the mark of the bar as large as its club's picture allows; eax the club or 0, edx the mark's material; keeps all
    pusha
    lea esi, [edx-0xEA8]              # its corners in the same scene
    xor ebx, ebx
    mov bl, 128                       # 43 units: the shield, another uniform's mark, a created team's
    test eax, eax
    je 1f
    mov eax, [eax+0x10C]
    mov dl, [eax+2]                   # two digits
    mov dh, [eax]
    xchg eax, edx
    sub ax, 0x3030
    aad
    cmp al, 38
    jae 1f
    cwde
    mov bl, [eax+sizes]
1:  shl ebx, 4
    push 12
    pop edi
2:  movsx eax, word ptr [esi]
    movsx edx, word ptr [esi+18]
    add eax, edx
    sar eax, 1
    add eax, ebx
    mov [esi+18], ax
    mov ebp, esi
    sub ebp, edi
    mov [ebp+18], ax
    sub eax, ebx
    sub eax, ebx
    mov [esi], ax
    mov [esi+edi], ax
    inc esi
    inc esi
    sub edi, 6
    jne 2b
    popa
    ret
    .org 0x270, 0x90                  # the next function of the game

    .org 0x520, 0x90
# 0x117830: the end of the injury's message; esi the man on the field, "Browns K #25" and his name are written
    push ebx
    push edi
    push ebp
    mov eax, [esi+0x38]
    mov edi, [eax+0x1C]
    mov eax, [esi+0x3C]
    movzx eax, byte ptr [eax+0x35]
    mov esi, [eax*4+0x4F2718]         # Kicker (0x4F2760 is the list of Kickers: "Safeties" has no last letter to leave out)
    push 0x20                         # room: from 0xBA6E24 to the sentence at 0xBA6E64
    .fill 9, 1, 0x90                  # nothing behind this moves
    mov ebx, 0xBA6DC4
    lea ebp, [ebx+0x60]
    nop
    mov edx, esi
    mov ecx, ebp
    call copy
    mov eax, ebx
2:  inc eax
    inc eax
    cmp word ptr [eax], '#'
    jne 2b
    lea edx, [eax+2]                  # the number, as the game (or its modern numbers) wrote it
    dec eax
    dec eax
3:  dec eax
    dec eax
    cmp word ptr [eax], ' '
    jne 3b
    and word ptr [eax], 0             # the club alone
    lea esi, [ebx+0xA0]
    push edx
    push ebp
    push ebx
    mov eax, esp
    push eax
    mov edx, offset who
    mov ecx, esi
    call format1
    add esp, 12
    mov ebp, 0xBA6EC4
    mov ebx, 0xBA5EA0
    push 0x41000000
    push 0x117770
    push 0xBA6DC0
    mov eax, offset injury
    call message
    pop ebp
    pop edi
    pop ebx
    pop esi
    add esp, 0x20C
    ret
    .balign 2, 0x90
who:
    .short '%','s',' ','%','s',',',' ','N','o','.',' ','%','s',0
injury:
    .short 'I','n','j','u','r','y',0
    .org 0x5F0, 0x90
