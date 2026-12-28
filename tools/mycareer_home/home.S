/* Career Home handler (job ui1). EXPERIMENTAL / UNWITNESSED. */
.intel_syntax noprefix
.code32
.text
.global home_handler
home_handler:
 .byte 0xeb,1f-home_handler-2,0x90,0x90,0x90
 /* home_handler + 5: MyCareer's new-player step (mode_create) opens the player creator here. */
 .byte 0xe9
 .long creator_open-.-4
 /* home_handler + 10: once a frame when MyPlayer's pad is read in a live career match (mode_art_input). */
 .byte 0xe9
 .long home_target-.-4
 /* home_handler + 15: MyPlayer's line during a game (mode_hud), ECX the words; EAX 0: the old line. */
 .byte 0xe9
 .long home_line-.-4
1:
 /* ECX manager, EDX event (the native dispatcher's fastcall). Every event
  * except the draw goes to MyCareer's own handler unchanged. */
 cmp edx,7
 je 2f
 cmp edx,6
 jne mode_handler
 /* A frame: the depth order a practice changed goes back before MyCareer (Auto Save) sees the club. */
 push ecx
 push edx
 call home_frame
 pop edx
 pop ecx
 jmp mode_handler
2:
 /* Draw: native F3E90 with MyCareer's handler visible in the top descriptor
  * (its selected-row tint tests it), then restore, then this owner's text. */
 push ecx
 mov eax,DWORD PTR [ecx+0x100]
 mov eax,DWORD PTR [ecx+eax*8]
 push eax
 mov DWORD PTR [eax+8],OFFSET FLAT:mode_handler
 call 0xf3e90
 pop eax
 mov DWORD PTR [eax+8],OFFSET FLAT:home_handler
 pop ecx
 jmp home_draw
.global home_first
home_first:
 /* First Person Football, once a frame (0x7DB97, nfl2k5_my_career_home.FIRST_SITES): ECX the pads' owner, one argument on
  * the stack. MyPlayer is not on the field: the left stick changes nothing. */
 push ecx
 call home_eyes
 pop ecx
 test eax,eax
 jnz 0x7d9d0
 ret 4
.global home_signs
home_signs:
 /* 0xF1C70 behind its first two words, which the new menus replace (tools/menu_look/look.s, game_signs). */
 push 0
 push 0xf00d0
 push 0xf1c77
 ret

.section .note.GNU-stack,"",@progbits
