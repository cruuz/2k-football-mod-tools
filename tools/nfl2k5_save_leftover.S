/* The reader of a save's name file (SaveMeta.xbx), from 0x37903E to its end. Build: as --32 -o l.o nfl2k5_save_leftover.S
 * ld -m elf_i386 -Ttext=0x37903E --oformat=binary -o l.bin l.o
 * in: eax = the handle of the file (-1: not opened), esi = 0, [ebp+12] = the save's name; 256 bytes of room below the two
 * saved registers. out: eax = 0 this save, 1 another save's name, -1 no name although nothing failed, else the error.
 * The second part, setting the folder aside, is built with --defsym ASIDE=1 and -Ttext=0x2900D1 (seven gaps of 15 bytes; the
 * RET between them stays): XCreateSaveGame jumps there from 0x379210 (E9) with the flags of "test ebx,ebx" (ebx = eax = the
 * answer above). [ebp-0x128] = the folder's path, edi = its length, [ebp-0x258] = 304 bytes that are free until 0x3792BF. */
.intel_syntax noprefix
.code32
.global _start
_start:
.ifndef ASIDE
 mov edi,eax
 dec esi
 inc eax
 je fail
 push 1
 push edi
 call 0x378d51
 lea eax,[esp+8]
 push 0x80
 push eax
 push 0x58e0c8
 push edi
 call 0x378d99
 test eax,eax
 je close
 push dword ptr [ebp+0xc]
 lea eax,[esp+0xc]
 push eax
 call 0x37387a
 pop ecx
 pop ecx
 and eax,1
 xchg esi,eax
close: push edi
 call 0x1a69f
 test esi,esi
 jns out
fail: call 0x1a712
 cmp eax,0xb7
 je out
 test eax,eax
 je out
 xchg esi,eax
out: pop edi
 mov eax,esi
 pop esi
 leave
 ret 8
.else
next: inc byte ptr [ebx+edi-1]      /* the last digit of the folder's name: G, H, ... Z; a save's own folder has 0-9 and A-F */
 cmp byte ptr [ebx+edi-1],'Z'
 ja refuse
 jmp move
 .org 15
 ret
move: push ebx
 push esi
 call 0x20225                       /* MoveFile(old, new): one rename; never onto a name that exists */
 test eax,eax
 jz next
 jmp made
 .org 31
 ret
made: and dword ptr [ebp+20],0      /* the flags of the save: overwritten with the error 183 on the way here */
 jmp 0x379194                       /* the name is free: XCreateSaveGame from its start */
 .org 47
 ret
refuse: push 0x52                   /* as before: refused, nothing was touched */
 pop eax
 jmp 0x379209
 .org 63
 ret
.org 0x2949E1-0x2900D1
 jns 0x379209                       /* another save's name, or an error: XCreateSaveGame returns it */
 lea ebx,[ebp-0x258]
 jmp copy
 .org 0x2949F0-0x2900D1
 ret
copy: lea esi,[ebp-0x128]
 push edi
 push esi
 mov edi,ebx
 push 0x4b
 jmp copy2
 .org 0x294A00-0x2900D1
 ret
copy2: pop ecx
 rep movsd
 pop esi
 pop edi
 mov byte ptr [ebx+edi-1],'F'
 jmp next
.endif
