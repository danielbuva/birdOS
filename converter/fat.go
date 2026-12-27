// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"io"
	"strings"
	"time"
)

// clusters is what FAT and exFAT have in common: numbered blocks and chains.
type clusters struct {
	r     io.ReaderAt
	heap  int64 // where cluster 2 starts
	size  int64
	count uint32
	next  func(uint32) (uint32, bool) // false at the end of a chain
	seen  map[uint32]bool             // folders already visited
}

func (c *clusters) ok(n uint32) bool  { return n >= 2 && n-2 < c.count }
func (c *clusters) at(n uint32) int64 { return c.heap + int64(n-2)*c.size }

// chain returns where a file lies. size -1 follows the chain to its end.
func (c *clusters) chain(first uint32, size int64, straight bool) ([]Span, error) {
	if size == 0 {
		return nil, nil
	}
	if !c.ok(first) {
		return nil, errors.New("starts outside the card")
	}
	need := int64(c.count)
	if size > 0 {
		need = (size + c.size - 1) / c.size
	}
	if straight {
		if size < 0 || int64(first-2)+need > int64(c.count) {
			return nil, errors.New("reaches past the end of the card")
		}
		return []Span{{c.at(first), need * c.size}}, nil
	}
	var out []Span
	for n, k := first, int64(1); ; k++ {
		out = add(out, c.at(n), c.size)
		if size > 0 && k == need {
			return out, nil
		}
		following, more := c.next(n)
		if !more {
			if size > 0 {
				return nil, errors.New("is cut short")
			}
			return out, nil
		}
		if !c.ok(following) || k >= int64(c.count) {
			return nil, errors.New("has a damaged chain")
		}
		n = following
	}
}

func (c *clusters) folder(first uint32, spans []Span) ([]byte, error) {
	if c.seen[first] {
		return nil, errors.New("a folder contains itself")
	}
	c.seen[first] = true
	if total(spans) > 256*mib {
		return nil, errors.New("a folder is too large")
	}
	return io.ReadAll(&spanReader{c.r, spans, 0, total(spans)})
}

func readFAT(r io.ReaderAt, v *Volume, b []byte) error {
	v.Kind = "FAT"
	per, reserved, tables := int64(b[13]), int64(le.Uint16(b[14:])), int64(b[16])
	rootEntries, sectors, fatSize := int64(le.Uint16(b[17:])), int64(le.Uint16(b[19:])), int64(le.Uint16(b[22:]))
	if sectors == 0 {
		sectors = int64(le.Uint32(b[32:]))
	}
	if fatSize == 0 {
		fatSize = int64(le.Uint32(b[36:]))
	}
	rootAt := reserved + tables*fatSize
	heap := rootAt + (rootEntries*32+sector-1)/sector
	if reserved == 0 || fatSize == 0 || heap >= sectors || sectors*sector > v.Span.Len {
		return errors.New("damaged FAT")
	}
	count := (sectors - heap) / per
	fat, err := readAt(r, v.Span.Off+reserved*sector, fatSize*sector)
	if err != nil {
		return err
	}
	var entry func(uint32) uint32
	var last uint32
	switch {
	case count < 4085:
		v.Kind, last = "FAT12", 0xff8
		entry = func(n uint32) uint32 {
			x := uint32(le.Uint16(fat[n+n/2:]))
			if n&1 == 1 {
				return x >> 4
			}
			return x & 0xfff
		}
	case count < 65525:
		v.Kind, last = "FAT16", 0xfff8
		entry = func(n uint32) uint32 { return uint32(le.Uint16(fat[2*n:])) }
	default:
		v.Kind, last = "FAT32", 0xffffff8
		entry = func(n uint32) uint32 { return le.Uint32(fat[4*n:]) & 0xfffffff }
	}
	if room := int64(len(fat)); v.Kind == "FAT12" && (count+2)*3/2+2 > room || v.Kind == "FAT16" && (count+2)*2 > room ||
		v.Kind == "FAT32" && (count+2)*4 > room {
		return errors.New("damaged FAT")
	}
	c := &clusters{r: r, heap: v.Span.Off + heap*sector, size: per * sector, count: uint32(count), seen: map[uint32]bool{}}
	c.next = func(n uint32) (uint32, bool) { x := entry(n); return x, x < last }

	// Any cluster the table mentions counts as used, also lost ones. Sectors
	// behind the last cluster belong to nobody but cost next to nothing.
	v.Used = []Span{{v.Span.Off, heap * sector}, {v.Span.Off + (heap+count*per)*sector, v.Span.Len - (heap+count*per)*sector}}
	for n := uint32(2); n < uint32(count)+2; n++ {
		if entry(n) != 0 {
			v.Used = add(v.Used, c.at(n), c.size)
		}
	}
	v.Used = merge(v.Used)

	var root []byte
	if v.Kind == "FAT32" {
		first := le.Uint32(b[44:])
		spans, err := c.chain(first, -1, false)
		if err == nil {
			root, err = c.folder(first, spans)
		}
		if err != nil {
			return err
		}
	} else if root, err = readAt(r, v.Span.Off+rootAt*sector, rootEntries*32); err != nil {
		return err
	}
	return fatFolder(c, v, root, "", 0)
}

func fatFolder(c *clusters, v *Volume, dir []byte, prefix string, depth int) error {
	if depth > maxDepth {
		return errors.New("folders are nested too deeply")
	}
	length := len(dir)
	var long [21]string
	var sum byte
	var expect int
	for ; len(dir) >= 32 && dir[0] != 0; dir = dir[32:] {
		e := dir[:32]
		if e[0] == 0xe5 {
			expect = -1
			continue
		}
		if e[11]&0x3f == 0x0f { // a piece of a long name, last piece first
			n := int(e[0] & 0x1f)
			if n < 1 || n > 20 {
				expect = -1
				continue
			}
			if e[0]&0x40 != 0 {
				clear(long[:])
				sum, expect = e[13], n
			}
			if expect != n || sum != e[13] {
				expect = -1
				continue
			}
			long[n] = string(e[1:11]) + string(e[14:26]) + string(e[28:32])
			expect = n - 1
			continue
		}
		if e[11]&8 != 0 {
			if prefix == "" && v.Label == "" {
				v.Label = strings.TrimRight(string(e[:11]), " ")
			}
			expect = -1
			continue
		}
		var check byte
		for _, x := range e[:11] {
			check = check>>1 | check<<7
			check += x
		}
		name := shortName(e)
		if joined := strings.Join(long[:], ""); expect == 0 && joined != "" && check == sum {
			name = utf16le([]byte(joined))
			if i := strings.IndexByte(name, 0); i >= 0 {
				name = name[:i]
			}
		}
		clear(long[:])
		expect = -1
		if name == "." || name == ".." {
			continue
		}
		if len(v.Files) >= maxFiles {
			return errors.New("too many files")
		}
		first := uint32(le.Uint16(e[20:]))<<16 | uint32(le.Uint16(e[26:]))
		if v.Kind != "FAT32" {
			first &= 0xffff
		}
		f := File{record: length - len(dir), Path: prefix + name, Dir: e[11]&0x10 != 0, Time: dosTime(le.Uint32(e[22:]))}
		size := int64(le.Uint32(e[28:]))
		if f.Dir {
			size = -1
		} else {
			f.Size = size
		}
		spans, err := c.chain(first, size, false)
		if err != nil {
			f.Odd = err.Error()
		} else {
			f.Spans = spans
		}
		if !goodName(name) {
			f.Odd = "has a damaged name"
		}
		v.Files = append(v.Files, f)
		if f.Dir && f.Odd == "" {
			inside, err := c.folder(first, spans)
			if err != nil {
				return fmt.Errorf("%s: %w", f.Path, err)
			}
			if err := fatFolder(c, v, inside, f.Path+"/", depth+1); err != nil {
				return err
			}
		}
	}
	return nil
}

func goodName(name string) bool {
	return name != "" && name != "." && name != ".." && !strings.ContainsAny(name, "/\x00")
}

func shortName(e []byte) string {
	part := func(b []byte, lower bool) string {
		var s strings.Builder
		for i, x := range b {
			if i == 0 && x == 5 {
				x = 0xe5
			}
			if x >= 0x80 {
				x = '_' // the page of the computer that wrote it is not known
			}
			s.WriteByte(x)
		}
		out := strings.TrimRight(s.String(), " ")
		if lower {
			out = strings.ToLower(out)
		}
		return out
	}
	name, ext := part(e[:8], e[12]&8 != 0), part(e[8:11], e[12]&16 != 0)
	if ext != "" {
		name += "." + ext
	}
	return name
}

func readExFAT(r io.ReaderAt, v *Volume, b []byte) error {
	if b[108] != 9 || b[109] > 16 || b[110] != 1 {
		return errors.New("an exFAT form this app does not know")
	}
	fatAt, fatLen, heapAt := int64(le.Uint32(b[80:])), int64(le.Uint32(b[84:])), int64(le.Uint32(b[88:]))
	count, root, size := le.Uint32(b[92:]), le.Uint32(b[96:]), int64(sector)<<b[109]
	if (int64(count)+2)*4 > fatLen*sector || heapAt < fatAt+fatLen || heapAt*sector+int64(count)*size > v.Span.Len {
		return errors.New("damaged exFAT")
	}
	fat, err := readAt(r, v.Span.Off+fatAt*sector, (int64(count)+2)*4)
	if err != nil {
		return err
	}
	c := &clusters{r: r, heap: v.Span.Off + heapAt*sector, size: size, count: count, seen: map[uint32]bool{}}
	c.next = func(n uint32) (uint32, bool) { x := le.Uint32(fat[4*n:]); return x, x < 0xfffffff8 }
	end := heapAt*sector + int64(count)*size
	v.Used = []Span{{v.Span.Off, heapAt * sector}, {v.Span.Off + end, v.Span.Len - end}}

	spans, err := c.chain(root, -1, false)
	if err != nil {
		return err
	}
	v.Used = append(v.Used, spans...)
	dir, err := c.folder(root, spans)
	if err != nil {
		return err
	}
	bitmap := false
	for e := dir; len(e) >= 32 && e[0] != 0; e = e[32:] {
		first, length := le.Uint32(e[20:]), int64(le.Uint64(e[24:]))
		switch e[0] {
		case 0x81:
			if length != (int64(count)+7)/8 {
				return errors.New("damaged exFAT")
			}
			spans, err := c.chain(first, length, false)
			if err != nil {
				return err
			}
			v.Used = append(v.Used, spans...)
			bits, err := io.ReadAll(&spanReader{r, spans, 0, length})
			if err != nil {
				return err
			}
			bitmap = true
			for i := uint32(0); i < count; i++ {
				if bits[i/8]>>(i%8)&1 != 0 {
					v.Used = add(v.Used, c.at(i+2), size)
				}
			}
		case 0x82:
			spans, err := c.chain(first, length, false)
			if err != nil {
				return err
			}
			v.Used = append(v.Used, spans...)
			v.Files = append(v.Files, File{Path: upcaseName, Size: length, Spans: spans, Odd: oddOwn})
		case 0x83:
			v.Label = utf16le(e[2 : 2+2*min(int(e[1]), 11)])
		}
	}
	if !bitmap {
		return errors.New("damaged exFAT")
	}
	if err := exfatFolder(c, v, dir, "", 0); err != nil {
		return err
	}
	v.Used = merge(v.Used)
	return nil
}

const upcaseName = "\x00upcase"

func exfatFolder(c *clusters, v *Volume, dir []byte, prefix string, depth int) error {
	if depth > maxDepth {
		return errors.New("folders are nested too deeply")
	}
	length := len(dir)
	for len(dir) >= 32 && dir[0] != 0 {
		n := 32 * (int(dir[1]) + 1)
		if dir[0] != 0x85 {
			dir = dir[32:]
			continue
		}
		if n < 96 || n > len(dir) || dir[32] != 0xc0 || setSum(dir[:n]) != le.Uint16(dir[2:]) {
			dir = dir[32:] // a torn entry: a computer would not show it either
			continue
		}
		set := dir[:n]
		dir = dir[n:]
		stream := set[32:64]
		var raw []byte
		for i := 64; i < n && set[i] == 0xc1; i += 32 {
			raw = append(raw, set[i+2:i+32]...)
		}
		if len(raw) < 2*int(stream[3]) {
			continue
		}
		name := utf16le(raw[:2*int(stream[3])])
		if len(v.Files) >= maxFiles {
			return errors.New("too many files")
		}
		f := File{record: length - len(dir) - n, Path: prefix + name, Dir: set[4]&0x10 != 0, Time: dosTime(le.Uint32(set[12:]))}
		if zone := set[22]; zone&0x80 != 0 && !f.Time.IsZero() {
			f.Time = f.Time.Add(-15 * 60e9 * time.Duration(int8(zone<<1)>>1))
		}
		first, size, valid := le.Uint32(stream[20:]), int64(le.Uint64(stream[24:])), int64(le.Uint64(stream[8:]))
		spans, err := c.chain(first, max(size, 0), stream[1]&2 != 0)
		if size < 0 || valid < 0 || valid > size {
			err = errors.New("has a damaged size")
		}
		f.Spans = spans
		if !f.Dir {
			f.Size = size
			if err == nil && valid < size { // never written: reads as zeros
				f.Spans = nil
				for _, s := range spans {
					n := min(s.Len, valid)
					if valid -= n; n > 0 {
						f.Spans = append(f.Spans, Span{s.Off, n})
					}
				}
				f.Spans = append(f.Spans, Span{-1, size - total(f.Spans)})
			}
		}
		if err != nil {
			f.Odd, f.Spans = err.Error(), nil
		} else if !goodName(name) {
			f.Odd = "has a damaged name"
		}
		v.Files = append(v.Files, f)
		if f.Dir && f.Odd == "" && size > 0 {
			inside, err := c.folder(first, spans)
			if err != nil {
				return fmt.Errorf("%s: %w", f.Path, err)
			}
			if err := exfatFolder(c, v, inside, f.Path+"/", depth+1); err != nil {
				return err
			}
		}
	}
	return nil
}

// setSum is the checksum over one file's entries.
func setSum(set []byte) (sum uint16) {
	for i, x := range set {
		if i != 2 && i != 3 {
			sum = sum>>1 | sum<<15
			sum += uint16(x)
		}
	}
	return
}
