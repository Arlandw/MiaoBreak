// SPDX-License-Identifier: MIT
#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <hal/nrf_power.h>
#include <zephyr/retention/bootmode.h>
#include <zephyr/sys/reboot.h>
#include <zmk/events/position_state_changed.h>
#include "recovery.h"

BUILD_ASSERT(CONFIG_APPLICATION_INIT_PRIORITY == 90);
BUILD_ASSERT(DT_PROP(DT_NODELABEL(kscan0), debounce_press_ms) > 0);
BUILD_ASSERT(CONFIG_ZMK_KSCAN_DEBOUNCE_PRESS_MS != 0);
static int64_t deadline;
static int arm_recovery(void) {
    deadline = k_uptime_get() + 3000;
    return 0;
}
SYS_INIT(arm_recovery, APPLICATION, 89);

static atomic_t held;
static atomic_t since;
static atomic_t startup;
static void confirm(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(hold, confirm);

static void confirm(struct k_work *work) {
    unsigned keys = atomic_get(&held);
    bool usb = nrf_power_usbregstatus_vbusdet_get(NRF_POWER);
    bool boot = keys == CORNER && atomic_get(&startup);
    enum recovery_action action = boot && usb ? LOADER : local_action(keys, usb);
    uint32_t age = k_uptime_get_32() - (uint32_t)atomic_get(&since);
    if (action == NONE || age < (boot ? 1500u : 3000u)) {
        return;
    }
    if (action == RESTART) {
        sys_reboot(SYS_REBOOT_COLD);
    } else if (bootmode_set(BOOT_MODE_TYPE_BOOTLOADER) == 0) {
        sys_reboot(SYS_REBOOT_WARM);
    }
}

static int recovery(const zmk_event_t *event) {
    const struct zmk_position_state_changed *pos = as_zmk_position_state_changed(event);
    if (!pos || pos->source != ZMK_POSITION_STATE_CHANGE_SOURCE_LOCAL) {
        return ZMK_EV_EVENT_BUBBLE;
    }
    const bool left = IS_ENABLED(CONFIG_BOARD_HATSU_LEFT);
    unsigned bit = pos->position == (left ? 48 : 51) ? DOT :
                   pos->position == (left ? 0 : 11) ? CORNER :
                   pos->position == (left ? 2 : 9) ? RESET_KEY : 0;
    if (bit) {
        bool usb = nrf_power_usbregstatus_vbusdet_get(NRF_POWER);
        atomic_set(&since, k_uptime_get_32());
        unsigned keys = pos->state ? atomic_or(&held, bit) | bit : atomic_and(&held, ~bit) & ~bit;
        bool boot = keys == CORNER && pos->state && pos->timestamp < deadline;
        atomic_set(&startup, boot);
        if (boot || local_action(keys, usb) != NONE) {
            k_work_reschedule(&hold, K_MSEC(boot ? 1500 : 3000));
        } else {
            k_work_cancel_delayable(&hold);
        }
    }
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(hatsu_recovery, recovery);
ZMK_SUBSCRIPTION(hatsu_recovery, zmk_position_state_changed);
