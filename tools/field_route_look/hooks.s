.intel_syntax noprefix
.text
# Diagram path restores entry flags, tail calls with untouched args.
.macro hook name,target,body
.global \name
\name:
 pushfd
 cmp DWORD PTR [0xbdfbe4],0
 je \body
 popfd
 push \target
 ret
.endm
hook chain,0x181940,collect
hook line,0x164ac0,record
hook dash,0x164880,record
hook arrow,0x164cb0,record
hook zone,0x164c00,record
hook turn,0x164e80,record
hook roll,0x165000,record
hook sweep,0x165050,record

# 181940 takes EAX, ESI and one pen pointer. Preserve its actual
# return state around the delayed strip submission. Slots never share pens.
collect:
 push DWORD PTR [scratch]
 sub esp,1024
 mov [scratch],esp
 mov DWORD PTR [esp],0
 push DWORD PTR [esp+1036]
 mov eax,-1
 mov ecx,0x181940
 call ecx
 pushfd
 pushad
 mov ebp,esp
 and esp,-16
 sub esp,512
 fxsave [esp]
 fninit
 mov eax,[scratch]
 mov edx,esi
 call flush
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 lea esp,[esp+1024]
 pop DWORD PTR [scratch]
 lea esp,[esp+4]
 ret 4

record:
 pushad
 mov ebp,esp
 and esp,-16
 sub esp,512
 fxsave [esp]
 fninit
 mov eax,ebp
 call capture
 fxrstor [esp]
 mov esp,ebp
 mov eax,[ebp+36]
 cmp eax,0x180798
 je twelve
 cmp eax,0x1807d8
 je twelve
 cmp eax,0x180716
 je eight
 cmp eax,0x180756
 je eight
 cmp eax,0x165a90
 je eight
 popad
 popfd
 ret
eight:
 popad
 popfd
 ret 8
twelve:
 popad
 popfd
 ret 12

.global begin
begin:
 push 0
 push 0xbd9380
 push 6
 xor ecx,ecx
 xor edx,edx
 mov eax,0x2d2a0
 call eax
 ret
.section .note.GNU-stack,"",@progbits
.section .rodata
.global clubs
clubs:
.include "clubs.inc"
.byte 0

.text
# 985B0 already tested behind, same end and within 20 yards laterally.
# Suppress BOTH the depth prepass and translucent copy during pre-snap
# art. Far post, ordinary play, kicks and shadow have separate paths.
.global foreground
foreground:
 pushfd
 push eax
 mov eax,[0xe602b8]
 sub eax,12
 cmp eax,1
 ja show
 mov eax,[0xe60260]
 or eax,[0xe60264]
 jz show
 pop eax
 popfd
 ret
show:
 pop eax
 popfd
 push 0x21860
 ret
