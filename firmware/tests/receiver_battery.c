// SPDX-License-Identifier: MIT
#include <assert.h>
#include "receiver_battery.h"

static void expect(int first, int second, bool linked, int a, int b) {
    uint8_t levels[2];
    assert(hatsu_slot_report(levels, first, second) == linked);
    assert(levels[0] == a && levels[1] == b);
}

int main(void) {
    expect(88, 85, true, 88, 85);
    expect(88, HATSU_OFFLINE, false, 88, 255);
    expect(HATSU_OFFLINE, HATSU_OFFLINE, false, 255, 255);
    expect(HATSU_OFFLINE, 84, false, 255, 84);
    expect(HATSU_WAITING, 84, true, 255, 84);
    expect(87, 84, true, 87, 84);
    expect(0, 100, true, 0, 100);
    expect(100, 0, true, 100, 0);
    expect(0, HATSU_OFFLINE, false, 0, 255);
}
