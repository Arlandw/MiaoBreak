// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>

void hatsu_rx_report(uint8_t *out);
int hatsu_rx_set(const uint8_t *p, bool unlocked, bool linked);
void hatsu_rx_link(int slot, bool connected);
void hatsu_rx_retry(void);
uint32_t hatsu_rx_key(uint32_t position, uint32_t code, bool pressed);
