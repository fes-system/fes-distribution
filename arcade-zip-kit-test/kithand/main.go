// Command kithand is a pair of hands for a kit in a test: a USB keyboard and a
// USB pad, made with /dev/uinput. It runs on the kit as root, takes one command
// a line on stdin and answers each with "ok" or "error: ...", after "ready".
//
//	key NAME [MS]     press a key (letters, digits, enter, tab, esc, up, ...)
//	type TEXT         type letters, digits and spaces
//	tap BUTTON [MS]   press a pad button (a b x y l r select start guide up down left right)
//	down BUTTON       hold it
//	up BUTTON         let it go
//	wait MS
//
// The keyboard and the pad are gone when stdin closes, so a test that dies
// leaves nothing held.
package main

import (
	"bufio"
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	uiSetEvbit   = 0x40045564
	uiSetKeybit  = 0x40045565
	uiSetAbsbit  = 0x40045567
	uiDevCreate  = 0x5501
	uiDevDestroy = 0x5502
	evSyn        = 0
	evKey        = 1
	evAbs        = 3
	absHatX      = 16
	absHatY      = 17
)

var keys = map[string]uint16{
	"esc": 1, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11, "backspace": 14, "tab": 15,
	"q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25, "[": 26, "]": 27, "enter": 28,
	"a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
	"z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50, "space": 57, "f12": 88,
	"up": 103, "left": 105, "right": 106, "down": 108,
}

// The codes of an ordinary pad; the launcher reads the D-pad as a hat.
var buttons = map[string]uint16{"a": 304, "b": 305, "x": 307, "y": 308, "l": 310, "r": 311, "select": 314, "start": 315, "guide": 316}

var hats = map[string][2]int32{"left": {absHatX, -1}, "right": {absHatX, 1}, "up": {absHatY, -1}, "down": {absHatY, 1}}

type device struct{ f *os.File }

func ioctl(f *os.File, req, arg uintptr) error {
	if _, _, e := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), req, arg); e != 0 {
		return fmt.Errorf("ioctl %#x: %v", req, e)
	}
	return nil
}

func newDevice(name string, product uint16, codes []uint16, axes []uint16) (*device, error) {
	f, err := os.OpenFile("/dev/uinput", os.O_WRONLY|syscall.O_NONBLOCK, 0)
	if err != nil {
		return nil, err
	}
	steps := [][2]uintptr{{uiSetEvbit, evKey}, {uiSetEvbit, evSyn}}
	for _, code := range codes {
		steps = append(steps, [2]uintptr{uiSetKeybit, uintptr(code)})
	}
	if len(axes) > 0 {
		steps = append(steps, [2]uintptr{uiSetEvbit, evAbs})
	}
	for _, axis := range axes {
		steps = append(steps, [2]uintptr{uiSetAbsbit, uintptr(axis)})
	}
	for _, step := range steps {
		if err := ioctl(f, step[0], step[1]); err != nil {
			f.Close()
			return nil, err
		}
	}
	// struct uinput_user_dev: name[80], input_id{4*u16}, ff_effects_max u32,
	// then absmax, absmin, absfuzz and absflat, 64 i32 each.
	dev := make([]byte, 80+8+4+4*64*4)
	copy(dev, name)
	binary.LittleEndian.PutUint16(dev[80:], 3) // BUS_USB
	binary.LittleEndian.PutUint16(dev[82:], 0x1209)
	binary.LittleEndian.PutUint16(dev[84:], product)
	binary.LittleEndian.PutUint16(dev[86:], 1)
	for _, axis := range axes {
		low := int32(-1)
		binary.LittleEndian.PutUint32(dev[92+4*int(axis):], 1)
		binary.LittleEndian.PutUint32(dev[92+256+4*int(axis):], uint32(low))
	}
	if _, err := f.Write(dev); err != nil {
		f.Close()
		return nil, err
	}
	if err := ioctl(f, uiDevCreate, 0); err != nil {
		f.Close()
		return nil, err
	}
	return &device{f}, nil
}

func (d *device) close() {
	ioctl(d.f, uiDevDestroy, 0)
	d.f.Close()
}

func (d *device) emit(typ, code uint16, value int32) error {
	var b bytes.Buffer
	for _, e := range []struct {
		typ, code uint16
		value     int32
	}{{typ, code, value}, {evSyn, 0, 0}} {
		b.Write(make([]byte, unsafe.Sizeof(syscall.Timeval{})))
		binary.Write(&b, binary.LittleEndian, e.typ)
		binary.Write(&b, binary.LittleEndian, e.code)
		binary.Write(&b, binary.LittleEndian, e.value)
	}
	_, err := d.f.Write(b.Bytes())
	return err
}

func (d *device) tap(code uint16, hold time.Duration) error {
	if err := d.emit(evKey, code, 1); err != nil {
		return err
	}
	time.Sleep(hold)
	return d.emit(evKey, code, 0)
}

func pad(d *device, name string, down bool) error {
	if hat, ok := hats[name]; ok {
		value := hat[1]
		if !down {
			value = 0
		}
		return d.emit(evAbs, uint16(hat[0]), value)
	}
	code, ok := buttons[name]
	if !ok {
		return fmt.Errorf("no button %q", name)
	}
	value := int32(0)
	if down {
		value = 1
	}
	return d.emit(evKey, code, value)
}

func run(kbd, gamepad *device, line string) error {
	verb, rest, _ := strings.Cut(strings.TrimSpace(line), " ")
	name, ms, _ := strings.Cut(rest, " ")
	hold := 60 * time.Millisecond
	if n, err := strconv.Atoi(ms); err == nil {
		hold = time.Duration(n) * time.Millisecond
	}
	switch verb {
	case "":
		return nil
	case "key":
		code, ok := keys[name]
		if !ok {
			return fmt.Errorf("no key %q", name)
		}
		return kbd.tap(code, hold)
	case "type":
		for _, r := range strings.ToLower(rest) {
			name := string(r)
			if r == ' ' {
				name = "space"
			}
			code, ok := keys[name]
			if !ok {
				return fmt.Errorf("can't type %q", r)
			}
			if err := kbd.tap(code, 40*time.Millisecond); err != nil {
				return err
			}
			time.Sleep(60 * time.Millisecond)
		}
		return nil
	case "tap":
		if err := pad(gamepad, name, true); err != nil {
			return err
		}
		time.Sleep(hold)
		return pad(gamepad, name, false)
	case "down", "up":
		return pad(gamepad, name, verb == "down")
	case "wait":
		n, err := strconv.Atoi(rest)
		time.Sleep(time.Duration(n) * time.Millisecond)
		return err
	}
	return fmt.Errorf("no command %q", verb)
}

func hands(in io.Reader, out io.Writer) error {
	var codes, padCodes []uint16
	for _, code := range keys {
		codes = append(codes, code)
	}
	for _, code := range buttons {
		padCodes = append(padCodes, code)
	}
	kbd, err := newDevice("FES Kit Test Keyboard", 0x4b01, codes, nil)
	if err != nil {
		return fmt.Errorf("keyboard: %w", err)
	}
	defer kbd.close()
	gamepad, err := newDevice("FES Kit Test Pad", 0x4b02, padCodes, []uint16{absHatX, absHatY})
	if err != nil {
		return fmt.Errorf("pad: %w", err)
	}
	defer gamepad.close()
	time.Sleep(2500 * time.Millisecond) // the launcher looks for new devices once a second
	fmt.Fprintln(out, "ready")
	lines := bufio.NewScanner(in)
	for lines.Scan() {
		if err := run(kbd, gamepad, lines.Text()); err != nil {
			fmt.Fprintln(out, "error:", err)
			continue
		}
		fmt.Fprintln(out, "ok")
	}
	return lines.Err()
}

func main() {
	if err := hands(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "kithand:", err)
		os.Exit(1)
	}
}
