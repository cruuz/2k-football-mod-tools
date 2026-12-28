.intel_syntax noprefix
.code32
.text
# Text, picture and strip calls: taken over from tools/pause_look/look.s; game_label returns the width it took (core.c draws plain texts itself).
.globl game_label
game_label:
 mov ecx,[esp+4]
 mov edx,[esp+8]
 mov eax,[esp+12]
label:
 push ebp
 mov ebp,esp
 push ebx
 push esi
 push edi
 and esp,-16
 sub esp,0x2e0
 mov esi,ecx
 mov ebx,eax
 lea edi,[esp+0xe0]
 mov ecx,255
1:
 mov ax,[edx]
 test ax,ax
 jz 2f
 stosw
 add edx,2
 loop 1b
2:
 xor eax,eax
 stosw
 lea edi,[esp+0xe0]
 cmp dword ptr [ebx+24],0
 jne 3f
 mov ecx,edi
 call 0x30f20
3:
 mov ecx,esp
 call 0x46920
 mov ecx,[ebx+16]
 call 0xef850
 mov edx,eax
 mov ecx,esp
 call 0x469b0
 mov eax,[ebx+8]
 mov [esp+32],eax
 mov eax,[ebx+12]
 mov [esp+100],eax
 mov edx,edi
 mov ecx,esp
 push 0
 call 0xf1c90
 fstp dword ptr [esp+0xc0]
 movss xmm0,[esp+0xc0]
 movss xmm1,[ebx]
 movss xmm2,xmm1
 mulss xmm2,[ebx+20]
 movss xmm3,xmm0
 mulss xmm3,xmm2
 comiss xmm3,[ebx+4]
 jbe fitted
 movss xmm3,[ebx+4]
 movss xmm2,xmm3
 divss xmm2,xmm0
fitted:
 movss [esp+0xc0],xmm3
 lea eax,[esp+128]
 mov [esp+96],eax
 xorps xmm0,xmm0
 movaps [eax],xmm0
 movaps [eax+16],xmm0
 movaps [eax+32],xmm0
 movaps [eax+48],xmm0
 movss [eax],xmm2
 movss [eax+20],xmm1
 mov dword ptr [eax+40],0x3f800000
 mov dword ptr [eax+60],0x3f800000
 movss xmm0,[esi]
 movss [eax+48],xmm0
 movss xmm0,[esi+4]
 mulss xmm1,[ebx+28]
 subss xmm0,xmm1
 movss [eax+52],xmm0
 mov edx,[esi+8]
 mov [eax+56],edx
 mov edx,edi
 mov ecx,esp
 call game_signs
 fld dword ptr [esp+0xc0]
 lea esp,[ebp-12]
 pop edi
 pop esi
 pop ebx
 pop ebp
 ret
# 0xF1C70 behind its first two words: pages.c takes the game's own words there (hooks.s), ours must pass.
game_signs:
 push 0
 push 0xf00d0
 push 0xf1c77
 ret
# Four corners of the current club texture. Same blend and UV convention
# as the portrait pass in playcall_look.
.globl picture_part
picture_part:
 push ebp
 mov ebp,esp
 push esi
 push edi
 and esp,-16
 sub esp,144
 mov ecx,esp
 call 0x306a0
 mov eax,[ebp+8]
 mov [esp+48],eax
 or dword ptr [esp+112],2
 mov dword ptr [esp+116],0x03030302
 and dword ptr [esp+120],0xffff8006
 or dword ptr [esp+120],0x8006
 mov eax,esp
 push 0
 push eax
 push 8
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 mov ecx,[ebp+28]
 call 0x2cbe0
 lea esi,[ebp+12]
 mov edi,0x02030100
1:
 mov eax,edi
 and eax,2
 push [esi+28+eax*2]
 mov eax,edi
 and eax,1
 push [esi+20+eax*4]
 call 0x2cb90
 mov eax,edi
 and eax,2
 push [esi+36]
 push [esi+8+eax*2]
 mov eax,edi
 and eax,1
 push [esi+eax*4]
 call 0x2cb50
 shr edi,8
 jnz 1b
 call 0x2ca00
 lea esp,[ebp-8]
 pop edi
 pop esi
 pop ebp
 ret

# Start a solid triangle strip with the native 69880 material.
.globl quads
quads:                       # the same, but every four corners are a piece of their own
 mov eax,8
 jmp 1f
.globl strip
strip:
 mov eax,6
1:
 push esi
 push eax
 mov esi,[esp+12]
 add esi,15
 and esi,-16
 mov ecx,esi
 call 0x306a0
 or dword ptr [esi+112],2
 mov dword ptr [esi+116],0x03030302
 and dword ptr [esi+120],0xffff8006
 or dword ptr [esi+120],0x8006
 pop eax
 push 0
 push esi
 push eax
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 pop esi
 ret

# Width of a text in the game's units at scale 1: (text) -> st(0)
.globl game_width
game_width:
 push ebp
 mov ebp,esp
 push ebx
 push esi
 push edi
 and esp,-16
 sub esp,0x90
 mov ecx,esp
 call 0x46920
 mov ecx,7
 call 0xef850
 mov edx,eax
 mov ecx,esp
 call 0x469b0
 mov edx,[ebp+8]
 mov ecx,esp
 push 0
 call 0xf1c90
 lea esp,[ebp-12]
 pop edi
 pop esi
 pop ebx
 pop ebp
 ret

