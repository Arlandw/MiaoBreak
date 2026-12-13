// Host substitutes for the radio, bond list and Studio queues.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <sys/types.h>
#define H_UUID(n) n
#define BT_ATT_ERR_AUTHORIZATION 1
#define BT_ATT_ERR_INVALID_ATTRIBUTE_LEN 2
#define BT_ATT_ERR_VALUE_NOT_ALLOWED 3
#define BT_GATT_ERR(n) (-(n))
#define BT_SECURITY_L2 2
#define BT_ID_DEFAULT 0
#define ZMK_TRANSPORT_BLE 1
#define ZMK_STUDIO_CORE_LOCK_STATE_UNLOCKED 1
#define FRAMING_SOF 171
#define FRAMING_ESC 172
#define FRAMING_EOF 173
#define MIN(a,b) ((a)<(b)?(a):(b))
#define atomic_get(p) (*(p))
#define atomic_set(p,v) (*(p)=(v))
#define atomic_clear(p) atomic_set(p,0)
#define k_spin_lock(p) ((void)(p),0)
#define k_spin_unlock(p,k) ((void)(k))
#define k_uptime_get() 100
#define sys_get_le16(p) ((p)[0]+256*(p)[1])
#define sys_put_le16(v,p) do { (p)[0]=(v); (p)[1]=(v)>>8; } while(0)
typedef int atomic_t, k_spinlock_key_t, bt_addr_le_t, zmk_event_t;
struct k_spinlock { int x; };
struct bt_conn { int level; } host={2}, other={2};
struct bt_gatt_attr { uintptr_t user_data; };
struct bt_bond_info { bt_addr_le_t addr; } bond={1};
struct zmk_endpoint_instance { int transport; struct { int profile_index; } ble; } endpoint={1,{0}};
struct ring_buf { uint8_t data[4096]; size_t size; } rx;
static int is_open=1, notified, changes;
static int zmk_studio_core_get_lock_state(void) { return is_open; }
static void zmk_studio_core_lock(void) { is_open=0; }
static void zmk_studio_core_reschedule_lock_timeout(void) {}
static struct zmk_endpoint_instance zmk_endpoint_get_selected(void) { return endpoint; }
static int zmk_ble_active_profile_index(void) { return 0; }
static int bt_conn_get_security(struct bt_conn *c) { return c->level; }
static struct bt_conn *zmk_ble_active_profile_conn(void) { return &host; }
static void bt_conn_unref(struct bt_conn *c) {}
static bt_addr_le_t *zmk_ble_active_profile_addr(void) { static int addr=1; return &addr; }
#define bt_addr_le_cmp(a,b) (*(a)!=*(b))
#define bt_foreach_bond(id,fn,arg) fn(&bond,arg)
#define as_zmk_studio_core_lock_state_changed(e) (*(e))
#define ZMK_EV_EVENT_BUBBLE 0
#define ZMK_LISTENER(...)
#define ZMK_SUBSCRIPTION(...)
#define ring_buf_space_get(q) (sizeof((q)->data)-(q)->size)
#define ring_buf_is_empty(q) (!(q)->size)
#define ring_buf_reset(q) ((q)->size=0)
static void ring_buf_put(struct ring_buf *q,const uint8_t *p,size_t n) {
    assert(ring_buf_space_get(q)>=n);
    memcpy(q->data+q->size,p,n); q->size+=n;
}
static size_t ring_buf_get(struct ring_buf *q,uint8_t *p,size_t n) {
    n=MIN(q->size,n); memcpy(p,q->data,n); q->size-=n;
    memmove(q->data,q->data+n,q->size); return n;
}
static struct ring_buf *zmk_rpc_get_rx_buf(void) { return &rx; }
#define zmk_rpc_rx_notify() (++notified)
static int bt_gatt_attr_read(struct bt_conn *c,const struct bt_gatt_attr *attr,void *out,
                            uint16_t len,uint16_t offset,const void *p,size_t n) {
    if (offset>n) return -1;
    len=MIN(len,n-offset);
    memcpy(out,(const uint8_t *)p+offset,len);
    return len;
}
static int hatsu_wireless_write(int id,const uint8_t *data) { ++changes; return 0; }
static int hatsu_wireless_read(int id,uint8_t *data) {
    if(id==4 && !is_open) return -1;
    memset(data,0,16); data[0]=id; return 0;
}
#include "transport.inc"

int send_chunk(const uint8_t *p,int n) { return rpc_write(&host,NULL,p,n,0,0); }
int read_chunk(uint8_t *p) { return rpc_read(&host,NULL,p,24,0); }
int take_frame(uint8_t *p) { return ring_buf_get(&rx,p,128); }
void respond(const uint8_t *p,int n) {
    struct ring_buf q={0};
    tx_begin();
    while (n) {
        int part=MIN(n,17);
        ring_buf_put(&q,p,part);
        n-=part; p+=part;
        tx(&q,part,!n,NULL);
    }
}
void guards(void) {
    struct bt_gatt_attr attr={1};
    uint8_t data[16]={1};
    assert(!selected(&host));
    start();
    assert(selected(&host) && !selected(&other));
    host.level=1; assert(!selected(&host)); host.level=2;
    bond.addr=2; assert(!selected(&host)); bond.addr=1;
    endpoint.transport=0; assert(!selected(&host)); endpoint.transport=1;
    endpoint.ble.profile_index=1; assert(!selected(&host)); endpoint.ble.profile_index=0;
    assert(write_report(&host,&attr,data,16,0,0)==16 && changes==1);
    int ev=0; profile_event(&ev);
    assert(!is_open && write_report(&host,&attr,data,16,0,0)<0 && changes==1);
    assert(read_report(&host,&attr,data,16,0)==16);
    attr.user_data=4; assert(read_report(&host,&attr,data,16,0)<0);
    uint8_t p[]={3,0,171,1,173};
    assert(send_chunk(p,5)<0);
    is_open=1;
    assert(send_chunk(p,4)==4 && !notified);
    assert(send_chunk((uint8_t[]){3,1,173},3)<0 && !notified);
    stop(); start();
    assert(send_chunk((uint8_t[]){3,2,173},3)<0 && !notified);
    assert(send_chunk((uint8_t[]){3,0,171,172,173},5)<0 && !notified);
    assert(send_chunk(p,5)==5 && notified==1);
    assert(send_chunk(p,5)<0);
    uint8_t huge[4097]={171,10};
    respond(huge,sizeof(huge));
    assert(!available);
    ring_buf_reset(&rx);
    stop(); start();
}
