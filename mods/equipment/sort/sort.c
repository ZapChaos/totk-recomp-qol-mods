// TotK 1.4.3 (277178B7DBA1B6D4). Keep the native record writers, equipped
// item remapping and both UI refresh paths. Only their order and focus change.
#include "sort.h"
#include "../card/values.h"
#include <stdatomic.h>

enum { LIMIT = 32, REFRESH = 1, PAGE_STRIDE = 64 };
typedef struct {
    int key, valid, occupied;
} Slot;
typedef struct {
    int kind, mode, opening, count, unchanged;
    uint32_t skipped_status[0x134 / 4];
    Slot slots[LIMIT];
    int destination[LIMIT];
} Order;

// The three synchronous PouchMgr sorters call into the record hooks below.
// A different guest thread entering the same native writer sees no order.
static atomic_uint_fast64_t owner;
static Order *active;
typedef int (*NativeSort)(uint64_t, int, int, int);
#define NATIVE_SORT ((NativeSort)GAME(0x20b7b20))

static uint64_t pouch(void) {
    uint64_t cell = U64(GAME(0x39601e8));
    return cell ? U64(cell) : 0;
}

static int slot_count(uint64_t manager, int kind) {
    int (*last_slot)(uint64_t, int) = (void *)GAME(0x6e724c);
    int last = manager ? last_slot(manager, kind) : -1;
    return last >= 0 && last < LIMIT ? last + 1 : 0;
}

static int read_slot(uint64_t manager, int kind, int slot, uint64_t handle[2], uint64_t *actor) {
    uint64_t data = U64(GAME(0x3ad66b0));
    uint64_t (*category)(uint64_t, int) = (void *)GAME(0xd61a80);
    int (*get_handle)(uint64_t, uint64_t *, uint64_t, uint32_t, int) = (void *)GAME(0x282ed8);
    int (*get_name)(uint64_t, uint64_t *, uint64_t *, uint32_t) = (void *)GAME(0x6e76d0);
    uint64_t group = category(manager, kind);
    return data && group && (get_handle(data, handle, group, 0x4290322e, slot) & 1) &&
           (get_name(data, actor, handle, 0x25efa387) & 1) && *actor && U8(*actor);
}

static int strength(int slot, int *value) {
    // The quick-select card's own two outputs include the modifier and fuse.
    void (*get_attack)(int *, int *, int, int, int) = (void *)GAME(0x1d9c0e0);
    int base = 0, extra = 0;
    get_attack(&base, &extra, 0, 0, slot);
    int64_t total = (int64_t)base + extra;
    if (total < 0 || total > INT32_MAX) return 0;
    *value = (int)total;
    return 1;
}

static int before(const Order *order, int left, int right) {
    Slot a = order->slots[left], b = order->slots[right];
    if (a.valid != b.valid) return a.valid > b.valid;
    if (a.key != b.key) return order->mode == REMAINING ? a.key < b.key : a.key > b.key;
    // Native sorting has already permuted the array. Ties use pre-sort slots.
    return left < right;
}

static int destination(const Order *order, int old_slot) {
    return old_slot >= 0 && old_slot < LIMIT ? order->destination[old_slot] : -1;
}

static int prepare(Order *order, uint64_t manager, int kind, int opening) {
    order->kind = kind;
    order->mode = sort_mode(kind);
    order->opening = opening;
    order->unchanged = 0;
    order->count = slot_count(manager, kind);
    for (int i = 0; i < LIMIT; ++i) order->destination[i] = -1;
    if (order->mode == ORIGINAL) return !opening || order->count > 1;

    int previous = -1, needs_sort = !opening;
    for (int i = 0; i < order->count; ++i) {
        uint64_t handle[2] = {0}, actor = 0;
        Slot *s = &order->slots[i];
        *s = (Slot){0};
        s->occupied = read_slot(manager, kind, i, handle, &actor);
        if (!s->occupied) continue;
        int maximum;
        s->valid = order->mode == ATTACK ? strength(i, &s->key) :
            durability_values(kind, (uint64_t)handle, actor, &s->key, &maximum);
        if (previous >= 0 && before(order, i, previous)) needs_sort = 1;
        previous = i;
    }
    return needs_sort;
}

// Return true only when an explicit preference was restored into a pouch
// already in that order. A real button press always keeps the native write.
static int permute(Order *order, uint64_t *array, unsigned count) {
    if (!array || !count || count > LIMIT) return 0;
    int slots[LIMIT];
    uint64_t records[LIMIT] = {0};
    for (unsigned i = 0; i < count; ++i) {
        if (!array[i]) return 0;
        unsigned slot = U32(array[i]);
        if (slot >= LIMIT || records[slot] ||
            (order->mode != ORIGINAL && slot >= (unsigned)order->count)) return 0;
        slots[i] = (int)slot;
        records[slot] = array[i];
    }
    if (order->mode != ORIGINAL) {
        for (unsigned i = 1; i < count; ++i) {
            int slot = slots[i];
            unsigned j = i;
            while (j && before(order, slot, slots[j - 1])) {
                slots[j] = slots[j - 1];
                --j;
            }
            slots[j] = slot;
        }
    }
    int unchanged = 1;
    for (unsigned i = 0; i < count; ++i) {
        int slot = slots[i];
        if (slot != (int)i) unchanged = 0;
        order->destination[slot] = (int)i;
        if (order->mode != ORIGINAL) array[i] = records[slot];
    }
    return order->opening && unchanged;
}

static Order *current_order(void) {
    uint64_t thread = atomic_load(&owner);
    return thread && thread == ui_thread() ? active : NULL;
}

static void records(QolContext *c, int kind) {
    Order *order = current_order();
    if (order && order->kind == kind && permute(order, (uint64_t *)c->x[22], (uint32_t)c->x[8])) {
        // Take the existing zero-count branch. Both list heads still get
        // constructed on the native frame and both cleanup loops run.
        order->unchanged = 1;
        c->x[8] = 0;
    }
}

static void weapon_records(QolContext *c) { records(c, WEAPON); }
static void bow_records(QolContext *c) { records(c, BOW); }
static void shield_records(QolContext *c) { records(c, SHIELD); }

static void write_order(uint64_t manager, int selector, int kind, uint64_t list) {
    Order *order = current_order();
    if (order && order->kind == kind && order->unchanged) return;
    void (*write)(uint64_t, int, int, uint64_t) = (void *)GAME(0x20bc308);
    write(manager, selector, kind, list);
}

static void status_target(QolContext *c) {
    Order *order = current_order();
    if (!order || !order->unchanged) return;
    // The native post-write path sets status+0x9c and checks status+0x130
    // before remapping an equipped weapon (0) or shield (3). For a skipped
    // write, keep that store local and take the existing cleanup branches.
    order->skipped_status[0x130 / 4] = BOW;
    c->x[order->kind == BOW ? 9 : 19] = (uint64_t)order->skipped_status;
}

static void run_sort(Order *order, uint64_t manager, int selector, int page, int subtype) {
    active = order;
    atomic_store(&owner, ui_thread());
    NATIVE_SORT(manager, selector, page, subtype);
    atomic_store(&owner, 0);
    active = NULL;
}

static int saved_cursor(uint64_t manager, int page) {
    return (int32_t)U32(manager + 0x190 + 4 * page);
}

static void restore(uint64_t manager, int page, int selector) {
    int kind = page_kind(page);
    if (!manager || kind < 0 || !sort_has_preference(kind)) return;
    int old = saved_cursor(manager, page);
    Order order;
    if (!prepare(&order, manager, kind, 1)) return;
    run_sort(&order, manager, selector, page, selector ? 4 - page : 0);
    int slot = destination(&order, old);
    if (selector || slot < 0 || slot == old) return;
    void (*save_slot)(uint64_t, int, int) = (void *)GAME(0x20c0580);
    void (*save_scroll)(uint64_t, int, int) = (void *)GAME(0x20c05c4);
    save_slot(manager, slot, page);
    // A value below the grid minimum asks the initializer to reveal this row.
    save_scroll(manager, INT32_MIN, page);
}

static int active_sword_hidden(void) {
    uint64_t cell = U64(GAME(0x395dc70));
    uint64_t manager = cell ? U64(cell) : 0;
    uint64_t (*find)(uint64_t, uint32_t) = (void *)GAME(0x89f9b0);
    uint64_t (*type)(void) = (void *)GAME(0xc1ebcc);
    float (*timer)(uint64_t) = (void *)GAME(0x1fd0e58);
    uint64_t process = manager ? find(manager, 0x18) : 0;
    if (!process) return 0;
    uint64_t (*as_actor)(uint64_t, uint64_t) = (void *)U64(U64(process));
    uint64_t actor = as_actor(process, type());
    return actor && timer(actor) > 0.0f;
}

static int same_subtype(const char *a, const char *b) {
    if (!a || !b) return 0;
    if (a == b) return 1;
    for (int i = 0; i < 64; ++i) {
        if (a[i] != b[i]) return 0;
        if (!a[i]) return 1;
    }
    return 1;
}

static int hidden_weapon(uint64_t manager, int count) {
    uint64_t tables = U64(GAME(0x3a6f678)), data = U64(GAME(0x3ad66b0));
    uint64_t subtypes = U64(GAME(0x39644d8)), table = tables ? U64(tables + 0x60) : 0;
    if (!table || !data || !subtypes) return -1;
    const char *sword = (const char *)U64(subtypes + 0x1f0);
    const char *active_sword = (const char *)U64(subtypes + 0x1f8);
    uint64_t (*lookup)(uint64_t, uint64_t *) = (void *)GAME(0x63307c);
    int (*get_int)(uint64_t, int *, uint64_t *, uint32_t) = (void *)GAME(0x19f9d4);
    for (int i = 0; i < count; ++i) {
        uint64_t handle[2] = {0}, actor = 0;
        if (!read_slot(manager, WEAPON, i, handle, &actor)) continue;
        uint64_t row = lookup(table, &actor);
        if (!row) continue;
        const char *subtype = (const char *)U64(row + 0x90);
        int life = 0;
        if ((same_subtype(subtype, sword) && (get_int(data, &life, handle, 0x0355c603) & 1) && life == 0) ||
            (same_subtype(subtype, active_sword) && active_sword_hidden())) return i;
    }
    return -1;
}

static int quick_cursor(const Order *order, int cursor, int hidden, int first) {
    // Treasure overflow starts at the first item. Only normal quick-select
    // reserves card zero for the empty hand. Neither lists a hidden sword.
    if (cursor < first) return 0;
    int old = cursor - first;
    if (hidden >= 0 && old >= hidden) ++old;
    int slot = destination(order, old);
    if (slot < 0) return first;
    if (hidden >= 0) {
        int moved = destination(order, hidden);
        if (moved < 0 || slot == moved) return first;
        if (slot > moved) --slot;
    }
    return slot + first;
}

static void quick_args(QolContext *c) {
    c->x[4] = c->x[19]; // controller
    c->x[5] = c->x[27]; // current card after movement; x20 is the animation origin
}

static uint64_t quick_button(uint64_t manager, int selector, int page, int subtype,
                             uint64_t controller, int cursor) {
    // Materials jump straight to 0x2125a64 without quick_args. Only the
    // equipment paths supply a controller in x4 and a cursor in x5.
    int kind = page_kind(page);
    if (kind < 0 || !controller || U32(controller + 0x8c) != (uint32_t)kind ||
        U8(controller + 0x9a) > 1) {
        NATIVE_SORT(manager, selector, page, subtype);
        return 0;
    }
    int first = U8(controller + 0x9a);
    sort_cycle(kind);
    Order order;
    prepare(&order, manager, kind, 0);
    int hidden = kind == WEAPON && cursor >= first ? hidden_weapon(manager, order.count) : -1;
    run_sort(&order, manager, selector, page, subtype);
    return (UINT64_C(1) << 32) | (uint32_t)quick_cursor(&order, cursor, hidden, first);
}

// x21 is the zero-extended page on the other paths into the same reset.
// Keep a tagged target across the intervening native call until w21 is reset.
static void remember_quick_cursor(QolContext *c) { c->x[21] = c->x[0]; }
static void apply_quick_cursor(QolContext *c) {
    if ((c->x[21] >> 32) == 1) c->x[9] = (uint32_t)c->x[21];
}

static void open_quick(QolContext *c) {
    int kind = (int32_t)c->x[1];
    if (!equipment(kind)) return;
    restore(pouch(), kind == WEAPON ? 3 : kind == SHIELD ? 2 : 1, 1);
}

static uint8_t pouch_button(uint64_t manager, int selector, int page, int subtype) {
    int kind = page_kind(page);
    if (kind < 0) {
        NATIVE_SORT(manager, selector, page, subtype);
        return REFRESH;
    }
    int old = saved_cursor(manager, page);
    sort_cycle(kind);
    Order order;
    prepare(&order, manager, kind, 0);
    run_sort(&order, manager, selector, page, subtype);
    int slot = destination(&order, old);
    if (slot < 0) slot = old; // Empty cells and the arrow stack have no record.
    return slot >= 0 && slot < PAGE_STRIDE ? (uint8_t)(page * PAGE_STRIDE + slot) : REFRESH;
}

static void remember_event(QolContext *c) {
    // x25 is dead after the sort call, until the original epilogue restores it.
    c->x[25] = (uint8_t)c->x[0];
    c->x[1] = sort_dot_count(page_kind((int32_t)c->x[24]));
}

static void send_event(QolContext *c) {
    // The UI screen owns this byte, even if a new worker runs the next frame.
    if (page_kind((int32_t)c->x[24]) >= 0) c->x[8] = c->x[25];
}

static void open_pouch(QolContext *c) {
    uint64_t manager = U64(c->x[22]);
    if (manager) restore(manager, (int32_t)U32(manager + 0x18c), 0);
}

static void change_page(QolContext *c) {
    restore(U64(c->x[24]), (int32_t)c->x[2], 0);
}

static int event_slot(uint8_t event, int page) {
    if (event <= REFRESH || page_kind(page) < 0 || event / PAGE_STRIDE != page) return -1;
    return event % PAGE_STRIDE;
}

static int focus(uint64_t grid, int slot, uint64_t *card, uint64_t *scroll) {
    if (!grid || slot < 0 || slot >= (int32_t)U32(grid + 0x88)) return 0;
    // The grid recycles a ring of row widgets. Match main+0x2117e24.
    uint64_t stride = (uint64_t)U32(grid + 0x30) * U32(grid + 0x34);
    uint32_t mounted = U32(grid + 0x58);
    uint64_t rows = U64(grid + 0x60);
    if (!stride || !mounted || !rows) return 0;
    int row = (int)(slot / stride);
    unsigned column = (unsigned)(slot % stride);
    uint64_t widget = U64(rows + (row % mounted) * 8ull);
    if (!widget || column >= U32(widget + 0x20)) return 0;
    uint64_t cards = U64(widget + 0x28);
    if (!cards || !U64(cards + column * 8ull)) return 0;
    int low = (int32_t)U32(grid + 0x50);
    int64_t high = (int64_t)low + (int32_t)U32(grid + 0x40) - (int32_t)U32(grid + 0x44) + 1;
    int64_t target = (int64_t)row + low;
    if (target > high) target = high;
    if (target < low) target = low;
    *card = U64(cards + column * 8ull);
    *scroll = (uint32_t)target;
    return 1;
}

static void focus_card(QolContext *c) {
    uint8_t *event = (uint8_t *)(c->x[19] + 0x308);
    int slot = event_slot(*event, (int32_t)c->x[22]);
    if (slot < 0) return;
    if (focus(c->x[0], slot, &c->x[20], &c->x[21])) c->x[1] = c->x[20];
    else *event = REFRESH; // Keep the original focus and manager writes together.
}

static void focus_slot(QolContext *c) {
    int slot = event_slot(U8(c->x[19] + 0x308), (int32_t)c->x[22]);
    if (slot >= 0) c->x[1] = (unsigned)slot;
}

void install_sort(void) {
    qol_inline(0x20b85f4, weapon_records);
    qol_inline(0x20b9230, bow_records);
    qol_inline(0x20b9d70, shield_records);
    qol_call(0x20b8624, write_order);
    qol_call(0x20b925c, write_order);
    qol_call(0x20b9da4, write_order);
    qol_inline(0x20b863c, status_target);
    qol_inline(0x20b9274, status_target);
    qol_inline(0x20b9dbc, status_target);

    qol_inline(0x21259cc, quick_args);
    qol_inline(0x2125a30, quick_args);
    qol_inline(0x2125a60, quick_args);
    qol_call(0x2125a64, quick_button);
    qol_inline(0x2125a68, remember_quick_cursor);
    qol_inline(0x2125a80, apply_quick_cursor);
    qol_word(0x2125a9c, 0xb9408d02); // ldr w2, [x8, #0x8c] for the cursor animation
    qol_inline(0x2183120, open_quick);
    qol_inline(0x2183178, open_quick);
    qol_inline(0x21831d0, open_quick);
    qol_inline(0x2184670, open_quick); // Treasure selector, before counting visible slots.

    qol_call(0x2172cb8, pouch_button);
    qol_call(0x2172dd0, pouch_button);
    qol_inline(0x2172cbc, remember_event);
    qol_inline(0x2172dd4, remember_event);
    qol_inline(0x2172e24, send_event);
    qol_inline(0x21732c0, open_pouch);
    qol_inline(0x217020c, change_page);
    qol_inline(0x216fe90, focus_card);
    qol_inline(0x216feb0, focus_slot);
    install_sort_labels();
}
