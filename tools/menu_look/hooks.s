.intel_syntax noprefix
.code32
.text
# Ways from the game's own code into pages.c; only linked together with it. The core doesn't need them.
# The game's two print functions, 0xF1C70 (style, text) and 0xF1C80 (style, printed words): while one of our cells
# draws itself the words come to us, otherwise the game goes on as before.
.globl print_1
print_1:
 cmp dword ptr [pages_state],0
 jne cell_print
 push 0
 push 0xf00d0
 push 0xf1c77
 ret
.globl print_2
print_2:
 cmp dword ptr [pages_state],0
 jne cell_print
 push 0
 push 0xf00d0
 push 0xf1c87
 ret

# (table, column) -> width in st(0); 0x170AB0 wants the table in ESI and takes the column off the stack.
.globl column_width
column_width:
 push esi
 mov esi,[esp+8]
 push dword ptr [esp+12]
 call 0x170ab0
 pop esi
 ret
.globl table_layout
table_layout:
 push esi
 mov esi,[esp+8]
 call 0x172120
 pop esi
 ret

# In place of the call at 0x6E70A (first pass of a menu page, inside 0x6E6E0, whose return address stands at ebp + 4).
.globl first_pass
first_pass:
 push ecx
 push edx
 call watch
 mov ecx,[ebp+4]
 mov edx,[esp+4]
 call side_fields
 pop edx
 pop ecx
 push 0x6e4e0
 ret
 .comm ticker_state,512,16          # league_ticker/ticker.c

# The game's 0x6C080 (menu): the moving wallpaper of 2004, 660,000 instructions a picture. Not where a page of ours covers it.
.globl wallpaper
wallpaper:
 test ecx,ecx
 jz 1f
 cmp dword ptr [hidden],0
 jne 1f
 mov eax,[ecx+0x100]
 push 0x6c08a
1:
 ret

# The picture the game shows of itself while weeks are simulated (0x177990: ecx words, edx page, one word: may be stopped).
# In place of the call at 0x1779A5 (words into the message bar), of the bar itself (0x177A3B) and of "Stop Sim" (0x177A4D).
.globl sim_text, sim_bar
sim_text:
 mov [sim_words],edx
 push 0x177830
 ret
sim_bar:
 mov ecx,ebx
 mov edx,[ebp+8]
 jmp sim_band

# 1 = the eleven pages with a play beside the list are ours, 0 = they keep the game's own page (PLAY_PAGES, nfl2k5_menu_look.py).
.globl play_pages
.balign 4
play_pages: .long 1

# In place of the old art of Team Stats and Player Stats (score table, helmets, frame).
.globl nothing
nothing:
 ret

# In place of the call at 0x6E720 (last pass): after it nobody keeps words any more.
.globl last_pass
last_pass:
 push dword ptr [esp+4]
 mov eax,0x6e4e0
 call eax
 mov dword ptr [pages_state],0
 mov dword ptr [hidden],0
 ret 4

# The game's 0x6E260 (menu, player, team, x, y, height): the three chips. On a page of ours the player goes to his box.
.globl chips
chips:
 cmp dword ptr [pages_state],2
 jne 1f
 mov ecx,edx
 mov edx,[esp+4]
 call keep_man
 ret 0x10
1:
 mov eax,[esp+0x10]
 push 1
 push 0x6e266
 ret

# The three filled bars of the combine's old part (0x6BBE0: colour, depth, x, y, width, height, turn). They lie nearer than our
# page: two red lines through the table (mnf2b, 12/25). While a page of ours keeps the old words they stay away.
.globl old_bar
old_bar:
 cmp dword ptr [pages_state],2
 jne 1f
 ret 0x14
1:
 push 0x6bbe0
 ret

# (menu) -> 1 if A or Y does something on the row the cursor is on. The game's own tests take the menu in EAX.
.globl acts_a
acts_a:
 mov eax,ecx
 push 0x27c660
 ret
.globl acts_y
acts_y:
 mov eax,ecx
 push 0x27c710
 ret
