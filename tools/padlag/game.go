package main

import (
	"bufio"
	"compress/gzip"
	"encoding/binary"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
)

var controls = map[string][2][3]int32{
	"fire": {{1, 304, 1}, {1, 304, 0}}, "two": {{1, 305, 1}, {1, 305, 0}},
	"right": {{3, 16, 1}, {3, 16, 0}}, "left": {{3, 16, -1}, {3, 16, 0}},
	"up": {{3, 17, -1}, {3, 17, 0}}, "down": {{3, 17, 1}, {3, 17, 0}},
}

// game plays a script: wait:SECONDS, tap:CONTROL, press:CONTROL, release:CONTROL,
// shot:NAME, rec:NAME:CONTROL:HOLDMS:TOTALMS (every picture, with the press after 100 ms).
// Pictures lose every second column. A record is its time from the press in
// microseconds, width, height and the pixels.
func game(script string) {
	p := newPad()
	p.emit([3]int32{3, 0, 128}, [3]int32{3, 1, 128}, [3]int32{3, 3, 128}, [3]int32{3, 4, 128})
	time.Sleep(2 * time.Second)
	half := func(d []byte) []byte {
		o := make([]byte, 0, len(d)/2)
		for i := 0; i+6 <= len(d); i += 6 {
			o = append(o, d[i:i+3]...)
		}
		return o
	}
	save := func(name string, fs []frame, t int64) {
		f, err := os.Create(name + ".gz")
		die(err)
		b := bufio.NewWriter(f)
		z, _ := gzip.NewWriterLevel(b, 1)
		for _, x := range fs {
			binary.Write(z, binary.LittleEndian, [2]int64{(x.ns - t) / 1000, int64(len(x.data))})
			z.Write(x.data)
		}
		z.Close()
		b.Flush()
		f.Close()
	}
	for _, step := range strings.Fields(script) {
		a := strings.Split(step, ":")
		switch a[0] {
		case "wait":
			s, _ := strconv.ParseFloat(a[1], 64)
			time.Sleep(time.Duration(s * float64(time.Second)))
		case "tap":
			p.emit(controls[a[1]][0])
			time.Sleep(120 * time.Millisecond)
			p.emit(controls[a[1]][1])
		case "press":
			p.emit(controls[a[1]][0])
		case "release":
			p.emit(controls[a[1]][1])
		case "shot":
			f := grab()
			f.data = half(f.data)
			save(a[1], []frame{f}, f.ns)
		case "rec":
			hold, _ := strconv.Atoi(a[3])
			total, _ := strconv.Atoi(a[4])
			start := mono()
			press := start + 100e6
			done := make(chan struct{})
			var at int64
			go func() {
				time.Sleep(time.Duration(press - mono()))
				at = mono()
				p.emit(controls[a[2]][0])
				time.Sleep(time.Duration(hold) * time.Millisecond)
				p.emit(controls[a[2]][1])
				close(done)
			}()
			var fs []frame
			for mono()-start < int64(total)*1e6 {
				f, err := capture()
				if err == nil && (len(fs) == 0 || f.ns != fs[len(fs)-1].ns) {
					f.data = half(f.data)
					fs = append(fs, f)
				}
			}
			<-done
			fmt.Println(a[1], len(fs), "pictures")
			save(a[1], fs, at)
		}
	}
}
