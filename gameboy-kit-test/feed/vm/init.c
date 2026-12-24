/* Emulated board only: PID 1 that plays the test of fes_feed. */
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

static int passed, failed;
static char text[70000];
static void check(int good, const char *format, ...)
{
	va_list a;

	va_start(a, format); printf(good ? "PASS " : "FAIL "); vprintf(format, a); printf("\n"); va_end(a); fflush(stdout);
	good ? passed++ : failed++;
}
static int put(const char *path, const char *value)
{
	int f = open(path, O_WRONLY), n, e;

	if (f < 0) return -errno;
	n = write(f, value, strlen(value)); e = errno; close(f); return n < 0 ? -e : 0;
}
static char *get(const char *path)
{
	int f = open(path, O_RDONLY), n = f < 0 ? -1 : read(f, text, sizeof(text) - 1);

	if (f >= 0) close(f);
	text[n < 0 ? 0 : n] = 0; if (n > 0 && text[n - 1] == '\n') text[n - 1] = 0;
	return text;
}
#define FEED "/sys/module/fes_feed/parameters/"
#define FAKE "/sys/module/fake_svc/parameters/"
static int feed(const char *name, const char *value) { char p[200]; int r; snprintf(p, sizeof(p), FEED "%s", name); r = put(p, value); if (r) printf("  (%s=%s: %d)\n", name, value, r); return r; }
static int insmod(const char *path) { int f = open(path, O_RDONLY), r = syscall(SYS_finit_module, f, "", 0) ? -errno : 0; close(f); return r; }
static int rmmod(const char *name) { return syscall(SYS_delete_module, name, O_NONBLOCK) ? -errno : 0; }
static int load(int size, long *us, int *state)	/* the load's own result */
{
	char n[20]; int r = -999, bytes = 0;

	snprintf(n, sizeof(n), "%d", size); *us = 0; *state = -1;
	put("/sys/module/try_load/parameters/load", n);
	sscanf(get("/sys/module/try_load/parameters/load"), "%d bytes: %d after %ld us, state %d", &bytes, &r, us, state);
	return bytes == size ? r : -998;
}
static int calls(void) { return atoi(get(FAKE "data_calls")); }
static int taken(void) { return atoi(get(FAKE "consumed")); }
static const int sizes[] = { 100, 524288, 524289, 1294336, 2048000, 2097152, 2158592, 3932160, 4161536, 4194240, 4194304, 5000000 };
#define N (int)(sizeof(sizes) / sizeof(*sizes))
static void all(const char *how, int *want, int whole)
{
	for (int i = 0; i < N; i++) {
		long us; int state, r = load(sizes[i], &us, &state), c = calls(), t = taken();

		if (want && !whole) check(!r && t == sizes[i] && c == want[i], "%s %d: result %d state %d, %d calls (kernel's own way %d), SDM took %d, %ld us", how, sizes[i], r, state, c, want[i], t, us);
		else if (whole) check(!r && t == sizes[i] && (sizes[i] > 4194240 || c == 1), "%s %d: result %d state %d, %d calls, SDM took %d, %ld us", how, sizes[i], r, state, c, t, us);
		else check(!r && t == sizes[i], "%s %d: result %d state %d, %d calls, SDM took %d, %ld us", how, sizes[i], r, state, c, t, us);
		if (whole || want) printf("  %s\n", get(FEED "last"));
	}
}

int main(void)
{
	int own[N], r, state, bad; long us; char *line;

	mkdir("/proc", 0755); mkdir("/sys", 0755); mount("p", "/proc", "proc", 0, 0); mount("s", "/sys", "sysfs", 0, 0);
	setvbuf(stdout, 0, _IOLBF, 0);
	r = insmod("/fake_svc.ko"); check(!r, "fake service: %d", r);
	r = insmod("/stratix10-soc.ko"); check(!r, "kernel's driver: %d", r);
	r = insmod("/try_load.ko"); check(!r, "loader: %d", r);
	printf("manager: %s, state %s\n", access("/sys/class/fpga_manager/fpga0/name", R_OK) ? "none" : get("/sys/class/fpga_manager/fpga0/name"), get("/sys/class/fpga_manager/fpga0/state"));
	for (int i = 0; i < N; i++) { r = load(sizes[i], &us, &state); own[i] = calls(); check(!r && taken() == sizes[i], "kernel's way %d: result %d state %d, %d calls, %ld us", sizes[i], r, state, own[i], us); }

	r = insmod("/fes_feed.ko"); check(!r, "fes_feed in: %d", r);
	all("pieces", own, 0);
	feed("whole", "1"); all("whole", own, 1); feed("whole", "0");

	/* A pause sits where it was asked for. */
	feed("after", "2"); feed("pause_us", "20000"); r = load(2048000, &us, &state); check(!r, "pause after 2 pieces: %d", r); printf("  %s\n", get(FEED "last"));
	feed("after", "4"); r = load(2048000, &us, &state); check(!r, "pause after 3 pieces: %d", r); printf("  %s\n", get(FEED "last"));
	feed("after", "4"); r = load(1294336, &us, &state); check(!r, "pause before the claim: %d", r); printf("  %s\n", get(FEED "last"));
	feed("after", "0"); feed("pause_us", "0"); feed("piece_kib", "64"); r = load(2027520, &us, &state); check(!r && taken() == 2027520, "pieces of 64 KiB: %d", r); printf("  %s\n", get(FEED "last")); feed("piece_kib", "512");
	feed("random_us", "10000"); bad = 0; for (int i = 0; i < 10; i++) bad += !!load(sizes[i % N], &us, &state); check(!bad, "random pauses: %d of 10 failed", bad); printf("  %s\n", get(FEED "last")); feed("random_us", "0");
	feed("hog_us", "30000"); bad = 0; for (int i = 0; i < 10; i++) bad += !!load(2048000, &us, &state); check(!bad, "busy CPU 0, pieces: %d of 10 failed", bad); printf("  %s\n", get(FEED "last"));
	feed("whole", "1"); bad = 0; for (int i = 0; i < 10; i++) bad += !!load(2048000, &us, &state); check(!bad, "busy CPU 0, whole: %d of 10 failed", bad); printf("  %s\n", get(FEED "last"));
	feed("hog_us", "0"); feed("whole", "0");

	/* Out and in again. */
	r = rmmod("fes_feed"); check(!r, "fes_feed out: %d", r);
	r = load(2048000, &us, &state); check(!r && calls() == own[4], "kernel's way again: %d", r);
	r = insmod("/fes_feed.ko"); check(!r, "fes_feed in again: %d", r);

	/* The SDM of this model hangs when it stays dry for more than 10 ms anywhere. */
	put(FAKE "dry_us", "10000"); feed("whole", "1"); feed("hog_us", "30000"); bad = 0; for (int i = 0; i < 20; i++) bad += !!load(sizes[i % 9], &us, &state);
	check(!bad, "busy CPU 0, whole, an SDM that hangs when dry: %d of 20 failed", bad); feed("hog_us", "0"); feed("whole", "0");
	feed("after", "2"); feed("pause_us", "40000"); r = load(2048000, &us, &state); check(r == -14, "a pause hangs it: result %d after %ld us, state %d, hung %s", r, us, state, get(FAKE "hung")); printf("  %s\n", get(FEED "last"));
	feed("after", "0"); feed("pause_us", "0");
	r = load(2048000, &us, &state); check(r == -5, "then nothing is loaded: %d", r);
	r = rmmod("fes_feed"); check(r == -11 || r == -16, "and fes_feed stays: %d", r);
	const char *ask[] = { "reconfig-status", "config-status", "id", "done", "claim" };
	for (int i = 0; i < 5; i++) { r = feed("ask", ask[i]); check(!r, "%s", get(FEED "ask")); }
	r = feed("ask", "nonsense"); check(r == -22, "a wrong question: %d", r);
	r = feed("ask", "again"); check(!r, "%s", get(FEED "ask"));
	r = load(2048000, &us, &state); check(r && r != -5, "again while hung: START fails: %d", r);
	put(FAKE "hung", "0"); put(FAKE "dry_us", "0");
	r = feed("ask", "again"); check(!r, "%s", get(FEED "ask"));
	r = load(2048000, &us, &state); check(!r && taken() == 2048000, "again when the SDM is back: %d", r);
	feed("ask", "id"); printf("  %s\n", get(FEED "ask"));
	r = open("/core.bin", O_WRONLY | O_CREAT, 0600); bad = 0; for (int i = 0; i < 1294336 / 1024; i++) bad += write(r, text, 1024) != 1024; close(r);
	r = feed("load", "/core.bin\n"); check(!bad && !r && taken() == 1294336, "a core file loaded without the kit's software: %d, SDM took %d", r, taken()); printf("  %s\n", get(FEED "last"));
	r = feed("load", "/none.bin"); check(r == -2, "a core file that isn't there: %d", r);
	r = load(2048000, &us, &state); check(!r && taken() == 2048000, "and the usual way after it: %d", r);

	r = klogctl(3, text, sizeof(text) - 1); text[r < 0 ? 0 : r] = 0; bad = 0;
	for (line = strtok(text, "\n"); line; line = strtok(NULL, "\n"))
		if (strstr(line, "WARNING") || strstr(line, "BUG") || strstr(line, "KASAN: ") || strstr(line, "Call trace") || strstr(line, "possible") || strstr(line, "stuck")) { bad++; printf("  %s\n", line); }
	check(!bad, "kernel's complaints: %d", bad);
	printf("%d passed, %d failed\n", passed, failed); fflush(stdout); sleep(1);
	reboot(RB_POWER_OFF);
}
