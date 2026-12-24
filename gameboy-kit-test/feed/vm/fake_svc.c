// SPDX-License-Identifier: GPL-2.0
/* Emulated board only: the kernel's service layer, the boot firmware's hand-over code and a simple SDM behind it. */
#include <linux/arm-smccc.h>
#include <linux/delay.h>
#include <linux/firmware/intel/stratix10-smc.h>
#include <linux/firmware/intel/stratix10-svc-client.h>
#include <linux/kfifo.h>
#include <linux/kthread.h>
#include <linux/ktime.h>
#include <linux/list.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/vmalloc.h>

/* The model of the SDM: takes `rate` bytes a microsecond, hangs for good when it runs dry in one of the places in dry_from..dry_to for more than dry_us. */
static uint start_ms = 60, rate = 150, dry_us, dry_from, dry_to = ~0u;
module_param(start_ms, uint, 0644); module_param(rate, uint, 0644); module_param(dry_us, uint, 0644); module_param(dry_from, uint, 0644); module_param(dry_to, uint, 0644);
static bool hung;
module_param(hung, bool, 0644);
static uint data_calls;	/* secure calls that handed data on, in the last load */
module_param(data_calls, uint, 0444);
static uint consumed;
module_param(consumed, uint, 0444);

static struct { u32 bytes; u64 at; } queue[64];
static uint head, tail, answers;
static u64 busy_until;
static uint dry_max;	/* microseconds: the longest time the SDM waited for more in the middle of a core */
module_param(dry_max, uint, 0644);

static void sdm(void)
{
	u64 now = ktime_get_ns();

	while (!hung && head != tail) {
		u64 at = queue[head % 64].at, start = max(busy_until, at), end;

		if (dry_us && consumed && at > busy_until + (u64)dry_us * 1000 && consumed >= dry_from && consumed <= dry_to) {
			hung = true;
			break;
		}
		if (consumed && at > busy_until)
			dry_max = max_t(uint, dry_max, (at - busy_until) / 1000);
		end = start + (u64)queue[head % 64].bytes * 1000 / rate;
		if (end > now)
			break;
		busy_until = end; consumed += queue[head++ % 64].bytes; answers++;
	}
}

/* What the firmware's code below wants from its surroundings. */
#define FPGA_CONFIG_BUFFER_SIZE 4
#define MBOX_RECONFIG_DATA 8
#define CMD_INDIRECT 1
#define MBOX_NO_RESPONSE -2
#define MBOX_TIMEOUT -2047
#define NO_REQUEST 0
#define ARRAY_SIZE_ ARRAY_SIZE
#define PLAT_SOCFPGA_AGILEX5 1
#define PLATFORM_MODEL 1
struct fpga_config_info { u32 addr; int size; int size_written; u32 write_requested; int subblocks_sent; int block_number; };
static struct fpga_config_info fpga_config_buffers[FPGA_CONFIG_BUFFER_SIZE];
static int current_block, current_buffer, max_blocks, request_type;
static u32 send_id, bytes_per_block, blocks_submitted;
static u32 last_end;
static int mailbox_send_cmd_async(u32 *job, u32 cmd, u32 *args, unsigned int len, unsigned int indirect)
{
	BUG_ON(cmd != MBOX_RECONFIG_DATA || len != 3 || tail - head >= 4);
	sdm(); queue[tail % 64].bytes = args[2]; queue[tail++ % 64].at = ktime_get_ns(); last_end = args[1] + args[2];
	*job = (*job + 1) % 16;
	return 0;
}
static int mailbox_read_response(u32 *job, u32 *resp, unsigned int *resp_len)
{
	sdm(); *resp_len = 0;
	if (!answers)
		return MBOX_NO_RESPONSE;
	answers--;
	return 0;
}
static void mailbox_clear_response(void) { }
static void intel_smmu_hps_remapper_init(uint64_t *mem) { }
static bool is_address_in_ddr_range(uint64_t addr, uint64_t size) { return addr >= 0x80000000 && addr + size <= 0xa0000000; }
#include "bl31_part.inc"

#define FPGA_CONFIG_DATA_CLAIM_TIMEOUT_MS 2000	/* as in the patched stratix10-svc.c */
void fake_smc(unsigned long a0, unsigned long a1, unsigned long a2, unsigned long a3, unsigned long a4, unsigned long a5, unsigned long a6, unsigned long a7, struct arm_smccc_res *res);
void fake_smc(unsigned long a0, unsigned long a1, unsigned long a2, unsigned long a3, unsigned long a4, unsigned long a5, unsigned long a6, unsigned long a7, struct arm_smccc_res *res)
{
	u32 done[3] = {}, count = 0, job;
	static DEFINE_SPINLOCK(one);
	uint tail_was;

	WARN_ON(raw_smp_processor_id() != 0);
	memset(res, 0, sizeof(*res));
	spin_lock(&one);
	tail_was = tail;
	switch (a0) {
	case INTEL_SIP_SMC_FPGA_CONFIG_START:
		mdelay(start_ms);
		if (hung) { res->a0 = INTEL_SIP_SMC_STATUS_ERROR; break; }
		memset(fpga_config_buffers, 0, sizeof(fpga_config_buffers));
		head = tail = tail_was = answers = 0; busy_until = 0; consumed = 0; data_calls = 0;
		max_blocks = 4; bytes_per_block = 1048560; blocks_submitted = current_block = current_buffer = 0;
		break;
	case INTEL_SIP_SMC_FPGA_CONFIG_WRITE:
		res->a0 = intel_fpga_config_write(a1, a2);
		break;
	case INTEL_SIP_SMC_FPGA_CONFIG_COMPLETED_WRITE:
		res->a0 = intel_fpga_config_completed_write(done, &count, &job);
		if (count) { res->a0 = 0; res->a1 = done[0]; res->a2 = done[1]; res->a3 = done[2]; }
		break;
	case INTEL_SIP_SMC_FPGA_CONFIG_ISDONE:
		sdm(); res->a0 = hung ? INTEL_SIP_SMC_STATUS_ERROR : head == tail && consumed ? 0 : INTEL_SIP_SMC_STATUS_BUSY;
		break;
	case INTEL_SIP_SMC_MBOX_SEND_CMD:
		if (hung) { mdelay(100); res->a0 = INTEL_SIP_SMC_STATUS_ERROR; res->a1 = 2047; break; }
		*(u32 *)phys_to_virt(a5) = a1 == 0x10 ? 0x4362c0dd : 0x10000000; res->a2 = 1;
		break;
	default:
		res->a0 = 0x0f;
	}
	if (tail != tail_was)
		data_calls++;
	spin_unlock(&one);
}
EXPORT_SYMBOL_GPL(fake_smc);

/* The service layer: what stratix10-svc.c does for the FPGA manager. */
struct mem { struct list_head node; void *va; u32 pa; size_t size; };
struct data { u32 paddr; size_t size; u32 command; };
struct stratix10_svc_chan { struct stratix10_svc_client *scl; struct task_struct *task; struct kfifo fifo; spinlock_t lock; };
static LIST_HEAD(mems);
static DEFINE_MUTEX(mem_lock);
static u32 next_pa = 0x1000000;
static struct stratix10_svc_chan chan0;

static void *pa_to_va(u32 pa)
{
	struct mem *m; void *va = NULL;

	mutex_lock(&mem_lock);
	list_for_each_entry(m, &mems, node) if (m->pa == pa) va = m->va;
	mutex_unlock(&mem_lock);
	return va;
}

static void claim(struct stratix10_svc_chan *chan, struct stratix10_svc_cb_data *cb)
{
	unsigned long timeout = msecs_to_jiffies(FPGA_CONFIG_DATA_CLAIM_TIMEOUT_MS), deadline = jiffies + timeout;
	void *got[4] = {}; int n = 0, was; struct arm_smccc_res res;

	do {
		if (kthread_should_stop()) return;
		was = n; fake_smc(INTEL_SIP_SMC_FPGA_CONFIG_COMPLETED_WRITE, 0, 0, 0, 0, 0, 0, 0, &res);
		if (res.a0 == INTEL_SIP_SMC_STATUS_OK) {
			if (!res.a1) {
				cb->status = BIT(SVC_STATUS_BUFFER_DONE); cb->kaddr1 = got[0]; cb->kaddr2 = got[1]; cb->kaddr3 = got[2]; cb->kaddr4 = got[3];
				chan->scl->receive_cb(chan->scl, cb); return;
			}
			/* The firmware gives the address without the offset the submission added. Here both are the same. */
			if (n < 4) got[n++] = pa_to_va(res.a1);
			if (res.a2 && n < 4) got[n++] = pa_to_va(res.a2);
			if (res.a3 && n < 4) got[n++] = pa_to_va(res.a3);
			if (n > was) deadline = jiffies + timeout;
		} else if (res.a0 != INTEL_SIP_SMC_STATUS_BUSY) break;
		usleep_range(1000, 2000);
	} while (time_before(jiffies, deadline) && !kthread_should_stop());
	if (kthread_should_stop()) return;
	pr_err("fake service: buffer claim failed, status 0x%lx\n", res.a0);
	memset(cb, 0, sizeof(*cb)); cb->status = BIT(SVC_STATUS_ERROR); chan->scl->receive_cb(chan->scl, cb);
}

static int service(void *arg)
{
	struct stratix10_svc_chan *chan = arg; struct data d; struct stratix10_svc_cb_data cb; struct arm_smccc_res res; int polls;
	static u32 version = 0x1234;

	while (!kthread_should_stop()) {
		if (!kfifo_out_spinlocked(&chan->fifo, &d, sizeof(d), &chan->lock)) { cond_resched(); continue; }
		memset(&cb, 0, sizeof(cb));
		switch (d.command) {
		case COMMAND_RECONFIG_DATA_CLAIM: claim(chan, &cb); continue;
		case COMMAND_RECONFIG: fake_smc(INTEL_SIP_SMC_FPGA_CONFIG_START, 0, 0, 0, 0, 0, 0, 0, &res); break;
		case COMMAND_RECONFIG_DATA_SUBMIT: fake_smc(INTEL_SIP_SMC_FPGA_CONFIG_WRITE, d.paddr, d.size, 0, 0, 0, 0, 0, &res); break;
		case COMMAND_RECONFIG_STATUS:
			for (polls = 0; polls < 40; polls++) { fake_smc(INTEL_SIP_SMC_FPGA_CONFIG_ISDONE, 0, 0, 0, 0, 0, 0, 0, &res); if (res.a0 != INTEL_SIP_SMC_STATUS_BUSY) break; msleep(20); }
			cb.status = res.a0 ? BIT(SVC_STATUS_ERROR) : BIT(SVC_STATUS_COMPLETED); chan->scl->receive_cb(chan->scl, &cb); continue;
		case COMMAND_FIRMWARE_VERSION: cb.status = BIT(SVC_STATUS_OK); cb.kaddr1 = &version; chan->scl->receive_cb(chan->scl, &cb); continue;
		default: pr_err("fake service: command %u\n", d.command); continue;
		}
		if (res.a0 == INTEL_SIP_SMC_STATUS_OK) cb.status = d.command == COMMAND_RECONFIG ? BIT(SVC_STATUS_OK) : BIT(SVC_STATUS_BUFFER_SUBMITTED);
		else if (res.a0 == INTEL_SIP_SMC_STATUS_BUSY) { claim(chan, &cb); continue; }
		else cb.status = BIT(SVC_STATUS_ERROR);
		chan->scl->receive_cb(chan->scl, &cb);
	}
	return 0;
}

struct stratix10_svc_chan *stratix10_svc_request_channel_byname(struct stratix10_svc_client *client, const char *name) { chan0.scl = client; return &chan0; }
EXPORT_SYMBOL_GPL(stratix10_svc_request_channel_byname);
void stratix10_svc_free_channel(struct stratix10_svc_chan *chan) { chan->scl = NULL; }
EXPORT_SYMBOL_GPL(stratix10_svc_free_channel);
void *stratix10_svc_allocate_memory(struct stratix10_svc_chan *chan, size_t size)
{
	struct mem *m = kzalloc(sizeof(*m), GFP_KERNEL);

	m->va = vzalloc(size); m->size = size; m->pa = 0x80000000 + ALIGN(next_pa, 0x400000); next_pa = m->pa - 0x80000000 + size;
	mutex_lock(&mem_lock); list_add_tail(&m->node, &mems); mutex_unlock(&mem_lock);
	return m->va;
}
EXPORT_SYMBOL_GPL(stratix10_svc_allocate_memory);
void stratix10_svc_free_memory(struct stratix10_svc_chan *chan, void *va)
{
	struct mem *m, *n;

	mutex_lock(&mem_lock);
	list_for_each_entry_safe(m, n, &mems, node) if (m->va == va) { list_del(&m->node); vfree(va); kfree(m); mutex_unlock(&mem_lock); return; }
	mutex_unlock(&mem_lock); WARN(1, "free of unknown buffer\n");
}
EXPORT_SYMBOL_GPL(stratix10_svc_free_memory);
int stratix10_svc_send(struct stratix10_svc_chan *chan, void *msg)
{
	struct stratix10_svc_client_msg *p = msg; struct data d = { .command = p->command, .size = p->payload_length }; struct mem *m;

	if (!chan->task) { chan->task = kthread_create(service, chan, "svc_smc_hvc_thread"); kthread_bind(chan->task, 0); wake_up_process(chan->task); }
	mutex_lock(&mem_lock); list_for_each_entry(m, &mems, node) if (m->va == p->payload) { d.paddr = m->pa; WARN_ON(p->payload_length > m->size); } mutex_unlock(&mem_lock);
	return kfifo_in_spinlocked(&chan->fifo, &d, sizeof(d), &chan->lock) ? 0 : -ENOBUFS;
}
EXPORT_SYMBOL_GPL(stratix10_svc_send);
void stratix10_svc_done(struct stratix10_svc_chan *chan) { struct task_struct *t = chan->task; chan->task = NULL; if (t) kthread_stop(t); }
EXPORT_SYMBOL_GPL(stratix10_svc_done);
int stratix10_svc_block_dma(struct stratix10_svc_chan *chan) { return -EOPNOTSUPP; }
EXPORT_SYMBOL_GPL(stratix10_svc_block_dma);

static int __init fake_init(void) { spin_lock_init(&chan0.lock); return kfifo_alloc(&chan0.fifo, 16 * sizeof(struct data), GFP_KERNEL); }
module_init(fake_init);
MODULE_LICENSE("GPL");
