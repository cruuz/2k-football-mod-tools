// What a creator page shows. Plain data: the MyCareer half (career.c) is built with that module's own headers.
#ifndef CREATE_VIEW_H
#define CREATE_VIEW_H
#ifndef MENU_LOOK_H
typedef unsigned U;
typedef unsigned short W;
typedef const W *Text;
#endif
typedef struct { Text name, value, note; U off; } Line;          // off: 1 = can't be used now, 2 = matters less for his position
typedef struct { Text name; int value, mark; } Rate;             // mark: 1 a strength of this type, -1 a weakness
typedef struct {
  Text title, sub, hint, body;             // body: height and weight, over the ratings
  Text first, last, facts;                 // name block over the lines, only where they leave room; last = 0: none
  Text held, white;                        // on his card: the holder (position), the white capsule (overall)
  U team;                                  // whose uniform he wears here; 0 = ESPN red, no mark
  const Text *tabs; U tab_count, tab;
  U triggers;                              // 1 = the triggers turn the tabs; 0 = the tabs are steps, done from left to right
  const Line *lines; U count, cursor;
  U choose;                                // 1 = left and right change the chosen line's value (arrows beside it)
  const Rate *rates; U rate_count; int overall;
  const Text *others; U other_count; Text other_head; const Text *other_notes;             // a second, quiet list: what waits behind the chosen line
  Text kind;                               // ratings page: the player type; overall stands beside it
  U wide;                                  // the line under the tabs runs over the whole picture
  U columns;                               // 2 = the lines stand in two columns (all 27 ratings on one page)
  // faces: tiles 6 across; draw = the game's own small photo
  const Line *filters; U filter_count, filter_at;                // filter_at >= filter_count: the cursor is in the faces
  U faces, face, (*face_picture)(U n);
} View;
extern struct { float wide, high; unsigned typing; } room_state;       // typing: the keyboard is open over the page
#endif
