// SPDX-License-Identifier: MIT
#include <assert.h>
#include "profiles.h"

int main(void) {
    struct rx_profiles s = {0};
    uint32_t held = 0;
    uint8_t upload[16] = {5,'H','X',1,2,4,4,13,13,4};
    uint8_t select[16] = {5,'H','X',1,3,4};
    uint8_t clear[16] = {5,'H','X',1,4};
    assert(rx_command(&s, upload, false, 0) < 0);
    assert(rx_command(&s, select, true, 0) < 0);
    assert(!rx_command(&s, upload, true, 0) && s.approved == 8);
    upload[8] = 4;
    assert(rx_command(&s, upload, true, 0) < 0);
    upload[8] = 224;
    assert(rx_command(&s, upload, true, 0) < 0);
    assert(!rx_command(&s, select, false, 10));
    assert(rx_key(&s, &held, 0x70004, true, true, 11) == 0x7000d);
    assert(rx_active(&s, 3010) == 0);
    assert(rx_key(&s, &held, 0x70004, false, true, 3011) == 0x7000d);
    assert(!held);
    assert(!rx_command(&s, select, false, 3012));
    assert(rx_key(&s, &held, 0x70004, true, false, 3013) == 0x70004);
    assert(rx_key(&s, &held, 0x70004, false, true, 3014) == 0x70004);
    assert(rx_key(&s, &held, 0x1070004, true, true, 3015) == 0x1070004);
    assert(rx_key(&s, &held, 0x7000d, true, true, 3016) == 0x70004);
    assert(!rx_command(&s, clear, false, 3017));
    assert(!s.approved && !s.active);
    assert(rx_key(&s, &held, 0x7000d, false, true, 3018) == 0x70004);
    assert(rx_command(&s, select, false, 3019) < 0);
    select[5] = 5;
    assert(rx_command(&s, select, true, 3020) < 0);
}
