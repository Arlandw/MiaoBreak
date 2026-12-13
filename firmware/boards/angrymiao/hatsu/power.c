// SPDX-License-Identifier: MIT
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/pm/device.h>
#include <zephyr/sys/poweroff.h>
#include <hal/nrf_gpio.h>
#include <hal/nrf_power.h>
#include <zmk/activity.h>
#include <zmk/events/position_state_changed.h>
#include <zmk/pm.h>
#include <zmk/workqueue.h>
#include "power_policy.h"
#include "recovery.h"

BUILD_ASSERT(IS_ENABLED(CONFIG_PM_DEVICE_SYSTEM_MANAGED));
BUILD_ASSERT(!IS_ENABLED(CONFIG_ZMK_SLEEP));
#define MATRIX DT_NODELABEL(kscan0)
#define PIN(node, prop, idx) NRF_GPIO_PIN_MAP(DT_PROP(DT_GPIO_CTLR_BY_IDX(node, prop, idx), port), DT_GPIO_PIN_BY_IDX(node, prop, idx))
#define ENTRY(node, prop, idx) PIN(node, prop, idx),
static const uint8_t columns[] = {DT_FOREACH_PROP_ELEM(MATRIX, col_gpios, ENTRY)};
static const uint8_t rows[] = {DT_FOREACH_PROP_ELEM(MATRIX, row_gpios, ENTRY)};
BUILD_ASSERT(ARRAY_SIZE(columns) == 4 && ARRAY_SIZE(rows) == 8);
BUILD_ASSERT(DT_PROP(MATRIX, wakeup_source));

static atomic_t last_use;
static ATOMIC_DEFINE(held, 52);

void hatsu_power_peer_activity(void) {
    atomic_set(&last_use, k_uptime_get_32());
}

static int note_key(const zmk_event_t *event) {
    const struct zmk_position_state_changed *pos = as_zmk_position_state_changed(event);
    if (pos->source == ZMK_POSITION_STATE_CHANGE_SOURCE_LOCAL && pos->position < 52) {
        atomic_set_bit_to(held, pos->position, pos->state);
    }
    hatsu_power_peer_activity();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(hatsu_power, note_key);
ZMK_SUBSCRIPTION(hatsu_power, zmk_position_state_changed);

// Never reconfigure the scanner. Require row-to-column interrupt mode.
static bool matrix_ready(void) {
    const struct device *scan = DEVICE_DT_GET(MATRIX);
    if (!device_is_ready(scan) || !pm_device_wakeup_is_enabled(scan)) {
        return false;
    }
    for (size_t i = 0; i < ARRAY_SIZE(rows); i++) {
        if (nrf_gpio_pin_dir_get(rows[i]) != NRF_GPIO_PIN_DIR_OUTPUT ||
            !nrf_gpio_pin_out_read(rows[i])) {
            return false;
        }
    }
    for (size_t i = 0; i < ARRAY_SIZE(columns); i++) {
        if (nrf_gpio_pin_sense_get(columns[i]) != NRF_GPIO_PIN_SENSE_HIGH ||
            nrf_gpio_pin_read(columns[i])) {
            return false;
        }
    }
    return true;
}

static void check_sleep(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(timer_work, check_sleep);

#ifdef HATSU_COMPANION
static atomic_t sleep_index;
static const uint8_t minutes[] = {15, 5, 30, 60};

uint8_t hatsu_sleep_index(void) { return atomic_get(&sleep_index); }
void hatsu_sleep_select(uint8_t index) {
    if (index < ARRAY_SIZE(minutes) && atomic_set(&sleep_index, index) != index) {
        hatsu_power_peer_activity();
        k_work_reschedule(&timer_work, K_MINUTES(minutes[index]));
    }
}
#endif

static uint32_t remaining(void) {
    uint32_t last = atomic_get(&last_use);
#ifdef HATSU_COMPANION
    uint32_t limit = minutes[hatsu_sleep_index()] * 60000u;
    uint32_t age = k_uptime_get_32() - last;
    return age < limit ? limit - age : 0;
#else
    return sleep_remaining(k_uptime_get_32(), last);
#endif
}

static bool armed(void) {
    bool down = false;
    for (size_t i = 0; i < ARRAY_SIZE(held); i++) {
        down |= atomic_get(&held[i]) != 0;
    }
    return sleep_allowed(remaining(), zmk_activity_get_state() == ZMK_ACTIVITY_IDLE,
                         nrf_power_usbregstatus_vbusdet_get(NRF_POWER),
                         nrf_gpio_pin_out_read(PIN(DT_NODELABEL(lights), en_gpios, 0)),
                         down, matrix_ready());
}

static void check_sleep(struct k_work *work) {
    uint32_t delay = remaining();
    if (!delay && armed()) {
        int rc = zmk_pm_suspend_devices();
        unsigned int key = irq_lock();
        if (rc == 0 && armed()) {
            hatsu_before_reset();
            sys_poweroff();
        }
        irq_unlock(key);
        zmk_pm_resume_devices();
    }
    k_work_schedule(&timer_work, delay ? K_MSEC(delay) : K_SECONDS(30));
}

static int start_sleep_timer(void) {
    hatsu_power_peer_activity();
    k_work_schedule(&timer_work, K_MSEC(HATSU_SLEEP_MS));
    return 0;
}
SYS_INIT(start_sleep_timer, APPLICATION, 99);
