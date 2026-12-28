.intel_syntax noprefix
.code32
# b81 stream-franchise I06 (review D3): the Injuries screen reads an older save's undiagnosed IR man as diagnosed.
#
# Retail's Injuries screen names an injury from two fields of the player record: +0x20 bit 30 ("evaluated by the
# training staff") and +0x28 bits 0..9 (the 2K5 injury type, looked up by 0xE66B0). Beta 81 previews placed
# opening-day IR players with neither (nflverse names a body part, not a 2K5 diagnosis), so the screen said "Being
# looked at by the training staff" (0xE66F0), "Healthy" (0x13E4C0) and a blank duration (0x13E550). The roster refresh
# and the IR placement now write a diagnosis, but a save is never rewritten when it is loaded (a signed franchise
# round trip keeps every player byte), so a franchise saved on a preview keeps those records. This code changes what
# the screen READS for exactly that record and writes nothing:
#
# - injury_seen: 0xE66F0's first 8 bytes (mov eax,[ecx+0x20]; test eax,0x40000000) jump here. A man without bit 30
#   who is injured (bit 31) AND on injured reserve (0x247110, the IR owner's ir_find) takes retail's "evaluated" path
#   (0xE6713: the injury name); everyone else goes on exactly as retail (0xE66FA). A man hurt in today's game and not
#   on IR still reads "Being looked at by the training staff".
# - injury_type: two of the screen's three diagnosis lookups (0x13E4C3 status, 0x13E581 duration; each "call 0xE66B0")
#   call here, never the name (0xE66D0): a man without a stored injury reads "Undisclosed", not a made-up injury.
#   It returns 0xE66B0's entry; only when that is none, the man is injured, +0x28 holds no type at all and
#   he is on injured reserve, it returns the entry of the generic always-Out type (18, 20) that the IR placement writes
#   (tools/injured_reserve/runtime.c diagnose()), through the same table lookup 0x13E270.
#
# ECX = the player at both entries (as retail). Game routines are called through EAX; exits to retail are push/ret,
# so the bytes are position independent. The owner (nfl2k5_front_office_delegation) embeds them.
.text
injury_seen:
 mov eax,dword ptr [ecx+0x20]
 test eax,0x40000000
 jnz seen_evaluated
 test eax,eax
 jns seen_retail
 call on_reserve
 mov eax,dword ptr [ecx+0x20]
 jnz seen_evaluated
seen_retail:
 push 0xe66fa
 ret
seen_evaluated:
 push 0xe6713
 ret

injury_type:
 push ecx
 mov eax,0xe66b0
 call eax
 pop ecx
 test eax,eax
 jnz type_done
 test byte ptr [ecx+0x23],0x80
 jz type_done
 test word ptr [ecx+0x28],0x3ff
 jnz type_none
 call on_reserve
 jz type_done
 mov ecx,18
 mov edx,20
 mov eax,0x13e270
 jmp eax
type_none:
 xor eax,eax
type_done:
 ret

# ECX = player. EAX = 0x247110(ECX, 0) (1: on injured reserve) and ZF from it; ECX and EDX are kept.
on_reserve:
 push ecx
 push edx
 xor edx,edx
 mov eax,0x247110
 call eax
 pop edx
 pop ecx
 test eax,eax
 ret
