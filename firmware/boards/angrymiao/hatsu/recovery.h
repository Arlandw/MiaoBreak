// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>

void hatsu_before_reset(void);

#define CRASH_MAGIC 0xa0u
#define CRASH_LIMIT 3u
// Bit 3 marks a boot which has not yet survived 15 seconds. This also
// catches a watchdog reboot if the loader consumed RESETREAS.DOG.
#define STARTING 8u
static inline unsigned crash_count(uint8_t reg) {
    return (reg & 0xf0u) == CRASH_MAGIC ? reg & 7u : 0;
}

static inline unsigned boot_failures(uint8_t reg, bool watchdog) {
    bool unfinished = (reg & 0xf8u) == (CRASH_MAGIC | STARTING);
    return crash_count(reg) + (watchdog || unfinished);
}

enum recovery_action { NONE, RESTART, LOADER };
enum recovery_keys { DOT = 1, CORNER = 2, RESET_KEY = 4 };
static inline enum recovery_action local_action(unsigned keys, bool usb) {
    if (keys == (DOT | CORNER) && usb) {
        return LOADER;
    }
    return keys == (DOT | RESET_KEY) ? RESTART : NONE;
}
