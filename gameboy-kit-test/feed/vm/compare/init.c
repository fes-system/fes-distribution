/* Emulated board only: PID 1 that compares the kernel's FPGA driver before and after the change. */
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
static int busy(void)	/* CPU 0 busy for 30 of every 35 ms, ahead of ordinary threads */
{
	int pid = fork(); cpu_set_t c; struct sched_param p = { .sched_priority = 50 };

	if (pid) return pid;
	CPU_ZERO(&c); CPU_SET(0, &c); sched_setaffinity(0, sizeof(c), &c);
	if (sched_setscheduler(0, SCHED_FIFO, &p)) printf("no FIFO: %d\n", errno);
	for (;;) { double end = now() + 0.03; while (now() < end) ; usleep(5000); }
}
int main(void)
{
	static const int sizes[] = { 524288, 1294336, 2048000, 2158592, 3932160, 4161536, 4194240, 4194304, 5000000, 8000000 };
	const int N = sizeof(sizes) / sizeof(*sizes), LOADS = 25; int r, new, hog, bad = 0; char *line;

	mkdir("/proc", 0755); mkdir("/sys", 0755); mount("p", "/proc", "proc", 0, 0); mount("s", "/sys", "sysfs", 0, 0); setvbuf(stdout, 0, _IOLBF, 0);
	new = !!strstr(get("/proc/cmdline"), "drv=new");
	printf("DRIVER %s: %d %d %d\n", new ? "new" : "old", insmod("/fake_svc.ko"), insmod(new ? "/soc_new.ko" : "/soc_old.ko"), insmod("/try_load.ko"));
	for (hog = 0; hog < 2; hog++) {
		int pid = hog ? busy() : 0;

		for (int i = 0; i < N; i++) {
			int failed = 0, calls = 0, late = 0; double start = now();

			put(FAKE "dry_us", "0"); put(FAKE "dry_max", "0");
			for (int k = 0; k < LOADS; k++) { failed += !!load(sizes[i]); r = atoi(get(FAKE "data_calls")); if (r > calls) calls = r; }
			late = atoi(get(FAKE "dry_max"));
			printf("RESULT %s %s %d: %d of %d failed, up to %d calls, dry for up to %d us, %.0f ms a load\n", new ? "new" : "old", hog ? "busy" : "idle", sizes[i], failed, LOADS, calls, late, (now() - start) * 1000 / LOADS);
		}
		if (pid) { kill(pid, SIGKILL); waitpid(pid, NULL, 0); }
	}
	/* The same with an SDM that hangs as soon as it is dry for 1 ms. */
	put(FAKE "dry_us", "1000"); { int pid = busy(), k; for (k = 0; k < 200 && !(r = load(sizes[1 + k % 6])); k++) ; printf("HANG %s: result %d after %d good loads of up to 4194240 bytes with a busy CPU\n", new ? "new" : "old", r, k); kill(pid, SIGKILL); }
	r = klogctl(3, text, sizeof(text) - 1); text[r < 0 ? 0 : r] = 0;
	for (line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) if (strstr(line, "WARNING") || strstr(line, "BUG") || strstr(line, "KASAN: ") || strstr(line, "Call trace") || strstr(line, "possible") || strstr(line, "stuck")) { bad++; printf("  %s\n", line); }
	printf("COMPLAINTS %d\n", bad); fflush(stdout); sleep(1); reboot(RB_POWER_OFF);
}
