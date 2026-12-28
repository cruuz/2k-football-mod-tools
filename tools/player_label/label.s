.intel_syntax noprefix
.equ LIFTED,0xbd7ff1
.equ MESSAGES,0x14f5d0
.equ LOWEST,393
.equ HEAD,0x432a0000               # 170 cm
# The game's arrow with the jersey number for a man below the picture asks for his head, not his feet: while the camera
# comes in after the call screen he stands in the picture up to the hips, and the arrow stood on his back.
.section .height,"ax"
 mov dword ptr [esp+52],HEAD
# Its middle is 100 rows above the picture's lower edge, not 64: whole above the scorebar.
.section .level,"ax"
 fsub dword ptr [0x4e5cac]
# Low five queue bits are unused in both dispatchers. Carry the side
# and actual port along with the packed retail flags for one frame.
.section .collect,"ax"
 call tag

# F9950 has already chosen/clamped the point and formatted position + jersey.
.section .arrow,"ax"
offscreen:
 mov esi,[esp+4]
 lea edi,[esp+32]
 lea ebx,[esp+148]
 mov eax,[ebp+12]
 mov edx,[ebp+16]
 lea eax,[eax+edx*2]
 call draw
 pop edi
 pop esi
 pop ebx
 leave
 ret 24

# Name/number/off selector and UTF-16 formatter above the hook are intact.
.section .name,"ax"
 mov esi,[ebp-48]
 xor eax,eax
 call draw
 pop esi
 pop ebx
 leave
 ret 4
tag:
 mov [esi],ebx
 and dl,0xe0
 mov eax,0xba2908
 cmp byte ptr [edi+56],0x20      # 0xE5FC20 or 0xE5FC60
 jne away
 or dl,16
 mov al,4                        # 0xBA2904
away:
 mov ecx,[edi+12]
 jecxz side
 mov ecx,[ecx]                   # his controller, -1 for the computer
 test ecx,ecx
 jns port
 mov ecx,[eax]
port:
 and cl,7
 or dl,cl
side:
 # The scorebar covers his feet, as while the camera comes in after the call screen: held above the bar the name would
 # stand across his body. And as long as one of the two call screens is up or still slides out (their first word), the
 # name would float over the grass and the man himself is behind the panel. No name until both are over, and its two
 # seconds wait for that.
 call lowest
 cmp [esi+6],cx
 jg wait
 mov eax,[0xb70b2c]
 or eax,[0xb71840]
 jz free
wait:
 and dl,0xdf
 cmp dword ptr [edi+68],0
 jle free
 mov dword ptr [edi+68],0x40000000
free:
 mov [esi+12],edx
 ret

# EDI point, ESI queue cursor, EBX string, EAX left/right flags or zero.
# Stack locals: transform, sides and port, private text object, solid material, string.
.section .arrow,"ax"
draw:
 pushad
 mov ebp,esp
 and esp,-16
 sub esp,384
 mov edx,esp
 mov [edx+64],eax
 # Retail ESI points to flags, field bars ESI to the start of this row.
 sub esi,12                      # the rows stand at 12 past a multiple of 16
 and esi,-16
 add esi,12
 movzx ecx,byte ptr [esi+12]
 mov [edx+68],ecx
 movaps xmm0,[edi]
 movaps [edx+48],xmm0
 xorps xmm1,xmm1
 movaps [edx],xmm1
 movaps [edx+16],xmm1
 movaps [edx+32],xmm1
 mov word ptr [edx+42],0x3f80     # 1.0, the rest is zero here
 # Point the transform under the feet, allowing for the star.
 test eax,eax
 jnz edge
 # Add a fraction of the projected height to the text clearance.
 movsx ecx,word ptr [esi+6]
 movsx eax,word ptr [esi+10]
 sub ecx,eax
 sar ecx,2
 mov eax,[esi]
 test byte ptr [eax+83],1
 jz plain
 add ecx,5
plain:
 push 6
 pop eax
 cmp ecx,eax
 cmovl ecx,eax
 add ecx,6
 jmp anchor
edge:
 call clamp
 push -16
 pop ecx
anchor:
 mov esi,edx
 call floor
 # Uppercase a bounded copy, never modify the roster.
 lea edi,[esi+336]
 push 23
 pop ecx
copy:
 mov ax,[ebx]
 add ebx,2
 cmp al,97
 jb store
 cmp al,122
 ja store
 sub al,32
store:
 stosw
 test ax,ax
 jz copied
 loop copy
 xor eax,eax
 stosw
copied:
 lea edi,[esi+80]
 mov ecx,edi
 call 0x46920
 mov eax,[0xa90ee8]
 test eax,eax
 jz geometry
 mov [edi],eax
 mov [edi+96],esi
 mov byte ptr [edi+100],3
 mov dword ptr [edi+24],0x41a00000
 mov dword ptr [esi],FONTX
 mov word ptr [esi+22],0x3ec0      # 0.375
 mov dword ptr [edi+32],0xb0080b10
 mov ebx,offset edges
pass:
 movsx eax,byte ptr [ebx]
 push eax
 fild dword ptr [esp]
 fstp dword ptr [edi+16]
 movsx eax,byte ptr [ebx+1]
 mov [esp],eax
 fild dword ptr [esp]
 fsub dword ptr [0x4e6970]
 fstp dword ptr [edi+20]
 pop eax
 lea edx,[esi+336]
 mov ecx,edi
 call 0x47420
 add ebx,2
 cmp ebx,offset face
 jb pass
 ja geometry
 or dword ptr [edi+32],-1
 jmp pass
edges: .byte -2,0,2,0,0,2,0,-2
face: .byte 0,0
geometry:
 lea ecx,[esi+208]
 call 0x306a0
 mov dword ptr [esi],XS
 mov word ptr [esi+22],0x3f00      # 0.5
 mov edi,[esi+64]
 test edi,edi
 jnz arrows
 mov ecx,0xb30864
 test byte ptr [esi+68],16
 jnz home
 mov ecx,0xb30a58
home:
 call 0x68d70
 # Slight lift so dark jerseys still read against turf.
 mov edx,eax
 and edx,0xfcfcfc
 shr edx,2
 sub eax,edx
 add eax,0x3f3f3f
 mov ebx,offset line
 push 4
 pop edi
 call strip
 jmp done
arrows:
 mov ecx,[esi+68]
 and ecx,7
 call 0x77b50
 push eax
 shr edi,1
 jnc right
 xor byte ptr [esi+3],0x80
 call pair
 xor byte ptr [esi+3],0x80
right:
 pop eax
 shr edi,1
 jnc done
 call pair
done:
 mov esp,ebp
 popad
 ret
# One arm of the arrowhead star in screen space. Outer edge, then colour.
pair:
 pushad
 mov ebx,offset points
 push 6
 pop edi
 push eax
 mov eax,0xff080c13
 call strip
 call strip
 pop eax
 call strip
 or eax,-1
 call strip
 popad
 ret
strip:
 pushad
 mov edi,eax
 push esi
 lea eax,[esi+208]
 push eax
 push 6
 xor ecx,ecx
 xor edx,edx
 call 0x2d2a0
 mov ecx,edi
 call 0x2cbe0
 mov edi,[esp]
vertex:
 cmp ebx,offset points+42
 jne solidcolor
 mov ecx,0xffa7b8cd
 call 0x2cbe0
solidcolor:
 push 0x3f000000
 movsx eax,byte ptr [ebx+1]
 push eax
 fild dword ptr [esp]
 fstp dword ptr [esp]
 movsx eax,byte ptr [ebx]
 push eax
 fild dword ptr [esp]
 fstp dword ptr [esp]
 call 0x2cb50
 add ebx,2
 dec edi
 jnz vertex
 mov [esp+16],ebx
 call 0x2ca00
 popad
 ret
points:
 .byte 71,-14,63,-10,86,0,75,0,71,14,63,10
 .byte 57,-11,50,-7,69,0,60,0,57,11,50,7
 .byte 57,-9,52,-7,66,0,59,0,57,9,52,7
 .byte 71,-12,65,-9,83,0,74,0,71,12,65,9
.section .arrow,"ax"
line: .byte -21,11,21,11,-21,14,21,14

# ECX rows under his feet, never into the scorebar.
floor:
 cvtsi2ss xmm0,ecx
 addss xmm0,[edx+52]
 call lowest
 cvtsi2ss xmm1,ecx
 minss xmm0,xmm1
 movss [edx+52],xmm0
 ret

# Keep both tips inside the inset broadcast field in either aspect.
clamp:
 mov eax,[edx+48]
 .if LEFT
 .error "LEFT is 0"
 .endif
 test eax,eax
 jns positive
 xor eax,eax
positive:
 mov ecx,RIGHT
 cmp eax,ecx
 cmova eax,ecx
 mov [edx+48],eax
 ret

# ECX: the lowest row for the name, above the scorebar also while it stands higher for the league strip:
# LIFTED holds how far, in units of this picture.
# Only the new messages on the field (nfl2k5_caption_look) leave that byte to the strip, the same question as in
# game_ticker.c. With the game's own messages it is part of a letter colour, always 255.
.section .name,"ax"
lowest:
 mov ecx,LOWEST
 cmp byte ptr [MESSAGES],0xe8     # the new ones begin with a call
 jne level
 sub cl,[LIFTED]
level:
 ret
