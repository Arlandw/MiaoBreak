// SPDX-License-Identifier: MIT
#include <assert.h>
#include "recovery.h"

int main(void) {
    for (unsigned keys = 0; keys < 8; ++keys) {
        assert(local_action(keys, false) == (keys == (DOT | RESET_KEY) ? RESTART : NONE));
        assert(local_action(keys, true) == (keys == (DOT | CORNER) ? LOADER :
               keys == (DOT | RESET_KEY) ? RESTART : NONE));
    }
    assert(boot_failures(0, false) == 0);
    assert(boot_failures(0x57, false) == 0);
    assert(boot_failures(0xff, true) == 1);
    for (unsigned i = 0; i < CRASH_LIMIT; ++i) {
        // A fatal handler already recorded the crash. A watchdog can be
        // detected by both RESETREAS and the startup marker. Count it once.
        assert(boot_failures(CRASH_MAGIC | (i + 1), false) == i + 1);
        assert(boot_failures(CRASH_MAGIC | STARTING | i, false) == i + 1);
        assert(boot_failures(CRASH_MAGIC | STARTING | i, true) == i + 1);
    }
    return 0;
}
