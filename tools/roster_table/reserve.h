// Between reserve_facts.c (what is so) and reserve.c (how it looks).
#ifndef RESERVE_H
#define RESERVE_H
typedef struct { unsigned page, club, user, pick, top, men, most, returns, returns_most, squad_most; } ReserveNow;
typedef struct { unsigned weeks; int missed; unsigned can, salary; unsigned short back[16]; unsigned plays; } ReserveRow;     // missed -1 = not on injured reserve; plays: hurt, but not out
unsigned reserve_men(unsigned page, unsigned *men);                      // up to 65
void reserve_now(ReserveNow *now);
void reserve_row(unsigned page, unsigned i, ReserveRow *row);
void reserve_line(unsigned page, unsigned i, unsigned short *text);
#endif
