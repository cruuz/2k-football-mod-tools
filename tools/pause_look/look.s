.intel_syntax noprefix
.code32
.text
# Only the navigation descriptor dispatch pointers point here. A child reached
# outside the pause stack still delegates every message to navigation.
dispatch:
 cmp edx,6
 jne 0f
 mov eax,[ecx+0x100]
 cmp eax,31
 ja retail
 cmp dword ptr [ecx+eax*8],0x4e9078
 jne retail
 push ecx
 call filter_input
 pop ecx
 mov edx,6
 jmp retail
0:
 cmp edx,7
 je 1f
 cmp edx,8
 jne retail
1:
 call in_pause
 jnc retail
 cmp edx,8
 je done
 push ecx
 call backdrop
 pop ecx
 push ecx
 call panel
 pop ecx
done:
 mov eax,1
 ret
retail:
 jmp 0xf3e90
in_pause:
 mov eax,[ecx+0x100]
 cmp eax,31
 ja no
1:
 cmp dword ptr [ecx+eax*8],0x4e9078
 je yes
 cmp dword ptr [ecx+eax*8],0x4e935c      # "End Of Game", the same list after the whistle
 je yes
 cmp dword ptr [ecx+eax*8],0x509844      # Basic Training: its pause and the page after a drill
 je yes
 cmp dword ptr [ecx+eax*8],0x509a04
 je yes
 dec eax
 jns 1b
no:
 clc
 ret
yes:
 stc
 ret
# Root-only event 8 callback (the old controller banner).
empty:
 ret

# Private, pinned copy of Q's blocking loop. Preserve input polling, answer
# IDs and online callbacks. Only its 14e314 draw call has a new target.
confirm:
 push ecx
 mov ecx,[esp+16]
 test ecx,ecx
 jz 1f
 call in_pause
 jnc 1f
 # MyCareer mode_ff_dialog clears the supersim speed word before
 # entering retail. code_for verifies this exact AND [state+2716],0.
 cmp byte ptr [0x14e070],0xe9
 jne 2f
 mov eax,[0x14e071]
 mov eax,[eax+0x14e075+2]
 and dword ptr [eax],0
2:
 pop ecx
 jmp q_entry
1:
 pop ecx
 jmp 0x14e440
notice:
 push 0
 push -1
 push 0
 push ecx
 push 0
 push 0x5042fc
 mov ecx,0xe3c040
notice_call:
 call confirm
 ret
q_draw:
 test ecx,ecx
 jz 1f
 cmp dword ptr [ecx],0
 jne 1f
 # The private loop keeps the pause Menu in its sixth stack argument.
 push [ebp+0x1c]
 push ecx
 call question
 add esp,8
1:
 ret 4
.balign 16
q_entry: .space 47
q_loop: .space 0x328
.globl wide
wide: .long 1
.globl write_label
write_label:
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
 call 0xf1c70
 mov eax,[esp+0xc0]
 lea esp,[ebp-12]
 pop edi
 pop esi
 pop ebx
 pop ebp
 ret
# Four corners of the current club texture. Same blend and UV convention
# as the portrait pass in playcall_look.
.globl crest
crest:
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
 or ecx,-1
 call 0x2cbe0
 lea esi,[ebp+12]
 mov edi,0x02030100
1:
 mov eax,edi
 and eax,2
 imul eax,0x1fc00000
 push eax
 mov eax,edi
 and eax,1
 imul eax,0x3f800000
 push eax
 call 0x2cb90
 mov eax,edi
 and eax,2
 push 0x41a00000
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

.balign 4
copies: .space 6*44
settings:
 cmp edx,7
 je 1f
 cmp edx,8
 jne original_settings
1:
 call in_pause
 jnc original_settings
 push edx
 push ecx
 call options
 pop ecx
 pop edx
 test eax,eax
 jnz done
original_settings:
 jmp 0xf3fc0

# Start a solid triangle strip with the native 69880 material.
.globl strip
strip:
 push esi
 mov esi,[esp+8]
 add esi,15
 and esi,-16
 mov ecx,esi
 call 0x306a0
 or dword ptr [esi+112],2
 mov dword ptr [esi+116],0x03030302
 and dword ptr [esi+120],0xffff8006
 or dword ptr [esi+120],0x8006
 push 0
 push esi
 push 6
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 pop esi
 ret
