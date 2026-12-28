/* First Person Football in MyCareer (b82).
 *
 * The game's own First Person follows the ball: before a designed run the eyes are the runner's (0x7B9E0), and with every
 * change of the man under the stick they move on, with a blink (0x7D4A0). MyPlayer never changes bodies. So in a career
 * the eyes are always his, and while he is not on the field the game has its normal camera.
 *
 * home_eyes runs before each frame of the helmet view (0x7DB80, which only runs with the setting on). 0xB5EAC0 is the man
 * whose eyes it is, 0x7A230 sets him and his helmet, 0xB5F484 is "normal view": 0 no, 1 the left stick's choice; 2 is
 * ours, because he is on the bench. 0xA5B20 changes the camera (6 First Person) and with it the options that camera
 * clears. The view changes only before the snap (phases up to 13), never while a play runs or in a replay. At a quarter's end
 * (21) the scene from inside a helmet looks through a team mate's eyes (0x89930): in a career through his. Answer 0: leave the
 * stick alone, he is not on the field. After a play his body may get another place in the list (extra point): the eyes go with
 * him, but in a replay (0xB60A90, set and cleared by the replay system) they stay. 0xB5EB20 is no mark for that: it is 1 after most
 * plays while the screen still shows his own helmet. */
u32 home_eyes(void) {
    u32 p=mode_unit_present(),normal=G(0xb5f484),phase=G(0xe602b8),ready;
    if(!inline_active()) { S(24)=0; return 1; }   /* a career that was left keeps its phase word, and 0x7D832 asks only that */
    if(phase>14 && phase!=21 && G(0xb60a90)) return p;
    if(p && G(0xb5eac0)!=p) CALL1(0x7a230,p);
    if(phase<14 && normal==(p?2:0)) {
        G(0xb5f484)=p?0:2;
        /* 0xA5B20 also makes the play call windows anew (0xABF60, asked by 0xB665E0): an open one would be gone, its lock on
         * the controller would stay, and nobody could call a play until the delay of game. An open window stays as it is */
        ready=G(0xb665e0);
        if(G(0xb70b2c)|G(0xb71840)) G(0xb665e0)=0;
        CALL2(0xa5b20,p?6:S(36),1);
        G(0xb665e0)=ready;
    }
    return p;
}
