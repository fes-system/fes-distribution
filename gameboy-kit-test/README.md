# Game Boy kit test

What the kit test of `mister.gameboy` must show, and our own cartridges for it. Nothing here is published or listed.

## Cartridges

`python3 -B mkcart.py roms` writes `GBTEST.gb` (1 MB, 32 KB saved RAM, Game Boy) and `GBTEST.gbc` (8 MB, 128 KB saved RAM,
Game Boy Color at double CPU speed):

```
1c7047f6d36ea81c1a19551b9de14cd1a6c9fa7938dafc2422ac4b520bdce8ef  GBTEST.gb
e02fa76fbc363b0640fd2e7079c3ffc3bd6ce08929a9bad9b9c8e54fcdd2de5d  GBTEST.gbc
```

Both show text on a white screen, 20 x 18 characters:

```
FES GAME BOY TEST
MODEL 01 SPEED FF V1      01 = Game Boy, 11 = Game Boy Color; FE = double speed

OAM DMA  OK               ROM to sprite memory
VRAM DMA N/A              ROM to video memory, .gbc only (N/A in the .gb)
HBL DMA  N/A              the same in H-blank, .gbc only

ROM BANKS 0040            0040 in the .gb, 0200 in the .gbc
READING   0012            the bank it reads now
BAD 0000 FIRST 0000       banks that did not match their checksum
ROUNDS    0003            times it read the whole ROM

SAVED RAM NEW             NEW on the first start, OK when every byte of the last start's RAM came back, BAD if not
STARTS    0001            counts up through the saved RAM

PADS 00 SEEN 00           pressed now / since the start: 01 right 02 left 04 up 08 down 10 A 20 B 40 Select 80 Start
FRAMES    00F0            59.73 a second
RESULT RUNNING            PASS after the first good round (about 5 s in the .gb, 18 s in the .gbc), or FAIL
```

They play 440 Hz on the left and 659 Hz on the right without a break.

`python3 -B read_cart.py <picture> ...` reads such a screen from pictures of any scale and with any border (it needs ffmpeg)
and prints the text and a verdict. `text()` and `judge()` in it take RGB pixels.

Two more, by Matt Currie (MIT), with a known picture: `dmg-acid2.gb` and `cgb-acid2.gbc`, in
https://github.com/c-sp/game-boy-test-roms/releases/download/v7.0/game-boy-test-roms-v7.0.zip with their reference
pictures (`dmg-acid2-dmg.png`, `cgb-acid2.png`).

## The kit job

`gb_tests.py` runs inside the network test harness's `net.py`, in its namespace. `gb1()` starts both cartridges by title from
the scanned library, and checks the picture as captured and as shown, each button, fast forward, the palette setting, a minute
of frame rate and sound (exact pitch per channel, no break), and the saved RAM on a second start. Then the two acid2 pictures
pixel for pixel, half a minute each of the games in the job's `games.txt` (`system<tab>title` lines), and Home after the last Stop.

`gb4()` is the test of fes PR 1036 (Stop ends a core that never finishes reading its save). It needs the kit software of the
PR's head and, beside the job's package, our second one (`EARLY`, on Powerboat in `pkg1`), which hangs that way with the
Color cartridge. One library entry goes from package to package, so the save stays the same one. First start and Stop on the
pinned package make the save. Then two sessions on the early package, one stopped after 12 s and one at once: each Stop must be
over within 15 s, change no file of the kit's save folder, and leave the runtime's word for it in
`/run/mister-runtime.events.json`. Then the pinned package again: the save must be back, also after a Stop right after the start.
The kernel's debug messages of the FPGA loader are on for the first session, whose `first-kernel.txt` shows where a load's 2.1 s go.

`gb2()` is the test from the kit itself: of fes PR 1013 first, now of PR 1028, which gives a running game the Select button.
It needs the kit software of the PR's head and `cart/kithand`:

```
cd kithand && CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -buildvcs=false -o <kt>/cart/kithand .
```

`kithand` makes a USB keyboard and a USB pad on the kit through `/dev/uinput` and does what its stdin says. With them `gb2()`
does what a person would: it puts two small test cartridges in two new library folders of the kit's own host, types their
titles into Home's search, starts each with one Enter, checks what the cartridge says about the type it got (MODEL 01 for the
`.gb`, 11 for the `.gbc`), presses each pad button (a short press of Select is the game's, and so is a long one together with
A), holds Select alone for the system's setup screen over the running game and comes back from it with B, opens it again with
Guide and comes back with Select, ends the game with Select and Start, and starts it again for the saved RAM. During that
second Enter the screen is asked for three pictures, because the kit refuses the launcher's frames while it hands one out (the
start must get over it). A room that failed (`rooms:` in the kit's log) is a fault; the refusals of the test's own pictures are not.

`gb5()` is the test of fes PR 1037 (the SYSTEMS wall counts scanned cartridges), with the same folders and hands. It goes to
the first handheld on the wall and reads the bottom line of its tile, in the launcher's own pixel font: the number must be the
kit's library's, whole, beside the PORT badge. Two more with our two cartridges, still two after one was played (the launcher
makes a hidden entry for it), one less when its folder is gone. Where the tile sits and how wide it is follows from the safe
area: 5 % by default, which makes four columns ("2 games PORT", "12 PORT"); without one there are six ("2 PORT"). So the test
looks for the badge first. A launcher from before that change says "No g... PORT".

What both change on the kit, and undo even when they fail: the core package and its selection, the core's catalog entry
(`core-info/mister.gameboy.json`), the two library folders, the core entries the launches make, its own games folder and
`/tmp/kithand`. What stays: the two cartridges (128 KB each) as unused media in the kit host's library until its next
clean-up, and the hidden rows that keep the names of the removed entries.

When the kit hangs, nothing is undone. The next run takes away what that run left before it starts (`own_tidy()`; what was
there goes to `kit-left-behind.json`). It knows an earlier run by our folders in the library, our package, or the entries that
use the package, whichever is still there. It stops if the core or its catalog entry is not ours. The saves of that run are not
its business: the harness compares the kit's `core-data` with the state before the job, so they have to go before its first
look, by name.

The kits' present kernel can hang the FPGA while it loads a core (fes issue 96). `feed/whole.sh on` puts our own driver from
`feed/module` into the kit's kernel, which hands each core over in one go, as the kernel of fes PR 1070 does. The kit job runs
it before it installs its software, and `feed/whole.sh off` as the very last thing, after its restore check.

An entry that a launch makes can't be removed while the host counts it as its own: `DELETE` answers 404. Giving its file a
name (the same one) makes it an ordinary entry, which can go.

The launcher records a room that opens (`debug/ui-events`) only when the last record names another one. A room that opens twice
with nothing in between is in the list once.

`rehearsal/mock2.py` runs `gb2()`, or `gb5()` with `JOB=gb5`, without a kit: with the real kit host (`fogcast-api -kit` on port
18787) and a pretend launcher, core and PC host. `CRASH=1` makes the setup screen fail, `NOSTART=1` one Enter start nothing,
`OLDSELECT=1` any Select open the setup screen, and `OLDCOUNT=1` the tile say what it said before; each must show as FAIL.
With `LEFT=1` an earlier run ended with its kit during a game; the test must clear that away and pass. `LEFT=2` is the same with
that run's folders gone from the library already.
`rehearsal/mock4.py` does the same for `gb4()`, with everything pretended: `OLDSTOP=1` for a Stop that can't end the core, and
`LOSE=1` for one that writes over the save.

Some starts of this core come to nothing, whoever makes them (fes PR 1077 is about that): the FPGA takes the core, but the core
stays silent, or it comes up and stays on the Game Boy's own boot screen. `gb2()`, `gb4()` and `gb5()` are about other things.
They note such a start as INFO, keep the kit's log or the two equal pictures of it, clear it away, and start again, up to ten times.
In both mocks `SILENT=1,3` and `STILL=4` make these starts end that way.

## The feed test (fes issue 96)

`feed/module/fes_feed.c` is a test driver for the DE25's kernel: it sends a core to the FPGA in the kernel's place, in pieces
with a pause where the test wants one, or whole. Its head says what it takes and answers. It is for one kernel only (built
against the kit's own) and never part of an image.

`feed/vm` plays it on an emulated board, with the boot firmware's own hand-over code (`bl31_part.inc`, word for word from TF-A)
and a simple model of the FPGA's controller that can be told to hang when it runs dry. `result-20261224.txt` is what that gave.
`feed/vm/compare` plays the kernel's own driver there: before fes PR 1070 (`soc_old.c`), in the middle of it (`soc_mid.c`) and
after it (`soc_new.c`). Each is the kernel's `drivers/fpga/stratix10-soc.c` with the FES patches of that state, and
`claim_part.inc` has the two functions `svc_thread_cmd_data_claim_bounded` and `svc_thread_cmd_data_claim` of the same state's
`stratix10-svc.c`. Four ordinary threads crowd CPU 0 there, and the init's `drv=` on the kernel's command line picks the driver.

`feed/feed_proof.py` is the job for Powerboat's kit queue, for J8G only, and `feed/pairs.sh` its loop on the kit: it starts and
stops a game that is there already, first with the whole core in one go while CPU 0 is busy (200 loads), then in pieces with the
same busy CPU and with pauses in chosen places, until one load hangs or the list ends. After a hang it reads what the controller
still tells, tries to bring it back with a new core, restarts the kit (or waits until somebody switches it off and on), and
checks it against its restore record. It installs nothing. Its head has the command.

`FES=<fes checkout> feed/rehearsal/run.sh` plays that job against a pretend kit. `HANG=n` lets the n-th late load hang (0: none),
`REVIVE=0` leaves only the power switch, `GONE=1` takes the kit off the network, `REFUSE=n` lets the kit's software refuse a
start, `NOMODULE=1` the kernel the driver, and `STOP=1` stops the job in the middle. `SILENT=5,9` gives starts at which the FPGA
takes the core and the core stays silent: a fault of its own (its PLL did not lock), which the job counts without stopping. With `NOGAME=1` there is no game, and with
`OFFRECORD=1` the kit is not as its restore record says: then nothing may be touched.

`feed/kernel_proof.py` starts J8G once with another kernel, without changing any file that a start reads: the kernel lies beside
the present one on the card, and the job stops U-Boot's countdown over the serial console and types the boot script's steps with
the other name. The kit's software must refuse that kernel first; then the new kernel's record goes over the image's own, in
memory. It has to come up with the network video page open and send every core to the FPGA in one piece. Then the kit restarts
into its own kernel and the file goes. Its head has the command and the reasons.

`JOB=kernel` rehearses that with `run.sh`: the pretend kit restarts through a real U-Boot on an emulated board (Ubuntu's
`u-boot-qemu`, with `mtools`). `MISS=1` loses the key that stops the countdown, `DEAF=1` a typed character. With `DEAD=1` the new
kernel never comes on the network until somebody switches the kit off and on.
`NOTREADY=1`: the software does not come up. `PIECES=3`: cores go out in pieces. `SAME=1`: the software takes a kernel that its
record does not name. `ODD=1`: the new kernel complains about something. Each must end as FAIL with the kit put back. It must
pass with `ODD=mild`, a complaint that only gets listed, and with `SILENT=2`, a core that stays silent at one start. With
`UPDATE=x` an OS image waits for the next start, and with `NOLOCK=1` the kit queue does not hold the serial console: then nothing
may be touched.

`feed/clock_proof.py` compares packages of the core whose PLLs start in different ways (fes PR 1077): `--rounds "old 5, a 15, ..."`
starts them in turns, each start with two pictures and its speed. It brings the packages and a game of its own, "FES Clock Test",
and takes both out again with the game's save. A start runs, stays silent, fails in another way (or gets no answer), stands still
(the core runs but shows no cartridge) or is odd, `starts.csv` has them all, and with `--must a` every start of `a` has to run.
After two failed starts the rest of that round is left out. `feed/pll_words.py` puts what a reporting core says about its clocks
into words. The core says it on its serial line, which the kit's runtime does not log (its ProductionHardware does not pass
ServiceConsole on), so `--peek` brings `feed/peek.c` to the kit: it reads the line from the shell, with the shell's registers.
Build it with `aarch64-linux-gnu-gcc -O2 -Wall -Wextra -static -s -o peek feed/peek.c` (Powerboat has `aarch64-linux-gnu-gcc-14`).
In a round called `old/off` the USB device of `--unplug 1-1.1=16c0:0f39` is cut off: the kernel switches the hub's port for it off
and on again, which is how we ask whether J8G's light gun has to do with silent cores.
`JOB=clock` rehearses the job with the packages `old`, `a` and `b`. `MUST=a` with `SILENT=3`, `STILL=3` or `SLOW=3` on a start of
`a` must end as FAIL. `FAILED=4,5` are starts that end in another error, and `MUTE=4` one without any answer. With `KEEPS=1` a package can't be taken out again, which must end as an error, and after `STOP=20` everything
must be off the kit all the same. With `UNPLUG=1-1.1=16c0:0f39` and rounds such as `old 1, old/off 9, a 1` the gun must be back at
the end, also after `STOP=31` in the middle of the second round and with `GUN=late`. With `GUN=stays` that round is left out, with
`GUN=lost` the job must end as an error, and with `GUN=other` it must not begin.

`feed/leftovers.py` takes away what a job left on J8G when the kit hung in the middle of it: our two entries with their saves, the
core's package, and what else is there of ours. Each must be what that job made of it, or nothing is deleted, and everything else
must be as before. With `--look` it only reads. `JOB=leftovers` rehearses it (`LOOK=1`: only a look): with `GONE=saves,games` or
other parts missing it must pass, with `ALIEN=entry`, `cartridge`, `save`, `selection`, `game`, `info` or `user` nothing may be
touched, and with `KEEPS=1` (the package can't be taken out) or `LOSES=1` (another entry goes too) it must fail.

`feed/rbfmap.py` shows what kind of data sits where in a core file.
