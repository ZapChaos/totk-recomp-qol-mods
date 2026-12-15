// Windows host tests for the guest logic. Exercise the real registered hooks
// with synthetic records, UI widgets and an in-memory profile. No game files.
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../sort.h"
static uint64_t resolve(uint32_t offset);
#undef GAME
#define GAME(offset) resolve(offset)
#include "../sort.c"
#include "../mode.c"
#include "../../card/card.c"

static uint64_t addr(const void *p) { return (uintptr_t)p; }
static uint64_t manager[80], manager_ptr, manager_cell, data_ptr = 1, no_tables;
static uint64_t thread_id = 7;
static int kind, native_calls, writes, reverse, saved_cell, saved_offset;
static int last_selector, last_page, last_subtype;
static int life[] = {15, 20, 20, 1, -1, 0};
static const int attack[] = {8, 6, 12, 6, 7, 6};
static const uint32_t original[] = {0, 1, 2, 3, 4, 5};
static int last_order[6];
static uint32_t installed[80], hook_count;
static const void *targets[80];

static void hook(uint32_t pc, const void *target) {
    assert(hook_count < 80);
    for (uint32_t i = 0; i < hook_count; ++i) assert(installed[i] != pc);
    installed[hook_count] = pc;
    targets[hook_count++] = target;
}

static void invoke(uint32_t pc, QolContext *c) {
    for (uint32_t i = 0; i < hook_count; ++i) {
        if (installed[i] != pc) continue;
        assert(targets[i]);
        ((void (*)(QolContext *))targets[i])(c);
        return;
    }
    assert(0);
}

void qol_inline(uint32_t pc, void (*callback)(QolContext *)) { hook(pc, callback); }
void qol_call(uint32_t pc, const void *fn) { hook(pc, fn); }
void qol_word(uint32_t pc, uint32_t word) {
    hook(pc, NULL);
    // No branch into the middle of a native function. Recomp treats such
    // targets as new function entries and would split the native sorters.
    assert(word == NOP || word == 0xb9408d02 || word == 0x52800061 || word == 0x52800041);
}

uint64_t ui_thread(void) { return thread_id; }
static const char *language = "zh-Hans";
uint64_t language_code(void) {
    uint64_t code = 0;
    memcpy(&code, language, strlen(language));
    return code;
}

static char files[4][2];
static int opened;
static int file_kind(const char *path) {
    for (int i = 0; i <= 3; ++i) if (paths[i] && !strcmp(paths[i], path)) return i;
    assert(0);
    return 0;
}
uint32_t mount_sd(const char *name) { assert(!strcmp(name, "qolsort")); return 0; }
uint32_t read_exact(const char *path, void *out, size_t size) {
    int k = file_kind(path);
    assert(size == 2);
    if (!files[k][0]) return NOT_FOUND;
    memcpy(out, files[k], size);
    return 0;
}
uint32_t create_file(const char *path, const void *value, size_t size) {
    int k = file_kind(path);
    assert(size == 2 && !files[k][0]);
    memcpy(files[k], value, size);
    return 0;
}
uint32_t open_file(uint64_t *handle, const char *path, int mode) {
    int k = file_kind(path);
    assert(mode == 2 && !opened);
    if (!files[k][0]) return NOT_FOUND;
    *handle = k + 1;
    opened = 1;
    return 0;
}
uint32_t write_file(uint64_t file, int64_t off, const void *bytes, size_t n, const int32_t *flags) {
    assert(opened && off == 0 && n == 2 && *flags == 1);
    memcpy(files[file - 1], bytes, n);
    return 0;
}
void close_file(uint64_t file) { assert(file && opened); opened = 0; }

static int last_slot(uint64_t self, int k) {
    assert(self == addr(manager) && k == kind);
    return 5;
}
static uint64_t category(uint64_t self, int k) { assert(self == addr(manager) && k == kind); return 8; }
static int get_handle(uint64_t data, uint64_t *handle, uint64_t group, uint32_t hash, int slot) {
    assert(group == 8 && data == 1 && hash == 0x4290322e);
    *handle = slot;
    return 1;
}
static const char duplicate[] = "Weapon_Same_Name";
static int get_name(uint64_t data, uint64_t *actor, uint64_t *handle, uint32_t hash) {
    assert(*handle < 6 && data == 1 && hash == 0x25efa387);
    *actor = addr(duplicate);
    return 1;
}
int durability_values(int k, uint64_t handle, uint64_t actor, int *remaining, int *max) {
    assert(k == kind && actor == addr(duplicate));
    int value = life[U64(handle)];
    if (value < 0) return 0;
    *remaining = value;
    *max = value == 15 ? 15 : 40;
    return 1;
}
static void get_attack(int *base, int *extra, int a, int b, int slot) {
    assert(!a && !b);
    *base = attack[slot] - 2;
    *extra = 2;
}
static void save_cell(uint64_t self, int cell, int page) {
    assert(self == addr(manager) && page_kind(page) == kind);
    saved_cell = cell;
}
static void save_offset(uint64_t self, int offset, int page) {
    assert(self == addr(manager) && page_kind(page) == kind);
    saved_offset = offset;
}
static void write_records(uint64_t self, int selector, int k, uint64_t list) {
    assert(self == addr(manager) && (selector == 0 || selector == 1) && k == kind && list);
    ++writes;
}

static int native_sort(uint64_t self, int selector, int page, int subtype) {
    assert(self == addr(manager));
    ++native_calls;
    last_selector = selector;
    last_page = page;
    last_subtype = subtype;
    if (page_kind(page) < 0) return 1;
    assert(kind == page_kind(page) && subtype == (selector ? 4 - page : 0));
    uint64_t records_[6];
    for (int i = 0; i < 6; ++i) records_[i] = addr(original + (reverse ? 5 - i : i));
    QolContext c = {0};
    c.x[22] = addr(records_);
    c.x[8] = 6;
    uint32_t pc = kind == WEAPON ? 0x20b85f4 : kind == BOW ? 0x20b9230 : 0x20b9d70;
    invoke(pc, &c);
    int before_write = writes;
    write_order(self, selector, kind, addr(records_));
    uint32_t status[0x134 / 4] = {0};
    unsigned reg = kind == BOW ? 9 : 19;
    c.x[reg] = addr(status);
    invoke(kind == WEAPON ? 0x20b863c : kind == BOW ? 0x20b9274 : 0x20b9dbc, &c);
    *(uint32_t *)(c.x[reg] + 0x9c) = 2;
    if (c.x[8]) {
        assert(writes == before_write + 1 && status[0x9c / 4] == 2);
    } else {
        assert(writes == before_write && !status[0x9c / 4] && U32(c.x[reg] + 0x130) == BOW);
    }
    for (int i = 0; i < 6; ++i) last_order[i] = U32(records_[i]);
    return 1;
}

static const char *last_key;
static int lookup(Message *out, const char **group, const char **key, int flags) {
    assert(out && group && flags == 1);
    last_key = *key;
    return 1;
}
static uint64_t resolve(uint32_t offset) {
    switch (offset) {
    case 0x39601e8: return addr(&manager_cell);
    case 0x3ad66b0: return addr(&data_ptr);
    case 0x3a6f678: case 0x39644d8: return addr(&no_tables);
    case 0x6e724c: return addr(last_slot);
    case 0xd61a80: return addr(category);
    case 0x282ed8: return addr(get_handle);
    case 0x6e76d0: return addr(get_name);
    case 0x1d9c0e0: return addr(get_attack);
    case 0x20c0580: return addr(save_cell);
    case 0x20c05c4: return addr(save_offset);
    case 0x20b7b20: return addr(native_sort);
    case 0x20bc308: return addr(write_records);
    case 0xba42c0: return addr(lookup);
    case 0x2beaa27: case 0x2cca214: case 0x2cb322b: return MAIN_BASE + offset;
    default: assert(0); return 0;
    }
}

static void assert_message(const Message *msg, const uint16_t *expected) {
    uint32_t n = 0;
    while (expected[n]) ++n;
    assert(msg->length == n && msg->metadata == UINT64_MAX);
    assert(!memcmp(msg->text, expected, 2 * (n + 1)));
}

static void test_card_slots(void) {
    for (size_t i = 0; i < sizeof builders / sizeof builders[0]; ++i) {
        const Builder *b = builders + i;
        uint64_t stack[64] = {0};
        QolContext c = {0};
        c.sp = addr(stack);
        c.x[30] = MAIN_BASE + b->draw_return;
        c.x[2] = c.sp + b->handle + 16;
        *(uint64_t *)c.x[2] = addr(duplicate);
        uint64_t frame = c.sp + b->frame;
        *(uint64_t *)(frame - 0x58) = MAIN_BASE + b->quick_return;
        kind = b->type;
        int left, maximum;
        for (int first = 0; first <= 1; ++first) {
            *(uint8_t *)(frame + 0x31) = first;
            assert(read_card(&c, &left, &maximum) && left == 15 && maximum == 15);
        }
        *(uint8_t *)(frame + 0x31) = 2;
        assert(!read_card(&c, &left, &maximum));
        *(uint8_t *)(frame + 0x31) = 0;
        *(uint64_t *)(frame - 0x58) = 0;
        assert(!read_card(&c, &left, &maximum));
    }
}

static void test_order(void) {
    // 0, 1, 15, 20, 20, unknown. The two 20-point items keep their original order.
    const int remaining[] = {5, 3, 0, 1, 2, 4}, damage[] = {2, 0, 4, 1, 3, 5};
    uint64_t controller[32] = {0};
    ((uint8_t *)controller)[0x9a] = 1;
    for (int page = 1; page <= 3; ++page) {
        kind = page_kind(page);
        assert(!sort_has_preference(kind));
        *(uint32_t *)(addr(controller) + 0x8c) = kind;
        *(uint32_t *)(addr(manager) + 0x190 + 4 * page) = 2;
        int calls = native_calls;
        restore(addr(manager), page, 0);
        assert(native_calls == calls);
        reverse = 1;
        QolContext c = {0};
        c.x[19] = addr(controller);
        c.x[20] = 2;
        c.x[27] = 3;
        invoke(page == 1 ? 0x2125a30 : page == 2 ? 0x2125a60 : 0x21259cc, &c);
        c.x[0] = quick_button(addr(manager), 1, page, 4 - page, c.x[4], (int)c.x[5]);
        assert(native_calls == calls + 1);
        invoke(0x2125a68, &c);
        c.x[9] = 1;
        invoke(0x2125a80, &c);
        assert(c.x[9] == (kind == WEAPON ? 1 : 5));
        if (kind == WEAPON) {
            assert(!memcmp(last_order, damage, sizeof damage));
            uint8_t event = pouch_button(addr(manager), 0, page, 0);
            assert(event_slot(event, page) == 4 && event_slot(event, 2) == -1);
        }
        assert(sort_mode(kind) == REMAINING);
        assert(!memcmp(last_order, remaining, sizeof remaining));
        modes[kind] = UNREAD;
        assert(sort_mode(kind) == REMAINING);
        saved_cell = -1;
        restore(addr(manager), page, 0);
        assert(saved_cell == 4 && saved_offset == INT32_MIN);
        uint8_t event = pouch_button(addr(manager), 0, page, 0);
        assert(event_slot(event, page) == 3);
        assert(files[kind][0] == '0' && files[kind][1] == '\n');
        modes[kind] = UNREAD;
        assert(sort_mode(kind) == ORIGINAL && sort_has_preference(kind));
        int prior = writes;
        restore(addr(manager), page, 1);
        assert(writes == prior + 1);
        reverse = 0;
        calls = native_calls;
        restore(addr(manager), page, 1);
        assert(writes == prior + 1 && native_calls == calls + 1);
        ((uint8_t *)controller)[0x9a] = 0;
        calls = native_calls;
        c.x[1] = kind;
        invoke(0x2184670, &c);
        assert(native_calls == calls + 1 && last_page == page);
        // Card zero is a real item in the treasure selector.
        c.x[27] = 0;
        invoke(page == 1 ? 0x2125a30 : page == 2 ? 0x2125a60 : 0x21259cc, &c);
        c.x[0] = quick_button(addr(manager), 1, page, 4 - page, c.x[4], (int)c.x[5]);
        invoke(0x2125a68, &c);
        c.x[9] = 0;
        invoke(0x2125a80, &c);
        assert(c.x[9] == (kind == WEAPON ? 1 : 2));
        assert(sort_mode(kind) == (kind == WEAPON ? ATTACK : REMAINING));
        if (kind == WEAPON) {
            assert(!memcmp(last_order, damage, sizeof damage));
            assert(quick_button(addr(manager), 1, page, 1, addr(controller), 1) == ((UINT64_C(1) << 32) | 3));
        }
        assert(!memcmp(last_order, remaining, sizeof remaining));
        modes[kind] = UNREAD;
        assert(sort_mode(kind) == REMAINING);
        sort_cycle(kind);
        assert(sort_mode(kind) == ORIGINAL);
        ((uint8_t *)controller)[0x9a] = 1;
    }
    assert(pouch_button(addr(manager), 0, 6, 0) == REFRESH);
    Order order;
    prepare(&order, addr(manager), kind, 0);
    uint64_t broken[2] = {addr(original), addr(original)};
    assert(!permute(&order, broken, 2) && destination(&order, 0) == -1);
    assert(!permute(&order, broken, LIMIT + 1));
    order.destination[0] = 5;
    order.destination[2] = 3;
    order.destination[1] = 4;
    assert(quick_cursor(&order, 2, 1, 1) == 4 && quick_cursor(&order, 0, 1, 1) == 0);
    assert(quick_cursor(&order, 1, 1, 0) == 3 && quick_cursor(&order, 0, 0, 0) == 4);
    assert(quick_cursor(&order, 0, 1, 0) == 4);
    order.destination[1] = -1;
    assert(quick_cursor(&order, 2, 1, 1) == 1 && quick_cursor(&order, 1, 1, 0) == 0);
    // An unrelated writer on another thread must still commit normally.
    active = &order;
    order.unchanged = 1;
    atomic_store(&owner, thread_id + 1);
    assert(current_order() == NULL);
    int prior = writes;
    native_sort(addr(manager), 0, 3, 0);
    assert(writes == prior + 1);
    atomic_store(&owner, 0);
    active = NULL;
    // An already ordered custom list avoids dispatching a sort altogether.
    modes[WEAPON] = 2;
    for (int i = 0; i < 6; ++i) life[i] = i + 1;
    prior = native_calls;
    restore(addr(manager), 3, 0);
    assert(native_calls == prior);
}

static void test_saved_durability(void) {
    // Old profiles store the mode, not its direction. On first open, reverse
    // the old descending order, preserving the two equal-point slots.
    const int previous[] = {40, 20, 20, 15, 1, 0};
    const int ascending[] = {5, 4, 3, 1, 2, 0};
    memcpy(life, previous, sizeof life);
    for (int page = 1; page <= 3; ++page) {
        kind = page_kind(page);
        memcpy(files[kind], kind == WEAPON ? "2\n" : "1\n", 2);
        for (int selector = 0; selector <= 1; ++selector) {
            modes[kind] = UNREAD;
            int prior = writes;
            restore(addr(manager), page, selector);
            assert(writes == prior + 1 && last_selector == selector);
            assert(!memcmp(last_order, ascending, sizeof ascending));
            assert(!memcmp(files[kind], kind == WEAPON ? "2\n" : "1\n", 2));
        }
    }
}

static void test_quick_passthrough(void) {
    int previous[4];
    memcpy(previous, modes, sizeof previous);
    int before = native_calls;
    QolContext other = {0};
    other.x[1] = 4;
    invoke(0x2184670, &other);
    assert(native_calls == before);
    // The material branch skips quick_args. The crash had x4 = 0x18, x5 = 0.
    for (int subtype = 6; subtype <= 9; ++subtype) {
        QolContext c = {0};
        int calls = native_calls;
        c.x[0] = quick_button(addr(manager), 1, 4, subtype, 0x18, 0);
        assert(native_calls == calls + 1 && last_selector == 1 &&
               last_page == 4 && last_subtype == subtype);
        assert(c.x[0] == 0);
        invoke(0x2125a68, &c);
        c.x[9] = 7;
        invoke(0x2125a80, &c);
        assert(c.x[9] == 7);
    }
    kind = WEAPON;
    int calls = native_calls;
    assert(quick_button(addr(manager), 1, 3, 1, 0, 0) == 0);
    assert(native_calls == calls + 1 && last_page == 3);
    assert(!memcmp(previous, modes, sizeof previous));
}

static void test_focus(void) {
    uint64_t screen[128] = {0}, grid[32] = {0}, widgets[3][8] = {{0}}, rows[3], cards[3][5];
    uint64_t g = addr(grid);
    *(uint32_t *)(g + 0x30) = 5;
    *(uint32_t *)(g + 0x34) = 1;
    *(uint32_t *)(g + 0x40) = 5;
    *(uint32_t *)(g + 0x44) = 2;
    *(uint32_t *)(g + 0x58) = 3;
    *(uint64_t *)(g + 0x60) = addr(rows);
    *(uint32_t *)(g + 0x88) = 30;
    for (int i = 0; i < 3; ++i) {
        rows[i] = addr(widgets[i]);
        *(uint32_t *)(rows[i] + 0x20) = 5;
        *(uint64_t *)(rows[i] + 0x28) = addr(cards[i]);
        for (int j = 0; j < 5; ++j) cards[i][j] = 0x20000 + 5 * i + j;
    }
    QolContext c = {0};
    c.x[19] = addr(screen);
    c.x[24] = 1;
    kind = BOW;
    *(int *)(addr(manager) + 0x194) = 21; // Arrow or empty slot outside the equipment permutation.
    c.x[0] = pouch_button(addr(manager), 0, 1, 0);
    invoke(0x2172cbc, &c);
    assert(c.x[1] == 2);
    c.x[8] = 1;
    invoke(0x2172e24, &c);
    *((uint8_t *)screen + 0x308) = (uint8_t)c.x[8];
    ++thread_id;
    c.x[0] = g;
    c.x[22] = 1;
    invoke(0x216fe90, &c);
    assert(c.x[1] == cards[1][1] && c.x[20] == c.x[1] && c.x[21] == 4);
    c.x[1] = 0;
    invoke(0x216feb0, &c);
    assert(c.x[1] == 21);
    cards[1][1] = 0;
    invoke(0x216fe90, &c);
    assert(U8(addr(screen) + 0x308) == REFRESH);
    assert(event_slot(0, 1) < 0 && event_slot(64, 2) < 0);
}

static void test_labels(void) {
    uint64_t screen[64] = {0};
    QolContext c = {0};
    c.x[19] = addr(screen);
    Message msg = {0};
    const char *group = "Stock", *key = "Type";
    modes[WEAPON] = 2;
    invoke(0x2182664, &c);
    char copied[32];
    strcpy(copied, (const char *)c.x[8]);
    const char *copy = copied;
    assert(quick_lookup(&msg, &group, &copy, 1));
    assert_message(&msg, u"按剩余耐久排序");
    assert(quick_lookup(&msg, &group, &key, 1) && last_key == key);
    invoke(0x218266c, &c);
    assert(c.x[1] == 3);
    invoke(0x2182680, &c);
    assert(c.x[1] == 2);
    uint64_t controller[32] = {0};
    screen[0x1a0/8] = addr(controller);
    for (int page = 1; page <= 3; ++page) {
        int k = page_kind(page);
        *(uint32_t *)(addr(controller) + 0x8c) = k;
        modes[k] = sort_dot_count(k) - 1;
        for (int animate = 0; animate <= 1; ++animate) {
            c.x[8] = 0;
            invoke(animate ? 0x2184310 : 0x2183d5c, &c);
            assert(c.x[8] == addr(remaining_key));
            invoke(animate ? 0x2184318 : 0x2183d64, &c);
            assert(c.x[1] == (k == WEAPON ? 3 : 2));
            invoke(animate ? 0x218432c : 0x2183d78, &c);
            assert(c.x[1] == (k == WEAPON ? 2 : 1));
        }
    }
    language = "zh-Hant";
    assert(pouch_label(&msg, &group, &key, 1, WEAPON, 1));
    assert_message(&msg, u"按剩餘耐久");
    language = "en-US";
    assert(notice_lookup(&msg, &group, &key, 1, 3));
    assert_message(&msg, u"By remaining durability");
    modes[SHIELD] = 0;
    assert(notice_lookup(&msg, &group, &key, 1, 2) && last_key == STRENGTH_KEY);
    modes[WEAPON] = 0;
    assert(notice_lookup(&msg, &group, &key, 1, 3) && last_key == CATEGORY_KEY);
    assert(notice_lookup(&msg, &group, &key, 1, 6) && last_key == key);
    memcpy(files[BOW], "2\n", 2);
    memcpy(files[WEAPON], "1x", 2);
    modes[BOW] = modes[WEAPON] = UNREAD;
    assert(!sort_has_preference(BOW) && !sort_has_preference(WEAPON));
    sort_cycle(BOW);
    sort_cycle(WEAPON);
    assert(sort_has_preference(BOW) && sort_has_preference(WEAPON));
    assert(!memcmp(files[BOW], "2\n", 2) && !memcmp(files[WEAPON], "1x", 2));
}

int main(void) {
    manager_ptr = addr(manager);
    manager_cell = addr(&manager_ptr);
    install_sort();
    test_card_slots();
    test_order();
    test_saved_durability();
    test_quick_passthrough();
    test_focus();
    test_labels();
    printf("Passed %u unique hook registrations and sorting, focus, profile, labels.\n", hook_count);
    return 0;
}
