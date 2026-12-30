// padlag: on a DE25 kit showing the Amiga diagnostic's live page (its "Port 2"
// text follows the joystick), plays a virtual wired DualShock 4 and times how
// long a press takes to change the core's picture.
package main

import (
	"bufio"
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"math"
	"math/rand"
	"net"
	"net/http"
	"os"
	"sort"
	"strings"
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
		fmt.Println("padlag:", err)
		os.Exit(1)
	}
}

type pad struct {
	f  *os.File
	mu sync.Mutex
}

func (p *pad) emit(ev ...[3]int32) {
	var b bytes.Buffer
	for _, e := range append(ev, [3]int32{0, 0, 0}) {
		b.Write(make([]byte, 16))
		binary.Write(&b, binary.LittleEndian, uint16(e[0]))
		binary.Write(&b, binary.LittleEndian, uint16(e[1]))
		binary.Write(&b, binary.LittleEndian, e[2])
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	_, err := p.f.Write(b.Bytes())
	die(err)
}

func newPad() *pad {
	f, err := os.OpenFile("/dev/uinput", os.O_WRONLY|syscall.O_NONBLOCK, 0)
	die(err)
	io := func(req, arg uintptr) {
		if _, _, e := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), req, arg); e != 0 {
			die(e)
		}
	}
	io(0x40045564, 1)
	io(0x40045564, 3)
	for _, k := range []uintptr{304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318} {
		io(0x40045565, k)
	}
	dev := make([]byte, 80+8+4+4*64*4)
	copy(dev, "Sony Computer Entertainment Wireless Controller")
	for i, v := range []uint16{3, 0x054c, 0x05c4, 0x8111} {
		binary.LittleEndian.PutUint16(dev[80+2*i:], v)
	}
	abs := func(table, code int, v int32) {
		binary.LittleEndian.PutUint32(dev[92+table*256+code*4:], uint32(v))
	}
	for c := 0; c < 6; c++ {
		io(0x40045567, uintptr(c))
		abs(0, c, 255)
	}
	for c := 16; c < 18; c++ {
		io(0x40045567, uintptr(c))
		abs(0, c, 1)
		abs(1, c, -1)
	}
	_, err = f.Write(dev)
	die(err)
	io(0x5501, 0)
	return &pad{f: f}
}

var mu sync.Mutex
var frames []frame

func last() []byte {
	mu.Lock()
	defer mu.Unlock()
	if len(frames) == 0 {
		die(fmt.Errorf("no frames"))
	}
	return frames[len(frames)-1].data
}
func since(t int64) (out []frame) {
	mu.Lock()
	defer mu.Unlock()
	for _, f := range frames {
		if f.ns >= t {
			out = append(out, f)
		}
	}
	if len(frames) > 300 {
		frames = append([]frame(nil), frames[len(frames)-100:]...)
	}
	return
}

// firstChange is the time from t to the first frame that differs from before.
func firstChange(t int64, before []byte) float64 {
	for _, f := range since(t) {
		if !bytes.Equal(f.data, before) {
			return float64(f.ns-t) / 1e6
		}
	}
	return math.NaN()
}

// settled is the time from t to the first frame from which the picture stays
// as it is at the end.
func settled(t int64) float64 {
	fr := since(t)
	if len(fr) == 0 {
		return math.NaN()
	}
	i := len(fr) - 1
	for i > 0 && bytes.Equal(fr[i-1].data, fr[len(fr)-1].data) {
		i--
	}
	return float64(fr[i].ns-t) / 1e6
}
func report(name string, v []float64) {
	var ok []float64
	for _, x := range v {
		if !math.IsNaN(x) {
			ok = append(ok, x)
		}
	}
	if len(ok) == 0 {
		fmt.Println("RESULT", name, "none of", len(v))
		return
	}
	sort.Float64s(ok)
	t := 0.0
	for _, x := range ok {
		t += x
	}
	fmt.Printf("RESULT %-28s n=%d missed=%d mean=%.1f median=%.1f p90=%.1f min=%.1f max=%.1f ms\n", name, len(ok), len(v)-len(ok),
		t/float64(len(ok)), ok[len(ok)/2], ok[len(ok)*9/10], ok[0], ok[len(ok)-1])
}

func runtimeStatus() (string, float64) { return runtimeAsk("status") }

func runtimeAsk(op string) (string, float64) {
	t := time.Now()
	c, err := net.Dial("unix", "/run/mister-runtime.sock")
	die(err)
	defer c.Close()
	fmt.Fprintf(c, "{\"protocol\":2,\"operation\":%q}\n", op)
	s, err := bufio.NewReaderSize(c, 1<<16).ReadString('\n')
	die(err)
	return s, float64(time.Since(t).Microseconds()) / 1000
}
func difference(a, b string) string {
	n := min(len(a), len(b))
	for i := 0; i < n; i++ {
		if a[i] != b[i] {
			return fmt.Sprintf("differ at %d: %q / %q", i, a[max(0, i-60):min(len(a), i+30)], b[max(0, i-60):min(len(b), i+30)])
		}
	}
	return fmt.Sprintf("equal over %d", n)
}

func ticks() map[string]int {
	out := map[string]int{}
	ds, _ := os.ReadDir("/proc")
	for _, d := range ds {
		b, err := os.ReadFile("/proc/" + d.Name() + "/stat")
		if err != nil {
			continue
		}
		s := string(b)
		i, j := strings.Index(s, "("), strings.LastIndex(s, ")")
		if i < 0 || j < 0 {
			continue
		}
		f := strings.Fields(s[j+1:])
		var u, k int
		fmt.Sscan(f[11], &u)
		fmt.Sscan(f[12], &k)
		if n := s[i+1 : j]; strings.HasPrefix(n, "fogcast") || strings.HasPrefix(n, "mister") {
			out[n] += u + k
		}
	}
	return out
}

func main() {
	p := newPad()
	defer func() {
		_, _, _ = syscall.Syscall(syscall.SYS_IOCTL, p.f.Fd(), 0x5502, 0)
	}()
	rest := [][3]int32{{3, 0, 128}, {3, 1, 128}, {3, 3, 128}, {3, 4, 128}, {3, 2, 0}, {3, 5, 0}}
	p.emit(rest...)
	time.Sleep(5 * time.Second)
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
			d := make([]byte, binary.LittleEndian.Uint32(h[24:]))
			if _, err := io.ReadFull(resp.Body, d); err != nil {
				return
			}
			mu.Lock()
			frames = append(frames, frame{int64(binary.LittleEndian.Uint64(h[16:])), h, d})
			mu.Unlock()
		}
	}()
	time.Sleep(2 * time.Second)
	still := last()
	time.Sleep(time.Second)
	fmt.Println("picture is still:", bytes.Equal(still, last()))
	var rtt []float64
	a, _ := runtimeStatus()
	for i := 0; i < 20; i++ {
		b, t := runtimeStatus()
		rtt = append(rtt, t)
		if a != b {
			fmt.Println("runtime status", difference(a, b))
			a = b
		}
		time.Sleep(50 * time.Millisecond)
	}
	fmt.Println("runtime status bytes", len(a))
	report("runtime-status-round-trip", rtt)

	single := func(name string, on, off [3]int32) {
		var down, up []float64
		c0 := ticks()
		t0 := time.Now()
		for i := 0; i < 24; i++ {
			before := last()
			t := mono()
			p.emit(on)
			time.Sleep(time.Duration(350+rand.Intn(60)) * time.Millisecond)
			down = append(down, firstChange(t, before))
			before = last()
			t = mono()
			p.emit(off)
			time.Sleep(time.Duration(350+rand.Intn(60)) * time.Millisecond)
			up = append(up, firstChange(t, before))
		}
		report(name+" press", down)
		report(name+" release", up)
		c1 := ticks()
		for n := range c1 {
			c1[n] -= c0[n]
		}
		fmt.Printf("  cpu ticks in %.0f s: %v\n", time.Since(t0).Seconds(), c1)
	}
	// noise: what a real pad does all the time, 250 reports a second with
	// sticks that never rest exactly.
	noise := func(run func()) {
		stop, done := make(chan struct{}), make(chan struct{})
		go func() {
			defer close(done)
			tick := time.NewTicker(4 * time.Millisecond)
			defer tick.Stop()
			for {
				select {
				case <-stop:
					p.emit(rest...)
					return
				case <-tick.C:
					j := func() int32 { return 126 + int32(rand.Intn(4)) }
					p.emit([3]int32{3, 0, j()}, [3]int32{3, 1, j()}, [3]int32{3, 3, j()}, [3]int32{3, 4, j()})
				}
			}
		}()
		run()
		close(stop)
		<-done
	}
	fire := [2][3]int32{{1, 304, 1}, {1, 304, 0}}
	single("fire", fire[0], fire[1])
	single("dpad-right", [3]int32{3, 16, 1}, [3]int32{3, 16, 0})
	single("stick-right", [3]int32{3, 0, 255}, [3]int32{3, 0, 128})
	noise(func() { single("fire, stick noise", fire[0], fire[1]) })

	// burst: fast fire while the direction changes, then time how long the
	// picture keeps changing after the hands stop.
	burst := func(name string, step time.Duration, move func(i int)) {
		var v []float64
		for r := 0; r < 5; r++ {
			start := time.Now()
			i := 0
			for ; time.Since(start) < 3*time.Second; i++ {
				move(i)
				time.Sleep(time.Until(start.Add(time.Duration(i+1) * step)))
			}
			p.emit([3]int32{3, 16, 0}, [3]int32{3, 17, 0}, [3]int32{3, 0, 128}, [3]int32{3, 1, 128}, fire[1])
			t := mono()
			time.Sleep(1800 * time.Millisecond)
			v = append(v, settled(t))
		}
		report(name+" settle", v)
	}
	burst("fire 10 a second", 50*time.Millisecond, func(i int) { p.emit(fire[i%2]) })
	dirs := [][2]int32{{1, 0}, {1, 1}, {0, 1}, {-1, 1}, {-1, 0}, {-1, -1}, {0, -1}, {1, -1}}
	burst("dpad and fire, quick", 25*time.Millisecond, func(i int) {
		d := dirs[i/2%8]
		if i%2 == 0 {
			p.emit([3]int32{3, 16, d[0]}, [3]int32{3, 17, d[1]})
		} else {
			p.emit(fire[i/2%2])
		}
	})
	burst("stick circles", 4*time.Millisecond, func(i int) {
		a := float64(i) / 125 * 2 * math.Pi * 2
		p.emit([3]int32{3, 0, int32(128 + 120*math.Cos(a))}, [3]int32{3, 1, int32(128 + 120*math.Sin(a))})
	})
	if h, _ := runtimeAsk("cpu_hdmi_status"); strings.Contains(h, "\"cpu_hdmi\"") {
		fmt.Println("HDMI:", h[strings.Index(h, "\"cpu_hdmi\""):])
	} else {
		fmt.Println("HDMI: no cpu_hdmi in", len(h), "bytes")
	}
	mu.Lock()
	l, n := frames[len(frames)-1], len(frames)
	fmt.Printf("frame interval %.1f ms\n", float64(l.ns-frames[0].ns)/1e6/float64(n-1))
	mu.Unlock()
	if len(os.Args) > 1 {
		die(os.WriteFile(os.Args[1], append(l.head[:], l.data...), 0o644))
	}
}
