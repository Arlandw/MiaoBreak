// Host shim for the real report handlers. No USB, flash or keyboard access.
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <zlib.h>
#include "actions.h"
typedef int atomic_t;
#define atomic_get(x) (*(x))
#define atomic_set(x,y) (*(x)=(y))
#define atomic_clear(x) atomic_set(x,0)
#define ZMK_STUDIO_CORE_LOCK_STATE_UNLOCKED 1
int unlocked = 1, writes, fail_save, occupied;
struct k_msgq { int unused; } zmk_behavior_queue_msgq;
static int k_msgq_num_used_get(struct k_msgq *q) { return occupied == 4; }
bool hatsu_timing_idle(void) { return occupied != 1; }
bool hatsu_dances_idle(void) { return occupied != 2; }
bool hatsu_combos_idle(void) { return occupied != 3; }
void hatsu_combos(const struct actions *p) { assert(valid_actions(p)); }
static int zmk_studio_core_get_lock_state(void) { return unlocked; }
static uint32_t crc32_ieee(const uint8_t *p,size_t n) { return crc32(0,p,n); }
static uint32_t sys_get_le32(const uint8_t *p) { uint32_t v; memcpy(&v,p,4); return v; }
static void sys_put_le32(uint32_t v,uint8_t *p) { memcpy(p,&v,4); }
static struct actions store;
struct actions active;
typedef int (*settings_read_cb)(void *,void *,size_t);
static int fetch(void *arg,void *dest,size_t n) { memcpy(dest,&store,n); return n; }
static int settings_load_subtree_direct(const char *path,
        int (*fn)(const char *,size_t,settings_read_cb,void *,void *),void *p) {
    return writes ? fn(NULL,sizeof(store),fetch,NULL,p) : 0;
}
static int settings_subsys_init(void) { return 0; }
static int settings_save_one(const char *path,const void *p,size_t n) {
    assert(n == sizeof(store));
    if (fail_save) return -EIO;
    memcpy(&store,p,n);
    writes++;
    return 0;
}
struct k_work { void (*fn)(struct k_work *); };
#define K_WORK_DEFINE(name, cb) struct k_work name = {cb}
static struct k_work *queued;
static int k_work_submit(struct k_work *work) { queued = work; return 1; }
void hatsu_macros(const struct actions *p) { active = *p; }
void hatsu_timing(const struct actions *p) { assert(valid_actions(p)); }
void hatsu_dances(const struct actions *p) { assert(valid_actions(p)); }
#include "actions.c"
void reboot(void) {
    memset(&saved,0,sizeof(saved));
    cursor = next = 0;
    hatsu_actions_init();
}
void report(uint8_t *out) {
    uint8_t *p;
    int32_t n;
    actions_get(&p,&n);
    assert(n==16);
    memcpy(out,p,n);
    if (queued) {
        queued->fn(queued);
        queued = NULL;
    }
}
