// Recomp guest module. The translation service records the 1.4.3 edits during
// DT_INIT. All addresses below are inside the emulated Switch address space.
#include "qol.h"

#define MAIN 0x7000000000ull
#define PAGE 4096u
#define EXPORT __attribute__((visibility("default")))
extern void game_version(char *) __asm__("_ZN2nn2oe17GetDisplayVersionEPNS0_14DisplayVersionE");
extern uint32_t qol_slots[];
EXPORT void exl_inline_hook_with_fp_impl(void);
static uint32_t count;
static uint64_t scratch;

static uint64_t find_guest_slot(void) {
    // plugin_init.c exposes a reserved guest area on a 4 GiB boundary.
    for (uint64_t a = 1ull << 32; a < MAIN; a += 1ull << 32) {
        uint64_t info[8] = {0};
        register uint64_t result __asm__("x0") = (uintptr_t)info;
        register uint64_t address __asm__("x2") = a;
        __asm__ volatile("svc 6" : "+r"(result) : "r"(address) : "x1", "memory");
        if (!result && (uint32_t)info[2] == 0 && info[1] >= (64ull << 30)) return a;
    }
    return 0;
}

// The Recomp plugin service accepts aliases of module pages only. Never keep
// an alias in a gameplay callback. Failure must stop init, not enable half a mod.
static void guest_page(uint64_t src, int finish) {
    register uint64_t r __asm__("x0") = scratch;
    register uint64_t current __asm__("x1") = 0xffff8001;
    register uint64_t page __asm__("x2") = src & ~(uint64_t)(PAGE - 1);
    register uint64_t size __asm__("x3") = PAGE;
    if (finish)
        __asm__ volatile("svc 0x75" : "+r"(r) : "r"(current), "r"(page), "r"(size) : "memory");
    else
        __asm__ volatile("svc 0x74" : "+r"(r) : "r"(current), "r"(page), "r"(size) : "memory");
    if (r) __builtin_trap();
}

void qol_word(uint32_t offset, uint32_t word) {
    if (offset < 0x100 || offset >= 0x3800000 || offset % 4) __builtin_trap();
    guest_page(MAIN + offset, 0);
    *(volatile uint32_t *)(scratch + offset % PAGE) = word;
    guest_page(MAIN + offset, 1);
}

static uint32_t branch(uint64_t from, uint64_t to, int link) {
    int64_t delta = to - from;
    if ((delta & 3) || delta < -0x8000000 || delta >= 0x8000000) __builtin_trap();
    return (link ? 0x94000000u : 0x14000000u) | ((delta >> 2) & 0x3ffffff);
}

void qol_call(uint32_t offset, const void *func) {
    qol_word(offset, branch(MAIN + offset, (uintptr_t)func, 1));
}

static uint32_t *slot_for(uint32_t offset, const void *callback, int replace) {
    if (count >= 128) __builtin_trap();
    uint32_t *slot = qol_slots + 8 * count++;
    uint64_t target = (uintptr_t)slot;
    uint64_t site = MAIN + offset;
    uint32_t first = *(const uint32_t *)site;
    // Support ADRP at the 1.4.3 event setter. Other inline sites are
    // position-independent or have their own explicit game call replacement.
    if ((first & 0x9f000000u) == 0x90000000u) {
        uint32_t pages = ((first >> 3) & 0x1ffffc) | ((first >> 29) & 3);
        pages += (site >> 12) - ((target + 24) >> 12);
        first = (first & 0x9f00001fu) | ((pages & 3) << 29) | ((pages & 0x1ffffc) << 3);
    }
    guest_page(target, 0);
    volatile uint32_t *entry = (volatile uint32_t *)(scratch + target % PAGE);
    if (!replace) {
        entry[4] = (uintptr_t)callback;
        entry[5] = (uintptr_t)callback >> 32;
    }
    entry[6] = first;
    entry[7] = branch(target + 28, site + 4, 0);
    guest_page(target, 1);
    qol_word(offset, branch(site, replace ? (uintptr_t)callback : target, 0));
    return slot + 6;
}

void qol_inline(uint32_t offset, void (*callback)(QolContext *)) {
    slot_for(offset, callback, 0);
}

void *qol_replace(uint32_t offset, const void *func) {
    return slot_for(offset, func, 1);
}

EXPORT void qol_init(void) {
    char version[32] = {0};
    game_version(version);
    if (memcmp(version, "1.4.3", 6)) __builtin_trap();
    scratch = find_guest_slot();
    if (!scratch) __builtin_trap();
#ifdef HORSE_RESOURCES
    extern void install_resources(void);
    install_resources();
#endif
#ifdef WHISTLE
    extern void install_whistle(void);
    install_whistle();
#endif
#ifdef TRAVEL
    extern void install_travel(void);
    install_travel();
#endif
#ifdef BARS
    extern void install_layout(void), install_cards(void);
    install_layout();
    install_cards();
#endif
#ifdef SORT
    extern void install_sort(void);
    install_sort();
#endif
    scratch = 0;
}
