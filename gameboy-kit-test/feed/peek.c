/* peek.c: what the MiSTer core that runs on a DE25 says on its serial line, and the state of the shell around it.
 *
 * The kit's runtime should log these lines, but up to fes main 8beacd37 its ProductionHardware does not pass ServiceConsole on, so
 * the shell's list of 256 characters stays as it is. This program empties it: a line with the shell's registers, then the characters.
 * It may only run while a fes.mister-shell core is on the FPGA: a read from a bridge that is switched off can hang the kit. So it
 * asks the FPGA's driver first, and again after each pause, but whoever calls it should know that no new core is due just then.
 * The serial and the sound register are the only ones that change when they are read, and the sound stays alone.
 *
 *     aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static -s -o peek peek.c
 *
 * With --here it only says that it can run on this kit. */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

enum { PAGE = 0x20010000, REGISTERS = 0x300, ID = 0x00, VERSION = 0x04, UART = 0x28 };

static const struct { unsigned at; const char *name; } SHOWN[] = {
	{0x08, "control"}, {0x0c, "gpo"}, {0x10, "gpi"}, {0x14, "status"}, {0x18, "display"}, {0x1c, "reply"}, {0x20, "fault"}, {0x24, "picture"}, {0x34, "aspect"},
};

/* Whether the FPGA has its core, and no other is on its way. */
static int operating(void)
{
	char state[16] = "";
	const int file = open("/sys/class/fpga_manager/fpga0/state", O_RDONLY);
	const ssize_t got = file < 0 ? -1 : read(file, state, sizeof state - 1);
	if (file >= 0) close(file);
	return got > 0 && !strncmp(state, "operating", 9);
}

int main(int count, char **words)
{
	if (count == 2 && !strcmp(words[1], "--here")) return puts("peek runs here") < 0;
	const int memory = open("/dev/mem", O_RDONLY | O_SYNC);
	if (memory < 0) return perror("/dev/mem"), 1;
	const long page = sysconf(_SC_PAGESIZE);
	const off_t start = PAGE + REGISTERS, first = start / page * page;
	unsigned char *mapped = mmap(NULL, (size_t)page, PROT_READ, MAP_SHARED, memory, first);
	if (mapped == MAP_FAILED) return perror("mmap"), 1;
	volatile const uint32_t *shell = (volatile const uint32_t *)(mapped + (start - first));
	if (!operating()) return fprintf(stderr, "the FPGA is being loaded\n"), 3;
	const uint32_t id = shell[ID / 4], version = shell[VERSION / 4];
	if (id != 0x44324d53 || version >> 16 != 1 || (version & 0xffff) < 2) return fprintf(stderr, "no MiSTer shell: %08x %08x\n", id, version), 2;
	printf("shell %u.%u", version >> 16, version & 0xffff);
	for (size_t n = 0; n < sizeof SHOWN / sizeof *SHOWN; ++n) printf(" %s %08x", SHOWN[n].name, shell[SHOWN[n].at / 4]);
	putchar('\n');
	/* A character takes 87 us, so after 3 ms without one the core has finished its lines. */
	for (int left = 1024, waits = 0; left > 0 && waits < 6; ) {
		const uint32_t word = shell[UART / 4];
		if (!(word >> 31)) {
			usleep(500);
			if (++waits < 6 && !operating()) break;
			continue;
		}
		if (word >> 30 & 1) printf("\n(some characters lost)\n");
		putchar((int)(word & 0xff));
		--left; waits = 0;
	}
	return fflush(stdout) ? 1 : 0;
}
