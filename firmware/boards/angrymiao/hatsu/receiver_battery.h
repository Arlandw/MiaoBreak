// SPDX-License-Identifier: MIT
#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { HATSU_OFFLINE = -1, HATSU_WAITING = 255 };
void hatsu_slot_update(int slot, int level);

static inline bool hatsu_slot_report(uint8_t *levels, int first, int second) {
    levels[0] = first >= 0 && first <= 100 ? first : 255;
    levels[1] = second >= 0 && second <= 100 ? second : 255;
    return first != HATSU_OFFLINE && second != HATSU_OFFLINE;
}
