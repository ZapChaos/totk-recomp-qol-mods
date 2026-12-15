#include "qol.h"
#include "values.h"
#include <stdbool.h>
#include <stddef.h>

/* TotK 1.4.3, build 277178B7DBA1B6D4. All offsets below are for this main. */
#define MAIN_BASE UINT64_C(0x7000000000)
typedef uint32_t (*ScreenName)(uint64_t screen);

typedef struct {
    uint32_t draw_return, grid_return, quick_return;
    uint16_t frame, handle;
    uint8_t type;
} Builder;

static const Builder builders[] = {
    {0x20927d4, 0x20c32e4, 0x20c76f0, 0x170, 0x88, 0}, /* weapon */
    {0x2093fc8, 0x20c32b4, 0x20c7458, 0x110, 0x30, 1}, /* bow */
    {0x2094670, 0x20c32cc, 0x20c71c8, 0x120, 0x38, 3}, /* shield */
};

static uint64_t pointer_at(uint64_t address) {
    uint64_t ptr;
    __builtin_memcpy(&ptr, (const void *)address, sizeof ptr);
    return ptr;
}

static bool read_card(const QolContext *ctx, int *remaining, int *maximum) {
    const Builder *b = NULL;
    for (size_t i = 0; i < sizeof builders / sizeof builders[0]; ++i) {
        if (ctx->x[30] == MAIN_BASE + builders[i].draw_return) {
            b = &builders[i];
            break;
        }
    }
    if (!b || !ctx->sp || ctx->x[2] != ctx->sp + b->handle + 16) return false;
    uint64_t frame = ctx->sp + b->frame;
    uint64_t caller = pointer_at(frame - 0x58); /* builder's saved LR */
    if (caller == MAIN_BASE + b->grid_return) {
        /* The grid also serves shops. Its saved x21 identifies Pouch_00. */
        uint64_t screen = pointer_at(frame - 0x18);
        ScreenName screen_name = (ScreenName)(MAIN_BASE + 0x28ffdc4);
        if (!screen || screen_name(screen) != 0xef4dd7ae) return false;
    } else if (caller != MAIN_BASE + b->quick_return || *(uint8_t *)(frame + 0x31) > 1) {
        return false; /* 0 is treasure overflow, 1 is regular quick-select. */
    }
    /* The builder has already resolved the real slot into its handle.
       Empty descriptors have a blank name and may lack a valid handle. */
    return durability_values(b->type, ctx->sp + b->handle, pointer_at(ctx->x[2]), remaining, maximum);
}

enum { LINK = 8, PARENT = 0x18, CHILDREN = 0x20, WIDTH = 0x50, FLAGS = 0x58, NAME = 0xb0 };

static bool named(uint64_t pane, const char *name) {
    const char *p = (const char *)(pane + NAME);
    for (int i = 0; i < 24; ++i) {
        if (p[i] != name[i]) return false;
        if (!name[i]) return true;
    }
    return false;
}

/* nn::ui2d::Pane owns an intrusive list. Follow only verified parent links
   in the current layout, never cached pointers from a previous binding. */
static uint64_t find_pane(uint64_t pane, const char *name, int depth) {
    if (!pane || (pane & 7)) return 0;
    if (named(pane, name)) return pane;
    if (!depth) return 0;
    uint64_t head = pane + CHILDREN, link = pointer_at(head);
    for (int i = 0; link != head && i < 100; ++i) {
        if (link <= LINK || (link & 7)) return 0;
        uint64_t child = link - LINK;
        if (pointer_at(child + PARENT) != pane) return 0;
        uint64_t found = find_pane(child, name, depth - 1);
        if (found) return found;
        link = pointer_at(link);
    }
    return 0;
}

static void show(uint64_t pane, bool visible) {
    uint8_t *flags = (uint8_t *)(pane + FLAGS);
    *flags = (*flags & ~1u) | visible;
}

static void paint(uint64_t card, int remaining, int maximum) {
    uint64_t layout = card ? pointer_at(card + 0x20) : 0;
    if (!layout) return;
    uint64_t born = find_pane(pointer_at(layout + 0x18), "N_Born_00", 6);
    if (!born) return;
    uint64_t track = find_pane(born, "P_DuraTrack", 1);
    uint64_t normal = find_pane(born, "P_DuraFill", 1);
    uint64_t low = find_pane(born, "P_DuraLow", 1);
    if (!track || !normal || !low) return;
    bool valid = maximum > 0 && remaining >= 0;
    bool amber = (int64_t)remaining * 5 <= maximum;
    show(track, valid);
    show(normal, valid && remaining > 0 && !amber);
    show(low, valid && remaining > 0 && amber);
    if (valid && remaining > 0) {
        float width;
        __builtin_memcpy(&width, (const void *)(track + WIDTH), sizeof width);
        if (remaining < maximum) width *= (float)remaining / (float)maximum;
        __builtin_memcpy((void *)((amber ? low : normal) + WIDTH), &width, sizeof width);
    }
}

static void bind_card(QolContext *ctx) {
    if (!ctx->x[1]) return;
    int remaining, maximum;
    if (read_card(ctx, &remaining, &maximum)) paint(ctx->x[1], remaining, maximum);
    else paint(ctx->x[1], 0, 0);
}

static void recycle_card(QolContext *ctx) {
    paint(ctx->x[0], 0, 0);
}

void install_cards(void) {
    qol_inline(0x20932dc, bind_card);    /* sub sp, sp, #0x1f0 */
    qol_inline(0x20925bc, recycle_card); /* mov w1, #1, after mov x0, x19 */
}
