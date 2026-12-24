// SPDX-License-Identifier: GPL-2.0
/*
 * fes_feed: a test driver for fes issue 96. It never becomes part of an image.
 *
 * The DE25's kernel sends a core to the FPGA's own controller (the SDM) in
 * pieces of 512 KiB. While this module is loaded it does that in the kernel's
 * place, so that a test can hold a piece back on purpose, or send the whole
 * core in one go as a fixed kernel would. The rest of a load stays the
 * kernel's: the start, the completion, and the rule that nothing is loaded any
 * more after a load that failed. Taking the module out gives the kernel its
 * own way back.
 *
 * Parameters, all of them files in /sys/module/fes_feed/parameters:
 *   whole      1: a core of up to 4 MiB in one buffer, 0: in pieces
 *   piece_kib  size of a piece, 4 to 512
 *   after      bit n: wait once the SDM has n pieces and looks for the next
 *   pause_us   how long
 *   random_us  a pause of random length up to this before every step
 *   hog_us     keeps CPU 0 busy for this long at a time, with rest_us between
 *   last       the last load, with times in microseconds
 *   ask        a question to a stuck SDM: reconfig-status, config-status, id,
 *              done, claim. "again" lets the kernel load after a failed load.
 *   load       a core file on the kit, loaded without the kit's software: the
 *              way back from a hang, if there is one short of a power switch
 *
 * The boot firmware hands a piece on only with the next call: after submission
 * n+1 the SDM has n pieces, and the last one goes out with the first claim.
 */
#include <linux/arm-smccc.h>
#include <linux/completion.h>
#include <linux/delay.h>
#include <linux/fpga/fpga-mgr.h>
#include <linux/firmware/intel/stratix10-smc.h>
#include <linux/firmware/intel/stratix10-svc-client.h>
#include <linux/io.h>
#include <linux/kernel_read_file.h>
#include <linux/kthread.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/random.h>
#include <linux/sched.h>
#include <linux/sizes.h>
#include <linux/smp.h>
#include <linux/string.h>
#include <linux/vmalloc.h>

/* As in drivers/fpga/stratix10-soc.c of the kernel this is built for. */
#define NUM_SVC_BUFS	4
#define KERNEL_PIECE	SZ_512K
#define WHOLE		SZ_4M

struct s10_svc_buf {
	char *buf;
	dma_addr_t dma_addr;
	unsigned long lock;
};

struct s10_priv {
	struct stratix10_svc_chan *chan;
	struct stratix10_svc_client client;
	struct completion status_return_completion;
	struct s10_svc_buf svc_bufs[NUM_SVC_BUFS];
	unsigned long status;
	unsigned int fw_version;
	bool is_smmu_enabled;
	bool config_uncertain;
	bool config_active;
	unsigned long write_deadline;
};

static bool whole;
module_param(whole, bool, 0644);
static unsigned int piece_kib = 512;
module_param(piece_kib, uint, 0644);
static unsigned int after;
module_param(after, uint, 0644);
static unsigned int pause_us;
module_param(pause_us, uint, 0644);
static unsigned int random_us;
module_param(random_us, uint, 0644);
static unsigned int rest_us = 5000;
module_param(rest_us, uint, 0644);

static struct fpga_manager *mgr;
static const struct fpga_manager_ops *kernel_ops;
static struct fpga_manager_ops feed_ops;
static void (*kernel_callback)(struct stratix10_svc_client *client, struct stratix10_svc_cb_data *data);
static char *big, *small;	/* our whole-core buffer, and the kernel's first one while ours is in its place */

/* What happened in the last load: a letter, a number and the time. */
static struct { char what; unsigned int n; u32 us; } steps[160];
static unsigned int step_count, loads;
static size_t load_size;
static int load_result;
static bool load_whole;
static u64 load_start;

static void step(char what, unsigned int n)
{
	if (step_count < ARRAY_SIZE(steps)) {
		steps[step_count].what = what;
		steps[step_count].n = n;
		steps[step_count++].us = (ktime_get_ns() - load_start) / NSEC_PER_USEC;
	}
}

static int last_get(char *text, const struct kernel_param *kp)
{
	unsigned int i;
	int n = scnprintf(text, PAGE_SIZE, "load %u: %zu bytes %s result %d:", loads, load_size,
			  load_whole ? "whole" : "in pieces", load_result);

	for (i = 0; i < step_count; i++)
		n += scnprintf(text + n, PAGE_SIZE - n, " %c%u@%u", steps[i].what, steps[i].n, steps[i].us);
	return n + scnprintf(text + n, PAGE_SIZE - n, "\n");
}

static const struct kernel_param_ops last_ops = { .get = last_get };
module_param_cb(last, &last_ops, NULL, 0444);

/* The service's answer: noted with its status bits, then given to the driver. */
static void feed_callback(struct stratix10_svc_client *client, struct stratix10_svc_cb_data *data)
{
	step('a', data->status);
	kernel_callback(client, data);
}

static int feed_send(struct s10_priv *priv, enum stratix10_svc_command_code command, void *payload, size_t length)
{
	struct stratix10_svc_client_msg msg = { .command = command, .payload = payload, .payload_length = length };
	long left;
	int ret;

	reinit_completion(&priv->status_return_completion);
	priv->client.receive_cb = feed_callback;
	ret = stratix10_svc_send(priv->chan, &msg);
	if (ret)
		return ret;
	left = wait_for_completion_timeout(&priv->status_return_completion, msecs_to_jiffies(SVC_RECONFIG_BUFFER_TIMEOUT_MS));
	if (test_and_clear_bit(SVC_STATUS_ERROR, &priv->status))
		return -EFAULT;
	if (!left)
		return -ETIMEDOUT;
	/* One may come without the other, so look at both. */
	ret = test_and_clear_bit(SVC_STATUS_BUFFER_DONE, &priv->status);
	ret |= test_and_clear_bit(SVC_STATUS_BUFFER_SUBMITTED, &priv->status);
	return ret ? 0 : -EIO;
}

static struct s10_svc_buf *feed_free_buffer(struct s10_priv *priv)
{
	unsigned int i;

	for (i = 0; i < NUM_SVC_BUFS; i++)
		if (!test_and_set_bit_lock(0, &priv->svc_bufs[i].lock))
			return &priv->svc_bufs[i];
	return NULL;
}

static bool feed_all_free(struct s10_priv *priv)
{
	unsigned int i;

	for (i = 0; i < NUM_SVC_BUFS; i++)
		if (priv->svc_bufs[i].lock)
			return false;
	return true;
}

/* sent submissions so far: the SDM has one piece less. */
static void feed_pause(unsigned int sent)
{
	unsigned int us = random_us ? get_random_u32_below(random_us) : 0;

	if (sent && sent <= 32 && (after & BIT(sent - 1)))
		us += pause_us;
	if (us) {
		usleep_range(us, us + 20);
		step('p', us);
	}
}

static int feed(struct s10_priv *priv, const char *from, size_t count, size_t size)
{
	unsigned int sent = 0;
	struct s10_svc_buf *to;
	size_t n;
	int ret;

	while (count) {
		to = feed_free_buffer(priv);
		if (!to)
			return -ENOBUFS;	/* the fourth submission waits until all four are back */
		n = min(count, size);
		memcpy(to->buf, from, n);
		dma_wmb();
		feed_pause(sent);
		step('s', ++sent);
		ret = feed_send(priv, COMMAND_RECONFIG_DATA_SUBMIT, to->buf, n);
		if (ret)
			return ret;
		from += n;
		count -= n;
	}
	feed_pause(sent);
	while (!feed_all_free(priv)) {
		step('c', sent);
		ret = feed_send(priv, COMMAND_RECONFIG_DATA_CLAIM, NULL, 0);
		if (ret)
			return ret;
	}
	return 0;
}

static int feed_write(struct fpga_manager *manager, const char *buf, size_t count)
{
	struct s10_priv *priv = manager->priv;
	size_t size;
	int ret;

	if (!priv->config_active)
		return -EIO;
	loads++;
	step_count = 0;
	load_size = count;
	load_whole = whole && count <= WHOLE;
	size = load_whole ? WHOLE : clamp(piece_kib, 4U, 512U) * SZ_1K;
	load_start = ktime_get_ns();
	kernel_callback = priv->client.receive_cb;
	small = priv->svc_bufs[0].buf;
	if (load_whole)
		priv->svc_bufs[0].buf = big;	/* a buffer that comes back is found by its address */
	ret = feed(priv, buf, count, size);
	step('e', 0);
	load_result = ret;
	if (ret) {
		/* As the kernel does: nothing is loaded or freed any more. */
		priv->config_uncertain = true;
		priv->config_active = false;
		stratix10_svc_done(priv->chan);
		__module_get(THIS_MODULE);
	} else if (load_whole) {
		priv->svc_bufs[0].buf = small;
	}
	priv->client.receive_cb = kernel_callback;
	return ret;
}

/* Keeps CPU 0, where the kernel's service thread runs, busy for a while at a time. */
static unsigned int hog_us;
static struct task_struct *hog_task;

static int hog(void *unused)
{
	while (!kthread_should_stop()) {
		u64 end = ktime_get_ns() + (u64)READ_ONCE(hog_us) * NSEC_PER_USEC;

		while (ktime_get_ns() < end)
			cpu_relax();
		usleep_range(rest_us, rest_us + 20);
	}
	return 0;
}

static int hog_set(const char *text, const struct kernel_param *kp)
{
	struct task_struct *task;
	int ret = param_set_uint(text, kp);

	if (ret)
		return ret;
	if (!hog_us && hog_task) {
		kthread_stop(hog_task);
		hog_task = NULL;
	} else if (hog_us && !hog_task) {
		task = kthread_create_on_node(hog, NULL, NUMA_NO_NODE, "fes_feed_hog");
		if (IS_ERR(task))
			return PTR_ERR(task);
		kthread_bind(task, 0);
		sched_set_fifo(task);
		hog_task = task;
		wake_up_process(task);
	}
	return 0;
}

static const struct kernel_param_ops hog_ops = { .set = hog_set, .get = param_get_uint };
module_param_cb(hog_us, &hog_ops, &hog_us, 0644);

/* Questions to the SDM, one secure call each, on CPU 0 like the kernel's own. */
static const struct { const char *name; u32 call, mailbox; } questions[] = {
	{ "reconfig-status", INTEL_SIP_SMC_MBOX_SEND_CMD, 0x09 },
	{ "config-status", INTEL_SIP_SMC_MBOX_SEND_CMD, 0x04 },
	{ "id", INTEL_SIP_SMC_MBOX_SEND_CMD, 0x10 },
	{ "done", INTEL_SIP_SMC_FPGA_CONFIG_ISDONE, 0 },
	{ "claim", INTEL_SIP_SMC_FPGA_CONFIG_COMPLETED_WRITE, 0 },
};
static char answer_text[400] = "nothing asked\n";
static u32 *words;	/* a page for the SDM's answer */
#define WORDS 16

/* The firmware writes with its caches off, so the page has to leave ours before and after a call. */
static void words_out_of_cache(void)
{
	asm volatile("dc civac, %0" : : "r" (words) : "memory");	/* 16 words are one line */
	dsb(sy);
}

static int ask_on_cpu0(void *which)
{
	unsigned int q = *(unsigned int *)which, i;
	struct arm_smccc_res res = {};
	u64 start = ktime_get_ns();
	int n;

	memset(words, 0, WORDS * sizeof(*words));
	words_out_of_cache();
	if (questions[q].call == INTEL_SIP_SMC_MBOX_SEND_CMD)
		arm_smccc_smc(questions[q].call, questions[q].mailbox, 0, 0, 0, virt_to_phys(words), WORDS, 0, &res);
	else
		arm_smccc_smc(questions[q].call, 0, 0, 0, 0, 0, 0, 0, &res);
	words_out_of_cache();
	n = scnprintf(answer_text, sizeof(answer_text), "%s: %lx %lx %lx %lx in %llu us, words", questions[q].name,
		      res.a0, res.a1, res.a2, res.a3, (ktime_get_ns() - start) / NSEC_PER_USEC);
	for (i = 0; i < 6; i++)
		n += scnprintf(answer_text + n, sizeof(answer_text) - n, " %08x", words[i]);
	scnprintf(answer_text + n, sizeof(answer_text) - n, "\n");
	return 0;
}

static int ask_set(const char *text, const struct kernel_param *kp)
{
	struct s10_priv *priv;
	unsigned int q, i;
	int ret;

	if (!mgr)
		return -ENODEV;	/* given on the command line of insmod */
	priv = mgr->priv;
	ret = fpga_mgr_lock(mgr);
	if (ret)
		return ret;
	ret = -EINVAL;
	for (q = 0; q < ARRAY_SIZE(questions); q++)
		if (sysfs_streq(text, questions[q].name))
			ret = smp_call_on_cpu(0, ask_on_cpu0, &q, false);
	if (sysfs_streq(text, "again")) {
		/* The buffers the SDM may still read stay where they are: none is freed. */
		for (i = 0; i < NUM_SVC_BUFS; i++)
			priv->svc_bufs[i].lock = 0;
		if (small)
			priv->svc_bufs[0].buf = small;
		priv->status = 0;
		ret = 0;
		scnprintf(answer_text, sizeof(answer_text), "again: uncertain was %d\n", priv->config_uncertain);
		priv->config_uncertain = false;
	}
	fpga_mgr_unlock(mgr);
	return ret;
}

static int ask_get(char *text, const struct kernel_param *kp)
{
	return scnprintf(text, PAGE_SIZE, "%s", answer_text);
}

static const struct kernel_param_ops ask_ops = { .set = ask_set, .get = ask_get };
module_param_cb(ask, &ask_ops, NULL, 0600);

static int load_set(const char *text, const struct kernel_param *kp)
{
	struct fpga_image_info *info;
	char path[100];
	void *core = NULL;
	ssize_t size;
	int ret;

	if (!mgr)
		return -ENODEV;
	strscpy(path, text, sizeof(path));
	size = kernel_read_file_from_path(strim(path), 0, &core, SZ_32M, NULL, READING_FIRMWARE);
	if (size < 0)
		return size;
	info = fpga_image_info_alloc(&mgr->dev);
	ret = info ? fpga_mgr_lock(mgr) : -ENOMEM;
	if (!ret) {
		info->buf = core;
		info->count = size;
		ret = fpga_mgr_load(mgr, info);
		fpga_mgr_unlock(mgr);
	}
	fpga_image_info_free(info);
	vfree(core);
	return ret;
}

static const struct kernel_param_ops load_ops = { .set = load_set };
module_param_cb(load, &load_ops, NULL, 0200);

/* The driver's private data must look like what we know, or this is another kernel. */
static int feed_check(const struct s10_priv *priv, const struct device *dev)
{
	unsigned int i;

	if (!priv || priv->client.priv != priv || priv->client.dev != dev || !priv->chan || !priv->client.receive_cb)
		return -EINVAL;
	for (i = 0; i < NUM_SVC_BUFS; i++)
		if (!priv->svc_bufs[i].buf || priv->svc_bufs[i].lock)
			return -EINVAL;
	if (*(const u8 *)&priv->is_smmu_enabled != 1 || *(const u8 *)&priv->config_uncertain || *(const u8 *)&priv->config_active)
		return -EINVAL;
	return 0;
}

static int __init feed_init(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "intel,agilex5-soc-fpga-mgr");
	struct fpga_manager *found;
	struct s10_priv *priv;
	int ret;

	if (!node)
		return -ENODEV;
	found = of_fpga_mgr_get(node);
	of_node_put(node);
	if (IS_ERR(found))
		return PTR_ERR(found);
	ret = fpga_mgr_lock(found);
	if (ret)
		goto put;
	priv = found->priv;
	ret = feed_check(priv, found->dev.parent);
	if (ret) {
		pr_err("fes_feed: this kernel's FPGA manager is not the one this was built for\n");
		goto unlock;
	}
	words = (u32 *)get_zeroed_page(GFP_KERNEL);
	big = words ? stratix10_svc_allocate_memory(priv->chan, WHOLE) : ERR_PTR(-ENOMEM);
	if (IS_ERR(big)) {
		ret = PTR_ERR(big);
		free_page((unsigned long)words);
		goto unlock;
	}
	kernel_ops = found->mops;
	feed_ops = *kernel_ops;
	feed_ops.write = feed_write;
	found->mops = &feed_ops;
	mgr = found;
	fpga_mgr_unlock(found);
	pr_info("fes_feed: ready\n");
	return 0;
unlock:
	fpga_mgr_unlock(found);
put:
	fpga_mgr_put(found);
	return ret;
}

static void __exit feed_exit(void)
{
	struct s10_priv *priv = mgr->priv;

	while (fpga_mgr_lock(mgr))
		msleep(50);	/* a load is running */
	mgr->mops = kernel_ops;
	fpga_mgr_unlock(mgr);
	if (hog_task)
		kthread_stop(hog_task);
	stratix10_svc_free_memory(priv->chan, big);
	free_page((unsigned long)words);
	fpga_mgr_put(mgr);
	pr_info("fes_feed: gone\n");
}

module_init(feed_init);
module_exit(feed_exit);
MODULE_DESCRIPTION("Test driver for the DE25's FPGA load (fes issue 96)");
MODULE_LICENSE("GPL");
