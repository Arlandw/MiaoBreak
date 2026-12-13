// SPDX-License-Identifier: MIT
// Never write charger or profile registers. Optional CW2015 wake at boot only.
#define DT_DRV_COMPAT cellwise_cw2015
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/sys/atomic.h>
#include "hatsu.h"

static const struct i2c_dt_spec bus = I2C_DT_SPEC_INST_GET(0);
static uint8_t charge;
static atomic_t valid;

#ifdef HATSU_GAUGE_WAKE
#include "gauge_wake.h"
BUILD_ASSERT(DT_INST_REG_ADDR(0) == 0x62);

static int read_byte(uint8_t reg, uint8_t *value) {
    return i2c_reg_read_byte_dt(&bus, reg, value);
}

static int write_byte(uint8_t reg, uint8_t value) {
    return i2c_reg_write_byte_dt(&bus, reg, value);
}

// A failed wake must not disable the keyboard or the independent charger read.
static bool check_mode;
static bool gauge_ready(void) {
    if (check_mode) {
        uint8_t mode;
        return !read_byte(CW2015_MODE, &mode) && mode == 0;
    }
    return true;
}
#endif

#ifdef HATSU_DIAGNOSTICS
#include "diagnostics.h"
static void measure_cell(struct hatsu_sample *s) {
#ifdef HATSU_GAUGE_WAKE
    if (!gauge_ready()) {
        s->flags |= VOLTAGE_IO | SOC_IO;
        return;
    }
#endif
    // Read each register pair together. Preserve valid channels on partial failure.
    if (i2c_burst_read_dt(&bus, 0x02, s->vcell, 2)) {
        s->flags |= VOLTAGE_IO;
    } else if (s->vcell[0] & 0xc0) {
        s->flags |= VOLTAGE_RANGE;
    }
    if (i2c_burst_read_dt(&bus, 0x04, s->soc, 2)) {
        s->flags |= SOC_IO;
    } else if (s->soc[0] > 100) {
        s->flags |= SOC_RANGE;
    }
#ifdef HATSU_GAUGE_WAKE
    if (!(s->flags & VOLTAGE_IO) && !s->vcell[0] && !s->vcell[1]) {
        s->flags |= VOLTAGE_RANGE | SOC_RANGE;
    }
#endif
}

void hatsu_measure(struct hatsu_sample *s) {
    *s = (struct hatsu_sample){.flags = SAMPLE_PRESENT};
    measure_cell(s);
    uint8_t part;
    if (i2c_reg_read_byte(bus.bus, 0x6b, 0x0b, &part)) {
        s->flags |= CHARGER_IO;
    } else if ((part & 0x7c) != 0x14) {
        s->flags |= CHARGER_ID;
    } else if (i2c_reg_read_byte(bus.bus, 0x6b, 0x08, &s->charger)) {
        s->flags |= CHARGER_IO;
    }
}
#endif

bool hatsu_gauge_valid(void) { return atomic_get(&valid) != 0; }

// The charger shares the gauge bus. Do not enter host mode, adjust limits,
// or read the fault latch. A missing part must not interfere with the gauge.
bool hatsu_charging(void) {
    uint8_t part, status;
    return i2c_is_ready_dt(&bus) &&
           i2c_reg_read_byte(bus.bus, 0x6b, 0x0b, &part) == 0 &&
           (part & 0x7c) == 0x14 &&
           i2c_reg_read_byte(bus.bus, 0x6b, 0x08, &status) == 0 &&
           hatsu_charge_active(part, status);
}

static int fetch(const struct device *dev, enum sensor_channel channel) {
    if (channel != SENSOR_CHAN_ALL && channel != SENSOR_CHAN_GAUGE_STATE_OF_CHARGE) {
        return -ENOTSUP;
    }
#ifdef HATSU_GAUGE_WAKE
    uint8_t voltage[2];
    if (!gauge_ready() || i2c_burst_read_dt(&bus, 0x02, voltage, sizeof(voltage)) ||
        (voltage[0] & 0xc0) || !(voltage[0] || voltage[1])) {
        atomic_clear(&valid);
        return -EIO;
    }
#endif
    uint8_t value;
    int rc = i2c_reg_read_byte_dt(&bus, 0x04, &value);
    if (rc) {
        atomic_clear(&valid);
        return rc;
    }
    if (hatsu_charge_band(value) < 0) {
        atomic_clear(&valid);
        return -ERANGE;
    }
    charge = value;
    atomic_set(&valid, 1);
    return 0;
}

static int get(const struct device *dev, enum sensor_channel channel, struct sensor_value *out) {
    if (channel != SENSOR_CHAN_GAUGE_STATE_OF_CHARGE) {
        return -ENOTSUP;
    }
    *out = (struct sensor_value){.val1 = charge};
    return 0;
}

static int init(const struct device *dev) {
#ifdef HATSU_GAUGE_WAKE
    if (!i2c_is_ready_dt(&bus)) {
        return -ENODEV;
    }
    check_mode = hatsu_wake_gauge(read_byte, write_byte) != 0;
    return 0;
#else
    return i2c_is_ready_dt(&bus) ? 0 : -ENODEV;
#endif
}

static DEVICE_API(sensor, api) = {.sample_fetch = fetch, .channel_get = get};
SENSOR_DEVICE_DT_INST_DEFINE(0, init, NULL, NULL, NULL, POST_KERNEL,
                             CONFIG_SENSOR_INIT_PRIORITY, &api);
