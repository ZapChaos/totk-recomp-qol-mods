#pragma once
#include <stddef.h>
#include <stdint.h>

// Recomp 0.5.2 guest callback ABI, used only by this game's 1.4.3 add-ons.
typedef struct {
    uint64_t x[31], sp, nzcv;
} QolContext;
void qol_inline(uint32_t main_offset, void (*callback)(QolContext *));
void qol_call(uint32_t main_offset, const void *func);
void qol_word(uint32_t main_offset, uint32_t value);
void *qol_replace(uint32_t main_offset, const void *func);
void *memcpy(void *, const void *, size_t);
void *memset(void *, int, size_t);
int memcmp(const void *, const void *, size_t);
size_t strlen(const char *);
