// mouselag: on a DE25 kit with the Atari ST desktop running, moves a virtual
// mouse at 1000 reports a second and times when the picture stops following it.
package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"net/http"
	"os"
	"sort"
	"sync"
	"syscall"
	"time"
	"unsafe"
)

type frame struct {
	ns   int64
	head [32]byte
	data []byte
}

func mono() int64 {
	var ts syscall.Timespec
	syscall.Syscall(syscall.SYS_CLOCK_GETTIME, 1, uintptr(unsafe.Pointer(&ts)), 0)
	return ts.Nano()
}
func die(err error) {
	if err != nil {
		fmt.Println("mouselag:", err)
		os.Exit(1)
	}
}
func emit(f *os.File, ev ...[3]int32) {
	var b bytes.Buffer
	for _, e := range ev {
		b.Write(make([]byte, 16))
		binary.Write(&b, binary.LittleEndian, uint16(e[0]))
		binary.Write(&b, binary.LittleEndian, uint16(e[1]))
		binary.Write(&b, binary.LittleEndian, e[2])
	}
	_, err := f.Write(b.Bytes())
	die(err)
}

var mu sync.Mutex
var frames []frame

func main() {
	f, err := os.OpenFile("/dev/uinput", os.O_WRONLY|syscall.O_NONBLOCK, 0)
	die(err)
	ioctl := func(req, arg uintptr) {
		if _, _, e := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), req, arg); e != 0 {
			die(e)
		}
	}
	for _, s := range [][2]uintptr{{0x40045564, 1}, {0x40045564, 2}, {0x40045565, 272}, {0x40045565, 273}, {0x40045566, 0}, {0x40045566, 1}} {
		ioctl(s[0], s[1])
	}
	dev := make([]byte, 80+8+4+4*64*4)
	copy(dev, "FES lag test mouse")
	binary.LittleEndian.PutUint16(dev[80:], 3)
	binary.LittleEndian.PutUint16(dev[82:], 0x1209)
	binary.LittleEndian.PutUint16(dev[84:], 0x4b44)
	_, err = f.Write(dev)
	die(err)
	ioctl(0x5501, 0)
	defer ioctl(0x5502, 0)
	time.Sleep(3 * time.Second)
	resp, err := http.Get("http://127.0.0.1:8787/api/v1/session/stream?source=raw&format=raw&fps=30")
	die(err)
	if resp.StatusCode != 200 {
		b, _ := io.ReadAll(resp.Body)
		die(fmt.Errorf("stream %d %s", resp.StatusCode, b))
	}
	go func() {
		for {
			var h [32]byte
			if _, err := io.ReadFull(resp.Body, h[:]); err != nil {
				return
			}
			if string(h[:4]) != "FESF" {
				die(fmt.Errorf("bad frame header"))
			}
			d := make([]byte, binary.LittleEndian.Uint32(h[24:]))
			if _, err := io.ReadFull(resp.Body, d); err != nil {
				return
			}
			mu.Lock()
			frames = append(frames, frame{int64(binary.LittleEndian.Uint64(h[16:])), h, d})
			mu.Unlock()
		}
	}()
	move := func(dx int32, n int) (int64, int64) {
		start := time.Now()
		s := mono()
		for i := 0; i < n; i++ {
			emit(f, [3]int32{2, 0, dx}, [3]int32{0, 0, 0})
			time.Sleep(time.Until(start.Add(time.Duration(i+1) * time.Millisecond)))
		}
		return s, mono()
	}
	move(-2, 400) // against the left edge
	time.Sleep(time.Second)
	var stops, starts, gaps []float64
	for trial := 0; trial < 30; trial++ {
		dx := int32(1)
		if trial%2 == 1 {
			dx = -1
		}
		mu.Lock()
		frames = nil
		mu.Unlock()
		time.Sleep(time.Duration(200+trial*7) * time.Millisecond)
		s, e := move(dx, 200)
		time.Sleep(600 * time.Millisecond)
		mu.Lock()
		fr := frames
		mu.Unlock()
		if len(fr) < 10 {
			fmt.Println("trial", trial, "only", len(fr), "frames")
			continue
		}
		last := fr[len(fr)-1].data
		i := len(fr) - 1
		for i > 0 && bytes.Equal(fr[i-1].data, last) {
			i--
		}
		j := 0
		for j < len(fr) && bytes.Equal(fr[j].data, fr[0].data) {
			j++
		}
		if i == 0 || j == len(fr) {
			fmt.Println("trial", trial, "pointer did not move")
			continue
		}
		stop, first := float64(fr[i].ns-e)/1e6, float64(fr[j].ns-s)/1e6
		gap := float64(fr[len(fr)-1].ns-fr[0].ns) / 1e6 / float64(len(fr)-1)
		stops, starts, gaps = append(stops, stop), append(starts, first), append(gaps, gap)
		fmt.Printf("trial %d first %.1f ms, settled %.1f ms after the mouse stopped, frame every %.1f ms, %d moving frames, move took %.0f ms\n", trial, first, stop, gap, i-j, float64(e-s)/1e6)
	}
	sum := func(name string, v []float64) {
		if len(v) == 0 {
			fmt.Println(name, "none")
			return
		}
		sort.Float64s(v)
		t := 0.0
		for _, x := range v {
			t += x
		}
		fmt.Printf("RESULT %s n=%d mean=%.1f median=%.1f min=%.1f max=%.1f ms\n", name, len(v), t/float64(len(v)), v[len(v)/2], v[0], v[len(v)-1])
	}
	// The last frame, with its header, shows what was on the screen.
	if len(os.Args) > 1 && len(frames) > 0 {
		mu.Lock()
		l := frames[len(frames)-1]
		mu.Unlock()
		die(os.WriteFile(os.Args[1], append(l.head[:], l.data...), 0o644))
	}
	sum("settle", stops)
	sum("first", starts)
	sum("frame-interval", gaps)
}
