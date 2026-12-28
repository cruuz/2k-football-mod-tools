/* beta-81 stream-ui-text I13: SportsCenter re-signing speech totals in real dollars.
 *
 * The economy keeps contracts in game $1,000 units and multiplies by 4 only in the visual formatter (0x31E580), so
 * the re-signing graphic reads "$146.80M" while Wingo's getters still read the raw 36,700. These four retail getters
 * (called only from the script at 0x73C80) feed speech keys 0xC771/0xC772 (total whole/tenths) and 0xC773/0xC774
 * (bonus whole/tenths). Each copy scales its numerator by four before the divide, so the tenths digit stays exact
 * (36.7 -> 146.8, not 144 + .28). The sign corrections go away: every input is an unsigned 16-bit word times a nibble
 * (or ten), far below 2^31.
 */
        .text
        .org 0
        .globl total_whole
total_whole:
        movl 0xB3C1B4, %ecx
        testl %ecx, %ecx
        je 1f
        call 0xE5FE0
        shll $2, %eax
        movl %eax, %ecx
        movl $0x10624DD3, %eax
        imull %ecx
        movl %edx, %eax
        sarl $6, %eax
        ret
1:      movl $1, %eax
        ret

        .org 0x30
        .globl total_tenths
total_tenths:
        movl 0xB3C1B4, %ecx
        testl %ecx, %ecx
        je 1f
        call 0xE5FE0
        shll $2, %eax
        cltd
        movl $1000, %ecx
        idivl %ecx
        movl $0x51EB851F, %eax
        imull %edx
        sarl $5, %edx
        movl $10, %eax
        testl %edx, %edx
        je 1f
        movl %edx, %eax
1:      ret

        .org 0x70
        .globl bonus_whole
bonus_whole:
        movl 0xB3C1B4, %eax
        testl %eax, %eax
        je 1f
        movl 0x24(%eax), %edx
        movzwl 0xa(%eax), %ecx
        pushl %esi
        movl %edx, %esi
        shrl $0x18, %esi
        shrl $0x14, %edx
        andl $0xf, %esi
        pushl %esi
        andl $0xf, %edx
        call 0xE6020
        movl %eax, %ecx
        imull %esi, %ecx
        shll $2, %ecx
        movl $0x10624DD3, %eax
        imull %ecx
        movl %edx, %eax
        sarl $6, %eax
        popl %esi
        ret
1:      movl $1, %eax
        ret

        .org 0xC0
        .globl bonus_tenths
bonus_tenths:
        movl 0xB3C1B4, %eax
        testl %eax, %eax
        je 1f
        movl 0x24(%eax), %edx
        movzwl 0xa(%eax), %ecx
        pushl %esi
        movl %edx, %esi
        shrl $0x18, %esi
        shrl $0x14, %edx
        andl $0xf, %esi
        pushl %esi
        andl $0xf, %edx
        call 0xE6020
        imull %esi, %eax
        shll $2, %eax
        cltd
        movl $1000, %ecx
        idivl %ecx
        movl $0x51EB851F, %eax
        popl %esi
        imull %edx
        sarl $5, %edx
        movl $10, %eax
        testl %edx, %edx
        je 1f
        movl %edx, %eax
1:      ret
