.intel_syntax noprefix
.code32
.text
# The loading show (0xF4C30). Studio: colours first, then the scene as before.
.globl show_scene
show_scene:
 push ecx
 call wall_lights
 pop ecx
 push 0x2de60
 ret
# The word at the foot: ours, or the game's own label for the scenes we leave alone.
.globl show_word
show_word:
 push ecx
 push edx
 call loading_word
 pop edx
 pop ecx
 test eax,eax
 jnz 1f
 push 0xf1c70
1:
 ret
# Entries 5 and 6 of the show's table (0xF4ECC): the page of buttons instead of the flat picture. Camera kept and put back
# as the game does it around its own pictures.
.globl show_offense, show_defense
show_defense:
 mov eax,1
 jmp 1f
show_offense:
 xor eax,eax
1:
 push eax
 lea ecx,[esp+0x14]
 call 0x2ad80
 pop edx
 xor ecx,ecx
 call controls
 push 0xf4e1f
 ret
# The name of the home helmet's picture (0xF4821: buffer, size, form, words). Pittsburgh wears its logo on the right side
# of the helmet only, so the home helmet takes the visitors' picture, which shows that side;
# set 0 has a home picture with the mark of its own (nfl2k5_sharp_helmets).
.globl show_helmet
show_helmet:
 mov eax,[esp+8]
 cmp dword ptr [eax+4],0
 je 1f
 mov eax,[eax]
 cmp dword ptr [eax],0x320032
 jne 1f
 mov dword ptr [esp+4],0xe6bda4
1:
 push 0x4a410
 ret
.globl career_state
.section .rodata
career_state: .long career
