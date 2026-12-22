// Perspective and input probe: eight corners and twelve edge midpoints.
// Left/right rotate around Y. Hold A for a square-wave cue.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>

static const int8_t sine[64] = {
    0,3,6,9,12,15,18,20,23,25,27,28,30,31,31,32,
    32,32,31,31,30,28,27,25,23,20,18,15,12,9,6,3,
    0,-3,-6,-9,-12,-15,-18,-20,-23,-25,-27,-28,-30,-31,-31,-32,
    -32,-32,-31,-31,-30,-28,-27,-25,-23,-20,-18,-15,-12,-9,-6,-3
};
// Q5 perspective factors, 32 * 128 / (128 + depth), in four-unit bins.
static const uint8_t scale[33] = {
    64,60,57,54,51,49,47,45,43,41,39,38,37,35,34,33,32,
    31,30,29,28,28,27,26,26,25,24,23,23,22,22,21,21
};
static const uint8_t tiles[] = {
    0,0,24,24,60,36,126,66,126,66,60,36,24,24,0,0,
    0,0,0,0,0,0,24,0,24,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,126,0,126,126,126,0,0,0,0,0,0,0
};
static const palette_color_t colors[] = {
    RGB(1,2,6), RGB(4,24,27), RGB(30,10,2), RGB(31,27,10)
};

static void project(uint8_t angle) {
    int8_t s = sine[angle], c = sine[(angle + 16) & 63];
    int8_t x[8] = {c+s, s-c, -c-s, c-s, c, s, -c, -s};
    int8_t z[8] = {c-s, c+s, s-c, -c-s, -s, c, s, -c};
    uint8_t id = 0;
    for (int8_t y = -1; y <= 1; ++y) {
        for (uint8_t i = 0; i < (y ? 8 : 4); ++i) {
            int16_t depth = z[i] + 8*y;
            uint8_t k = scale[(depth + 64) >> 2];
            int16_t vertical = 31*y - (z[i] >> 2);
            // Screen center (80,78), adjusted for 8x8 OAM coordinates.
            move_sprite(id++, 84 + (((int16_t)x[i] * k) >> 5),
                        90 + ((vertical * k) >> 5));
        }
    }
}

void main(void) {
    uint8_t angle = 0, previous = 0;
    DISPLAY_OFF;
    set_bkg_palette(0,1,colors);
    set_sprite_palette(0,1,colors);
    set_sprite_data(0,2,tiles);
    set_bkg_data(2,2,tiles+32);
    fill_bkg_rect(0,0,20,18,2);
    fill_bkg_rect(2,0,16,1,3);
    for (uint8_t i=0; i<20; ++i)
        set_sprite_tile(i, (i>=4 && i<8) || i>=16);
    NR52_REG=0x80;
    NR50_REG=0x77;
    NR51_REG=0x22;
    NR22_REG=0;
    SHOW_BKG; SHOW_SPRITES; DISPLAY_ON;
    while (1) {
        uint8_t key=joypad();
        if (key & J_RIGHT) angle=(angle+1)&63;
        if (key & J_LEFT) angle=(angle+63)&63;
        if ((key ^ previous) & J_A) {
            if (key & J_A) {
                NR21_REG=0x80;
                NR22_REG=0x80;
                NR23_REG=0x06;
                NR24_REG=0x87;
            } else NR22_REG=0;
        }
        previous=key;
        project(angle);
        vsync();
    }
}
