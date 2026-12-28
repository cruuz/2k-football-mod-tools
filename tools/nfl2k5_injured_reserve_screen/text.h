/* Shared, word for word, with the wide pages of tools/roster_table/reserve_facts.c, which show the same men and numbers. Words and numbers. */
SHARED u16 *FC put_text(u16 *out, const u16 *text, u32 limit) {
    if (text)
        for (; *text && limit; text++, limit--)
            *out++ = (u16)(*text >= 'a' && *text <= 'z' ? *text - 32 : *text);
    *out = 0;
    return out;
}

SHARED u16 *FC put(u16 *out, const char *text) {
    while (*text)
        *out++ = (u16)(u8)*text++;
    *out = 0;
    return out;
}

SHARED u16 *FC put_uint(u16 *out, u32 value) {
    if (value > 999)
        value = 999;
    if (value >= 100)
        *out++ = (u16)('0' + value / 100);
    if (value >= 10)
        *out++ = (u16)('0' + value / 10 % 10);
    *out++ = (u16)('0' + value % 10);
    *out = 0;
    return out;
}

SHARED u16 *FC put_count(u16 *out, u32 n, const char *one, const char *more) {
    out = put_uint(out, n);
    return put(out, n == 1 ? one : more);
}
