.intel_syntax noprefix
.equ count,0xa94ea4
.equ queue,0xa94eac
.equ one,0x3f800000
# Preserve retail name, edge cue and button calls for all 25 indicator
# rows. Between text and buttons, resolve energy in stable stamina order.
# Local transform +16, scratch +64, material +80, accepted centres +208.
.section .queue,"ax"
entry:
 pushad
 mov eax,esp
 and esp,-16
 sub esp,608
 mov ebp,esp
 push eax
 xor eax,eax
 mov edi,ebp
 mov ecx,152
 rep stosd
 pop dword ptr [ebp+76]
 mov eax,one
 mov [ebp+12],eax
 mov [ebp+56],eax
 mov [ebp+60],eax
 mov dword ptr [ebp+16],XS
 mov dword ptr [ebp+36],0x3e800000
 lea ecx,[ebp+80]
 call 0x306a0
 xor ebx,ebx
first:
 mov esi,queue
again:
 mov eax,[count]
 shl eax,4
 add eax,queue
 cmp esi,eax
 jae done
 lea edi,[esi+ebx+4]
 fild word ptr [edi]
 fstp dword ptr [ebp]
 fild word ptr [edi+2]
 fstp dword ptr [ebp+4]
 mov eax,[esi+12]
 test ebx,ebx
 jnz buttons
 test eax,0x03000000
 jz name
 mov edx,[esi]
 mov edx,[edx+32]
 shr edx,3
 and edx,127
 push edx
 mov edx,eax
 shr edx,27
 push edx
 mov edx,eax
 shr edx,24
 push 3
 pop ecx
flags:
 xor eax,eax
 # high to low, bits 26,25,24
 dec ecx
 bt edx,ecx
 setc al
 push eax
 jecxz flags_done
 jmp flags
flags_done:
 push ebp
 call 0xf9950
name:
 test byte ptr [esi+12],32
 jz next
 mov eax,[esi]
 mov edx,[esi+12]
 shl edx,18
 sar edx,26
 push edx
 fild dword ptr [esp]
 fstp dword ptr [esp]
 mov edi,ebp
 call 0xf9d00
 jmp next
buttons:
 mov ecx,eax
 shr ecx,21
 and ecx,7
 cmp ecx,5
 je next
 shr al,7
 movzx eax,al
 push eax
 call icon
next:
 add esi,16
 jmp again
done:
 test ebx,ebx
 jnz finish_queue
 call sorted
 push 4
 pop ebx
 jmp first
finish_queue:
 xor ebx,ebx
 mov [count],ebx
 mov esp,[ebp+76]
 popad
 ret

# Place at the projected head, above any receiver button. Compare
# with the whole queue and the centres already assigned this pass.
check:
 mov ecx,queue
scan:
 mov eax,[ecx+12]
 shr eax,21
 and al,7
 cmp al,5
 je head
 cmp dword ptr [0xa94ea0],0
 je head
 mov byte ptr [ebp+72],12
 push 30
 pop ebx
 test byte ptr [ecx+12],128
 jz small
 mov bl,36
 mov byte ptr [ebp+72],18
 jmp small
head:
 push 22
 pop ebx
 mov byte ptr [ebp+72],5
small:
 lea eax,[ecx+8]
 call overlap
 jb skip
feet:
 lea eax,[ecx+4]
 push 40
 pop ebx
 mov byte ptr [ebp+72],9
 test dword ptr [ecx+12],0x03000020
 jz plain
 mov bl,80
 mov byte ptr [ebp+72],40
plain:
 call overlap
 jb skip
 lea eax,[ebp+ecx+208-queue]
 cmp word ptr [eax+2],0
 je more
 push 31
 pop ebx
 mov byte ptr [ebp+72],15
 call overlap
 jb skip
more:
 add ecx,16
 cmp ecx,[ebp+68]
 jb scan
 jmp paint
skip:
 popad
 ret
.section .button,"ax"
# EAX = packed xy, EBX = horizontal reach. CF if too close.
overlap:
 push ecx
 movsx ecx,word ptr [eax]
 sub ecx,edi
 add ecx,ebx
 add ebx,ebx
 cmp ecx,ebx
 jae clear
 movsx ecx,word ptr [eax+2]
 sub ecx,edx
 movzx ebx,byte ptr [ebp+72]
 add ecx,ebx
 add ebx,ebx
 cmp ecx,ebx
clear:
 pop ecx
 ret

.section .bars,"ax"
paint:
 lea eax,[ebp+esi+208-queue]
 mov [eax],di
 mov [eax+2],dx
 push edi
 fild dword ptr [esp]
 fstp dword ptr [ebp+64]
 push edx
 fild dword ptr [esp]
 fstp dword ptr [ebp+68]
 pop eax
 pop eax
 mov edi,[esi+12]
 shr edi,14
 and edi,127
 push 100
 pop eax
 cmp edi,eax
 cmova edi,eax
 mov ecx,0xb30864
 mov eax,[esi]
 cmp byte ptr [eax+52],1
 je home
 mov ecx,0xb30a58
home:
 call 0x68d70
 and eax,0xfefefe
 shr eax,1
 add eax,0x808080
 cmp edi,50
 jae fresh
 mov eax,0xffe51d
 cmp edi,25
 jae fresh
 mov eax,0xff3933
fresh:
 mov edx,255
 cmp edi,60
 jbe solid
 lea edx,[edi*4]
 neg edx
 add edx,490
solid:
 shl edx,24
 or eax,edx
 push eax
 push edi
 cmp edi,95
 jb glass
 shr edx,1
glass:
 push 26
 pop ebx
 push 7
 pop ecx
 mov eax,edx
 shr eax,1
 or eax,0xd2dce8
 call capsule
 dec ebx
 push 6
 pop ecx
 mov eax,edx
 or eax,0x070b11
 call capsule
 pop edi
 pop eax
 test edi,edi
 jz endbar
 dec ebx
 imul edi,edi,48
 add edi,50
 push eax
 mov eax,edi
 xor edx,edx
 push 100
 pop ecx
 div ecx
 lea edi,[eax-24]
 pop eax
 push 4
 pop ecx
 call fill
endbar:
 popad
 ret
capsule:
 mov edi,ebx
fill:
 pushad
 mov esi,eax
 push ecx
 push edi
 lea eax,[ebp+16]
 push eax
 lea eax,[ebp+80]
 push eax
 push 6
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 # rounded sides from symmetric pairs
 neg ebx
 xor edi,edi
pair:
 movsx eax,byte ptr [profile+edi]
 add eax,ebx
 mov edx,[esp]
 sub edx,24
 sar edx,1
 cmp edi,6
 jae right
 cmp eax,edx
 cmovg eax,edx
 jmp half
right:
 cmp eax,edx
 cmovl eax,edx
half:
 movzx ecx,byte ptr [profile+edi+1]
 imul ecx,[esp+4]
 push eax
 push ecx
 call vertex
 neg dword ptr [esp]
 call vertex
 pop ecx
 pop eax
 add edi,2
 cmp edi,6
 jne tail
 mov ebx,[esp]
tail:
 cmp edi,12
 jb pair
 call 0x2ca00
 pop edi
 pop ecx
 popad
 ret
.section .button,"ax"
quarter: .float -0.25
profile: .byte 0,1,1,3,3,4,-3,4,-1,3,0,1
vertex:
 mov ecx,esi
 call 0x2cbe0
 push 0x3f000000
 push eax
 fild dword ptr [esp+12]
 fmul dword ptr [quarter]
 fstp dword ptr [esp]
 push eax
 fild dword ptr [esp+20]
 fstp dword ptr [esp]
 call 0x2cb50
 ret

# Private helper, called only during the button pass. EBP = aligned point.
icon:
 cmp dword ptr [0xa94ea0],0
 je out
 pushad
 mov esi,ecx
 mov edi,esp
 and esp,-16
 sub esp,64
 mov edx,[edi+36]
 mov eax,[edx*4+0x4f68f0]
 movaps xmm0,[ebp]
 movaps [esp+48],xmm0
 xorps xmm0,xmm0
 movaps [esp],xmm0
 movaps [esp+16],xmm0
 movaps [esp+32],xmm0
 mov [esp],eax
 mov [esp+20],eax
 mov dword ptr [esp+40],one
 push esp
 push 0xa950c0
 push 6
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 xor ebx,ebx
corner:
 fld dword ptr [esi*8+0x4f68c0]
 test bl,2
 jz v
 fadd dword ptr [0x4e4184]
v:
 fld dword ptr [esi*8+0x4f68c4]
 test bl,1
 jz u
 fadd dword ptr [0x4e696c]
u:
 sub esp,8
 fstp dword ptr [esp]
 fstp dword ptr [esp+4]
 call 0x2cb90
 push 0
 mov eax,ebx
 shl eax,30
 and eax,0x80000000
 xor eax,0xbf800000
 push eax
 mov eax,ebx
 shl eax,31
 xor eax,0xbf800000
 push eax
 call 0x2cb50
 inc ebx
 cmp ebx,4
 jb corner
 call 0x2ca00
 mov esp,edi
 popad
out:
 ret 4

energy:
 pushad
 movsx edi,word ptr [esi+8]
 movsx edx,word ptr [esi+10]
 sub edx,6
 mov eax,[esi+12]
 shr eax,21
 and al,7
 cmp al,5
 je nobutton
 cmp dword ptr [0xa94ea0],0
 je nobutton
 sub edx,8
 test byte ptr [esi+12],128
 jz nobutton
 sub edx,5
nobutton:
 cmp edx,32
 jl omit
 cmp edx,380
 jle check
omit:
 popad
 ret

# Pick minimum stamina, stable on ties. Consume bit 6 after the last reader.
.section .queue,"ax"
sorted:
 mov ecx,queue
 mov eax,[count]
 shl eax,4
 add eax,ecx
 mov [ebp+68],eax
 or edx,-1
 jmp choose
.section .bars,"ax"
choose:
 cmp ecx,[ebp+68]
 jae found
 test byte ptr [ecx+12],64
 jz advance
 mov eax,[ecx+12]
 shr eax,14
 and eax,127
 cmp eax,edx
 jae advance
 xchg edx,eax
 mov esi,ecx
advance:
 add ecx,16
 jmp choose
.section .queue,"ax"
found:
 test edx,edx
 js exhausted
 and byte ptr [esi+12],-65
 call energy
 jmp sorted
exhausted:
 ret
