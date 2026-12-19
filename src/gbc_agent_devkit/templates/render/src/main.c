#include "render.h"
// Night drive. Hold Left/Right to travel and A to light the horizon.
#define ROW(a,b) a,b
#define FOUR(a,b) ROW(a,b),ROW(a,b),ROW(a,b),ROW(a,b)
#define SOLID(a,b) FOUR(a,b),FOUR(a,b)
static const uint8_t patterns[]={
    SOLID(0,0),
    FOUR(0,0),0x10,0x10,0,0,0,0,0,0,
    SOLID(255,0),
    255,0,201,54,201,54,255,0,255,0,201,54,201,54,255,0,
    SOLID(0,255),
    FOUR(255,0),255,255,255,255,255,0,255,0,
    0,255,0,255,0,255,0,255,0,255,0,255,0,255,0,255,
    FOUR(0,0),0,0,255,255,255,255,0,0
};
static const uint8_t vehicle[]={
    0,0,0,0,0,0,127,0,255,0,255,0,0,102,0,102,
    0,0,60,0,126,0,195,60,129,126,255,0,0,0,0,0,
    0,0,0,0,0,0,24,24,0,0,0,0,0,0,0,0
};
static const palette_color_t dusk[]={RGB(3,4,11),RGB(7,9,17),RGB(16,13,23),RGB(31,24,13)};
static const palette_color_t dawn[]={RGB(10,8,21),RGB(6,6,14),RGB(24,12,18),RGB(31,30,19)};
static const palette_color_t paint[]={0,RGB(31,10,6),RGB(1,2,5),RGB(10,30,31)};
static void column(uint16_t world) {
    uint8_t data[10]={4,2,2,2,2,2,2,2,2,2};
    if ((world&3)<2) data[5]=5;
    if ((world&15)==0) data[1]=7;
    if (world&32) data[9]=4;
    set_bkg_tiles(world&31,8,1,10,data);
}
static void skyline(uint8_t x) {
    uint8_t y,data[8]={0,0,0,0,0,0,0,2};
    if (x%5==0) data[1]=1;
    for (y=3+((x*13u^(x>>1))&3);y<7;++y) data[y]=(x&2)?3:2;
    set_bkg_tiles(x,0,1,8,data);
}
void main(void) {
    uint8_t x,key,light=0,phase=0;
    DISPLAY_OFF;
    set_bkg_data(0,8,patterns);
    set_sprite_data(0,3,vehicle);
    set_sprite_palette(0,1,paint);
    set_bkg_palette(0,1,dusk);
    for(x=0;x<32;++x) {skyline(x);column(x);}
    bands_init();
    SHOW_BKG; SHOW_SPRITES; DISPLAY_ON;
    while(1) {
        key=joypad();
        scroll_world((key&J_RIGHT)?1:(key&J_LEFT)?-1:0,column);
        begin_sprites();
        emit(68,96,0,0); emit(76,96,0,0);
        emit(72+((key&J_RIGHT)?1:0),92,1,0);
        if(key&(J_LEFT|J_RIGHT)) {
            ++phase;
            for(x=0;x<6;++x) emit(61-((phase+x*5)&31),98+(x&3),2,0);
        }
        end_sprites();
        vsync();
        if ((key&J_A)!=light) {
            light=key&J_A;
            set_bkg_palette(0,1,light?dawn:dusk);
        }
    }
}
