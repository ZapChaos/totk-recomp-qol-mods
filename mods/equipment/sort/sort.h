#pragma once
#include "qol.h"

#define MAIN_BASE UINT64_C(0x7000000000)
#define GAME(offset) (MAIN_BASE + (offset))
#define U64(p) (*(const uint64_t *)(p))
#define U32(p) (*(const uint32_t *)(p))
#define U8(p) (*(const uint8_t *)(p))

enum { WEAPON = 0, BOW = 1, SHIELD = 3 };
enum { ORIGINAL = 0, ATTACK = 1, REMAINING = 2 };
enum { NOP = 0xd503201f };

static inline int equipment(int kind) {
    return kind == WEAPON || kind == BOW || kind == SHIELD;
}

static inline int page_kind(int page) {
    return page == 3 ? WEAPON : page == 1 ? BOW : page == 2 ? SHIELD : -1;
}

extern uint64_t ui_thread(void) __asm__("_ZN2nn2os16GetCurrentThreadEv");

int sort_mode(int kind);
int sort_has_preference(int kind);
void sort_cycle(int kind);
void install_sort_labels(void);
int sort_dot_count(int kind);
