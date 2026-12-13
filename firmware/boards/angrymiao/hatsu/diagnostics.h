// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>

struct hatsu_sample {
    uint8_t vcell[2], soc[2], charger, flags;
};
enum sample_flags {
    VOLTAGE_IO = 1, SOC_IO = 2, CHARGER_IO = 4, CHARGER_ID = 8,
    VOLTAGE_RANGE = 16, SOC_RANGE = 32, SAMPLE_PRESENT = 64, SAMPLE_STALE = 128,
};

void hatsu_measure(struct hatsu_sample *s);
void hatsu_diagnostics(uint8_t *out);
#ifdef HATSU_RADIO
void hatsu_radio_report(uint8_t *out);
#endif
