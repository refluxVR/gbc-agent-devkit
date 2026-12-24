#include <gb/gb.h>
#include <stdint.h>
const unsigned char tile[] = {0x3c,0x3c,0x7e,0x42,0xff,0x81,0xff,0x81,0xff,0x81,0xff,0x81,0x7e,0x42,0x3c,0x3c};
volatile uint8_t player_x;
void main(void) {
 uint8_t x=80,y=72,k;
 set_sprite_data(0,1,tile); set_sprite_tile(0,0); SHOW_SPRITES; DISPLAY_ON;
 while(1){ k=joypad(); if((k&J_LEFT)&&x>8)x--; if((k&J_RIGHT)&&x<160)x++; if((k&J_UP)&&y>16)y--; if((k&J_DOWN)&&y<152)y++; player_x=x; vsync(); move_sprite(0,x,y); }
}
