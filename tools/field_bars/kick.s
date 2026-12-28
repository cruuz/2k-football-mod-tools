.intel_syntax noprefix
.equ matrix,0xb72760
.equ text,0xb727a0
# Replace identity construction with the same diagonal matrix.
.section .setup,"ax"
 push 8
 pop ecx
 lea esi,[esp+0x2b0]
 lea edi,[esp+0x60]
 rep movsd
 lea edi,[esp+0x10]
 xor eax,eax
 mov cl,18
 rep stosd
 mov eax,0x3f800000
 mov [esp+0x4c],eax
 mov [esp+0x10],eax
 mov [esp+0x24],eax
 mov [esp+0x38],eax
 push 0xbf800000
 push 0xbf800000
 push SCALE
 lea eax,[esp+0x1c]
 jmp 0xbab3b
fmt: .short 37,100,32,77,80,72,0
calm: .short 78,79,32,87,73,78,68,0

.section .setup2,"ax"
 # Reuse first half of old 128-byte wind text object as FONT 7 transform.
 lea esi,[esp+16]
 mov edi,matrix
 push 16
 pop ecx
 rep movsd
 mov dword ptr [edi-64],WIDTH
 mov dword ptr [edi-44],0x3f000000
 mov dword ptr [edi-24],0x3f800000
 fld dword ptr [edi-12]
 fadd dword ptr [0x4e6970]
 fstp dword ptr [edi-12]
 mov [edi-8],ebx
 pop edi
 pop esi
 pop ebx
 push 1
 pop eax
 mov [0xb72690],eax
 leave
 ret
# Tint only the middle disc, after sampling all original animations.
meter:
 mov ecx,0xb30864
 cmp dword ptr [0xe60280],0xe5fc20
 je home
 mov ecx,0xb30a58
home:
 call 0x68d70
 mov ecx,[0xb7274c]
 mov [ecx+0x3e8],eax
 jmp 0x2de60
windtext:
 pushad
 mov esi,esp
 and esp,-16
 add esp,-128
 mov edi,esp
 mov ecx,edi
 call 0x46920
 mov eax,[0xa90ee8]
 test eax,eax
 jz done
 mov [edi],eax
 mov dword ptr [edi+96],matrix
 mov byte ptr [edi+100],3
 jmp finish

.section .wind,"ax"
wind:
 lea ecx,[esp+4]
 push ecx
 push offset fmt
 push 16
 pop edx
 lea ecx,[esp+16]
 mov [esp+12],eax
 call 0x4a410
 mov ecx,[0xb72750]
 push dword ptr [esp]
 call 0x2f010
 mov ecx,[0xb72750]
 call 0x2de60
 lea edx,[esp+8]
 jmp show
quiet:
 mov edx,offset calm
show:
 call windtext
 .byte 0xeb, 99-(.+1-wind)
finish:
 mov dword ptr [edi+24],0x41a00000
 mov dword ptr [edi+20],0xc1a00000
 mov edx,[esi+20]
 mov ecx,edi
 call 0x47420
done:
 mov esp,esi
 popad
 ret
.section .gate,"ax"
 jne quiet
.section .draw,"ax"
 call meter

# Undo the miniature field's 20-degree foreshortening on the arrow only.
# Direction and sampler input are unchanged. Match horizontal reach at 4:3.
.section .flat,"ax"
 mov dword ptr [esp+0x48],0x42ae0000
 mov dword ptr [esp+0x24],0xc03b2000
 mov eax,[0xb72750]
 mov ecx,[eax+0x28]
 lea edx,[esp+0x10]
 push edx
 call 0x21960
 push 64
 pop edx
 call 0xba150
