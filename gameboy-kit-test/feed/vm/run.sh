#!/bin/bash
# run.sh: packs root/ and plays it on the emulated board
cd /tmp/kfix/vm && (cd root && find . | cpio -o -H newc --quiet | gzip -1 > ../initrd.gz) && timeout ${T:-400} qemu-system-aarch64 -M virt -cpu cortex-a76 -accel tcg,thread=multi -smp 4 -m 1024 -nographic -no-reboot -kernel ${K:-/tmp/kfix/vmk/arch/arm64/boot/Image} -dtb board.dtb -initrd initrd.gz -append "console=ttyAMA0 loglevel=4 rdinit=/init panic=-1" < /dev/null
