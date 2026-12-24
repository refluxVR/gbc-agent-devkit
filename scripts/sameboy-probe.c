/* Optional offline probe. Build against SameBoy Core headers and libsameboy. */
#include <gb.h>
#include <stdio.h>
#include <stdlib.h>

static uint32_t pixels[160 * 144];
static unsigned frame, boot_end, vram, oam, first, address, line, mode;

static void quiet(GB_gameboy_t *gb, const char *msg, GB_log_attributes_t attr) {}

static uint32_t rgb(GB_gameboy_t *gb, uint8_t r, uint8_t g, uint8_t b) {
    return (uint32_t)r << 16 | (uint32_t)g << 8 | b;
}

/* Observe the guest's attempted writes. Never change the bus transaction. */
static bool write_hook(GB_gameboy_t *gb, uint16_t addr, uint8_t value) {
    if (addr == 0xff50 && value && !boot_end) boot_end = frame;
    bool video = addr >= 0x8000 && addr < 0xa000;
    bool sprite = addr >= 0xfe00 && addr < 0xfea0;
    if (!boot_end || !(video || sprite)) return true;
    if (!(GB_safe_read_memory(gb, 0xff40) & 0x80)) return true;
    unsigned stat = GB_safe_read_memory(gb, 0xff41) & 3;
    if (stat == 3 || (sprite && stat == 2)) {
        if (video) ++vram;
        else ++oam;
        if (!first) {
            first = frame;
            address = addr;
            line = GB_safe_read_memory(gb, 0xff44);
            mode = stat;
        }
    }
    return true;
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    GB_gameboy_t *gb = GB_init(GB_alloc(), GB_MODEL_CGB_E);
    GB_set_log_callback(gb, quiet);
    GB_set_async_input_callback(gb, NULL);
    GB_set_rgb_encode_callback(gb, rgb);
    GB_set_color_correction_mode(gb, GB_COLOR_CORRECTION_DISABLED);
    GB_set_pixels_output(gb, pixels);
    GB_set_write_memory_callback(gb, write_hook);
    if (GB_load_rom(gb, argv[1]) || GB_load_boot_rom(gb, argv[2])) return 3;
    unsigned frames, keys, capture, id = 0;
    while (scanf("%u %u %u", &frames, &keys, &capture) == 3) {
        if (!frames || frames > 36000 || frame + frames > 1000000 || keys > 255) return 4;
        GB_set_key_mask(gb, keys);
        for (unsigned i = 0; i < frames; ++i) {
            ++frame;
            GB_run_frame(gb);
        }
        if (capture) {
            if (++id > 512) return 5;
            char path[32];
            snprintf(path, sizeof path, "%u.rgb", id);
            FILE *f = fopen(path, "wb");
            if (!f) return 6;
            for (unsigned i = 0; i < 160 * 144; ++i) {
                fputc(pixels[i] >> 16, f);
                fputc(pixels[i] >> 8, f);
                fputc(pixels[i], f);
            }
            if (fclose(f)) return 6;
        }
    }
    GB_free(gb);
    GB_dealloc(gb);
    printf("{\"frames\":%u,\"boot_end\":%u,\"vram\":%u,\"oam\":%u,"
           "\"first\":%u,\"address\":%u,\"ly\":%u,\"mode\":%u}\n",
           frame, boot_end, vram, oam, first, address, line, mode);
    return 0;
}
