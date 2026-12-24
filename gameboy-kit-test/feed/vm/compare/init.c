/* Emulated board only: PID 1 that compares the kernel's FPGA driver before and after fes PR 1070. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define FAKE "/sys/module/fake_svc/parameters/"
static char text[70000];
static int put(const char *path, const char *value) { int f = open(path, O_WRONLY), n; if (f < 0) return -errno; n = write(f, value, strlen(value)) < 0 ? -errno : 0; close(f); return n; }
static char *get(const char *path) { int f = open(path, O_RDONLY), n = f < 0 ? -1 : read(f, text, sizeof(text) - 1); if (f >= 0) close(f); text[n < 0 ? 0 : n] = 0; return text; }
static int insmod(const char *path) { int f = open(path, O_RDONLY), r = syscall(SYS_finit_module, f, "", 0) ? -errno : 0; close(f); return r; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static int load(int size)
{
	char n[20]; int r = -999, bytes = 0;

	snprintf(n, sizeof(n), "%d", size); put("/sys/module/try_load/parameters/load", n);
	sscanf(get("/sys/module/try_load/parameters/load"), "%d bytes: %d after", &bytes, &r);
	return bytes == size && (r || atoi(get(FAKE "consumed")) == size) ? r : -998;
}
static int four[4];
static void ordinary(int on)	/* four ordinary threads that never sleep, all on CPU 0 */
{
	for (int i = 0; i < 4; i++) {
		if (!on) { kill(four[i], SIGKILL); waitpid(four[i], NULL, 0); continue; }
		if (!(four[i] = fork())) { cpu_set_t c; CPU_ZERO(&c); CPU_SET(0, &c); sched_setaffinity(0, sizeof(c), &c); for (;;) ; }
	}
}
static int ahead(void)	/* CPU 0 busy for 30 of every 35 ms, ahead of ordinary threads */
{
	int pid = fork(); cpu_set_t c; struct sched_param p = { .sched_priority = 50 };

	if (pid) return pid;
	CPU_ZERO(&c); CPU_SET(0, &c); sched_setaffinity(0, sizeof(c), &c);
	if (sched_setscheduler(0, SCHED_FIFO, &p)) printf("no FIFO: %d\n", errno);
	for (;;) { double end = now() + 0.03; while (now() < end) ; usleep(5000); }
}
int main(void)
{
	static const int sizes[] = { 2048000, 4161536, 4214784, 4292608, 8000000 }; static const char *const mode[] = { "idle", "four ordinary threads", "30 of 35 ms ahead of them" };
	const int N = sizeof(sizes) / sizeof(*sizes), LOADS = 40; int r, m, bad = 0; char *line, ko[40], drv[20] = "";

	mkdir("/proc", 0755); mkdir("/sys", 0755); mount("p", "/proc", "proc", 0, 0); mount("s", "/sys", "sysfs", 0, 0); setvbuf(stdout, 0, _IOLBF, 0);
	sscanf(strstr(get("/proc/cmdline"), "drv="), "drv=%19s", drv); snprintf(ko, sizeof(ko), "/soc_%s.ko", drv);
	printf("DRIVER %s: %d %d %d\n", drv, insmod("/fake_svc.ko"), insmod(ko), insmod("/try_load.ko"));
	put(FAKE "rate", "262");	/* bytes a microsecond: 512 KiB in 2 ms, the pace of the later pieces on J8G */
	for (m = 0; m < 3; m++) {
		int pid = m == 2 ? ahead() : 0;

		if (m == 1) ordinary(1);
		for (int i = 0; i < N; i++) {
			int failed = 0, worst = 0, dry = 0, calls = 0;

			for (int k = 0; k < LOADS; k++) {
				put(FAKE "dry_max", "0"); failed += !!load(sizes[i]);
				r = atoi(get(FAKE "dry_max")); if (r > worst) worst = r; dry += r > 1000;
				r = atoi(get(FAKE "data_calls")); if (r > calls) calls = r;
			}
			printf("RESULT %s, CPU 0 %s, %d bytes: %d of %d failed, up to %d calls, without data for more than 1 ms in %d, for up to %.1f ms\n", drv, mode[m], sizes[i], failed, LOADS, calls, dry, worst / 1000.0);
		}
		if (pid) { kill(pid, SIGKILL); waitpid(pid, NULL, 0); }
		if (m == 1) ordinary(0);
	}
	/* The same with an SDM that hangs as soon as it is without data for 10 ms. On J8G 20 ms did it. */
	put(FAKE "dry_us", "10000"); ordinary(1); for (m = 0; m < 200 && !(r = load(sizes[m % 4])); m++) ; ordinary(0);
	printf("HANG %s: result %d after %d good loads with four ordinary threads\n", drv, r, m);
	r = klogctl(3, text, sizeof(text) - 1); text[r < 0 ? 0 : r] = 0;
	for (line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) if (strstr(line, "WARNING") || strstr(line, "BUG") || strstr(line, "KASAN: ") || strstr(line, "Call trace") || strstr(line, "possible") || strstr(line, "stuck")) { bad++; printf("  %s\n", line); }
	printf("COMPLAINTS %d\n", bad); fflush(stdout); sleep(1); reboot(RB_POWER_OFF);
}
