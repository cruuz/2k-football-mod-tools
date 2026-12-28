// For the other draft pages (0 list, 1 stage, 2 needs, 3 targets). In phone.c.
//   W left[32], right[48], wait[24];  U club = draft_words(left, right, wait);
//   Page p = {title, club, right, *wait ? wait : 0, flags, left};   ... page() ... draft_buttons(); prompt(B_A, ...); page_end();
U draft_words(W *left, W *right, W *wait);
void draft_buttons(void);                          // X, Y, START, B; everything else is the page's own
