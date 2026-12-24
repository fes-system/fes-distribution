// SPDX-License-Identifier: GPL-2.0
/* Emulated board only: loads a core of the size written to /sys/module/try_load/parameters/load. */
#include <linux/fpga/fpga-mgr.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/vmalloc.h>

static char result[100];
static int load(const char *text, const struct kernel_param *kp)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "intel,agilex5-soc-fpga-mgr"); struct fpga_manager *mgr; struct fpga_image_info *info; unsigned int size; char *core; int ret = kstrtouint(text, 0, &size); u64 t;

	if (ret || !node) return ret ?: -ENODEV;
	mgr = of_fpga_mgr_get(node); if (IS_ERR(mgr)) return PTR_ERR(mgr);
	info = fpga_image_info_alloc(&mgr->dev); core = vmalloc(size); memset(core, 0x5a, size); info->buf = core; info->count = size;
	ret = fpga_mgr_lock(mgr);
	if (!ret) { t = ktime_get_ns(); ret = fpga_mgr_load(mgr, info); t = ktime_get_ns() - t; fpga_mgr_unlock(mgr); snprintf(result, sizeof(result), "%u bytes: %d after %llu us, state %d\n", size, ret, t / 1000, mgr->state); }
	fpga_image_info_free(info); vfree(core); fpga_mgr_put(mgr); return 0;
}
static int show(char *text, const struct kernel_param *kp) { return scnprintf(text, PAGE_SIZE, "%s", result); }
static const struct kernel_param_ops ops = { .set = load, .get = show };
module_param_cb(load, &ops, NULL, 0600);
MODULE_LICENSE("GPL");
