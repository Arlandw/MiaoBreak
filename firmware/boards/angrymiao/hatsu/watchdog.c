// SPDX-License-Identifier: MIT
#include <zephyr/kernel.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/sys/poweroff.h>
#include <zephyr/sys/reboot.h>
#include <hal/nrf_gpio.h>
#include <hal/nrf_power.h>
#include <zmk/workqueue.h>
#include "recovery.h"

#define LED_EN NRF_GPIO_PIN_MAP(1, 8)
#define ROW NRF_GPIO_PIN_MAP(1, 15)
#define COL NRF_GPIO_PIN_MAP(0, 29)
BUILD_ASSERT(CONFIG_ZMK_BOOTMODE_BOOTLOADER_MAGIC_VALUE == 0x57);
BUILD_ASSERT(DT_GPIO_PIN(DT_NODELABEL(lights), en_gpios) == 8);
BUILD_ASSERT(DT_SAME_NODE(DT_GPIO_CTLR(DT_NODELABEL(lights), en_gpios), DT_NODELABEL(gpio1)));

static void quiesce(void) {
    nrf_gpio_pin_clear(LED_EN);
    nrf_gpio_cfg_output(LED_EN);
    if (NRF_WDT->RUNSTATUS) {
        NRF_WDT->RR[0] = WDT_RR_RR_Reload;
        NRF_WDT->RR[1] = WDT_RR_RR_Reload;
    }
}

void hatsu_before_reset(void) {
    quiesce();
    NRF_POWER->GPREGRET2 = 0;
}

// Also cover ZMK's mapped sys_reset and bootloader behaviors.
extern FUNC_NORETURN void __real_sys_reboot(int type);
FUNC_NORETURN void __wrap_sys_reboot(int type) {
    (void)irq_lock();
    hatsu_before_reset();
    __real_sys_reboot(type);
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf) {
    __disable_irq();
    quiesce();
    unsigned failures = crash_count(NRF_POWER->GPREGRET2) + 1;
    NRF_POWER->GPREGRET2 = CRASH_MAGIC | MIN(failures, CRASH_LIMIT);
    NVIC_SystemReset();
}

static bool vbus(void) {
    return nrf_power_usbregstatus_vbusdet_get(NRF_POWER);
}

static int early_escape(void) {
    quiesce();
    unsigned failures = boot_failures(NRF_POWER->GPREGRET2,
                                      NRF_POWER->RESETREAS & POWER_RESETREAS_DOG_Msk);
    NRF_POWER->RESETREAS = POWER_RESETREAS_DOG_Msk;
    bool trap = failures >= CRASH_LIMIT;
    NRF_POWER->GPREGRET2 = CRASH_MAGIC | STARTING | MIN(failures, CRASH_LIMIT);
    if (!trap && !vbus()) {
        return 0;
    }

    // The two halves wire their outside top corner to the same physical pair.
    nrf_gpio_cfg_input(COL, NRF_GPIO_PIN_PULLDOWN);
    nrf_gpio_pin_set(ROW);
    nrf_gpio_cfg_output(ROW);
    k_busy_wait(50);
    bool held = nrf_gpio_pin_read(COL);
    for (int i = 0; !trap && held && i < 150; ++i) {
        k_busy_wait(10000);
        held = vbus() && nrf_gpio_pin_read(COL);
    }
    if (trap && !vbus()) {
        // Leave a physical wake path even before normal matrix init. A stuck
        // corner wakes on release instead of immediately retriggering.
        nrf_gpio_cfg_sense_input(COL, NRF_GPIO_PIN_PULLDOWN,
            nrf_gpio_pin_read(COL) ? NRF_GPIO_PIN_SENSE_LOW : NRF_GPIO_PIN_SENSE_HIGH);
        hatsu_before_reset();
        sys_poweroff();
    }
    nrf_gpio_cfg_default(ROW);
    nrf_gpio_cfg_default(COL);
    if ((held || trap) && vbus()) {
        hatsu_before_reset();
        NRF_POWER->GPREGRET = CONFIG_ZMK_BOOTMODE_BOOTLOADER_MAGIC_VALUE;
        NVIC_SystemReset();
    }
    return 0;
}
SYS_INIT(early_escape, PRE_KERNEL_1, 0);

static const struct device *const wdt = DEVICE_DT_GET(DT_NODELABEL(wdt0));
static void heartbeat(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(system_feed, heartbeat);
static K_WORK_DELAYABLE_DEFINE(low_feed, heartbeat);
static atomic_t healthy;

static void heartbeat(struct k_work *work) {
    bool low = work == &low_feed.work;
    if (wdt_feed(wdt, low ? 1 : 0)) {
        return; // Let hardware reset us if either channel fails.
    }
    if (k_uptime_get() >= 15000 && atomic_or(&healthy, low ? 2 : 1) == (low ? 1 : 2)) {
        NRF_POWER->GPREGRET2 = 0;
    }
    k_work_schedule_for_queue(low ? zmk_workqueue_lowprio_work_q() : &k_sys_work_q,
                              low ? &low_feed : &system_feed, K_SECONDS(2));
}

static int start_watchdog(void) {
    const struct wdt_timeout_cfg cfg = {.window = {.max = 10000}, .flags = WDT_FLAG_RESET_SOC};
    if (!device_is_ready(wdt) || wdt_install_timeout(wdt, &cfg) != 0 ||
        wdt_install_timeout(wdt, &cfg) != 1 || wdt_setup(wdt, WDT_OPT_PAUSE_HALTED_BY_DBG)) {
        k_panic();
    }
    return 0;
}
SYS_INIT(start_watchdog, PRE_KERNEL_2, 99);

static int start_feeds(void) {
    k_work_schedule(&system_feed, K_NO_WAIT);
    k_work_schedule_for_queue(zmk_workqueue_lowprio_work_q(), &low_feed, K_NO_WAIT);
    return 0;
}
SYS_INIT(start_feeds, POST_KERNEL, 99);
