#ifndef RENDER_H
#define RENDER_H
#include <gb/gb.h>
#include <gb/cgb.h>

// Split inside a solid horizon strip. Both callbacks are installed once.
static volatile uint8_t far_scroll, near_scroll;
static void horizon(void) { SCX_REG = near_scroll; }
static void sky(void) { SCX_REG = far_scroll; }
static void bands_init(void) {
    CRITICAL {
        add_VBL(sky);
        add_LCD(horizon);
        LYC_REG = 60;
        STAT_REG = STATF_LYC;
        set_interrupts(VBL_IFLAG | LCD_IFLAG);
    }
}

// 8x8 sprites only. Count both touched bands conservatively.
static uint8_t occupancy[19], used, dropped, previous;
static void begin_sprites(void) {
    uint8_t n;
    for (n=0;n!=19;++n) occupancy[n]=0;
    used=dropped=0;
}
static void emit(uint8_t x,uint8_t y,uint8_t tile,uint8_t palette) {
    uint8_t first=y>>3, last=(y+7u)>>3;
    if (x>=160 || y>=144 || used==40 || occupancy[first]>=10 || occupancy[last]>=10) {
        ++dropped;
        return;
    }
    ++occupancy[first];
    if (last!=first) ++occupancy[last];
    set_sprite_tile(used,tile);
    set_sprite_prop(used,palette);
    move_sprite(used,x+8,y+16);
    ++used;
}
static void end_sprites(void) {
    while (previous>used) hide_sprite(--previous);
    previous=used;
}

// Camera moves at most one column per frame. Keep a column of lookahead.
static uint16_t camera;
static void scroll_world(int8_t dx,void (*fill)(uint16_t)) {
    uint16_t old=camera>>3;
    if (dx>0 && camera<4080) camera+=2;
    if (dx<0 && camera>0) camera-=2;
    if ((camera>>3)>old) fill(old+22);
    if ((camera>>3)<old) fill(old-1);
    far_scroll=(uint8_t)(camera>>2);
    near_scroll=(uint8_t)camera;
}
#endif
