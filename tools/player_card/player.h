// One or two live 3D players on a full screen page: the game's own model, uniform, number, name and gear.
// USA Xbox, SSE1/MMX only. Only where no game is loaded: in a game the 22 players own this engine, and every call here does nothing.
//
//   player_show(man, team)   every frame, or once: one man in his club's home uniform. Never waits.
//   player_frame(dt)         once a frame (update event): loads what is due, moves him, reads nothing from the pad
//   player_draw(&place)      after everything that lies behind him; draws nothing until he is ready
//   player_stop()            on EVERY way out of the page, also before a game starts
// Two men of two clubs:
//   player_put(side, man, team, kit)   side 0 and 1, kit = style 0 to 14, + PLAYER_AWAY for the road uniform. Another style
//                                      or club loads while everybody stands: he keeps his old uniform until the new one is
//                                      there (another club: he is gone until then), the other man is not touched.
//   player_draw_side(side, &place)     each one with his own place and turn
// The card is player_put(0, man, team, 0) and player_draw_side(0, place); nothing else is different with one man.
#ifndef PLAYER_H
#define PLAYER_H
#include "menu.h"
typedef struct {
  Area window;           // pixels of the measure sheet; he is cut off at its edges
  float foot;            // y of his soles
  float height;          // pixels from the soles to the top of a helmet of a man of 6 feet 2
  float middle;          // x of his middle
  float turn;            // turned to the right by this much, radians (added to player_pose.yaw)
} Place;
typedef struct {
  float yaw;             // turned to the right by this much, radians
  U bare;                // 1 = without his helmet (his own head is loaded when first wanted)
  U moving;              // 0 = one still moment, 1 = the animation runs
  U state;               // read only: 0 nobody, 1 loading, 2 ready (the man of side 0)
  U here[2];             // read only: the man of this side stands there
} Pose;
extern Pose player_pose;
#define GAME_LOADED() (V(0xa83a10) || CALL0(0x64be0))
void player_show(U man, U team);
void player_frame(float dt);
void player_draw(const Place *p);
void player_stop(void);
#define PLAYER_AWAY 0x100
void player_put(U side, U man, U team, U kit);
void player_draw_side(U side, const Place *p);
#endif
