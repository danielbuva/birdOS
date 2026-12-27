// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"io"
	"sort"
	"strings"
	"time"
	"unicode/utf16"
)

// The new BIRD-DATA volume is laid out completely before anything is written:
// tables first, then every folder, then every file in one piece. So the card
// is written front to back once, and the handheld never reads a scattered file.
const newCluster = 128 << 10 // as provision/growable.py, and bird-grow's limit

type node struct {
	name  string
	units []uint16
	time  time.Time
	size  int64
	open  func() io.Reader // nil for a folder
	below map[string]*node // by upper-case name
	first uint32
}

func (n *node) dir() bool { return n.open == nil }

type tree struct {
	upcase []byte // the table as stored
	upper  [65536]uint16
	root   *node
}

func newTree(table []byte) (*tree, error) {
	t := &tree{upcase: table, root: &node{below: map[string]*node{}}}
	for i := range t.upper {
		t.upper[i] = uint16(i)
	}
	at := 0
	for i := 0; i+1 < len(table); i += 2 {
		x := le.Uint16(table[i:])
		if x == 0xffff && i+3 < len(table) {
			i += 2
			at += int(le.Uint16(table[i:]))
			continue
		}
		if at > 0xffff {
			return nil, errors.New("damaged upper-case table")
		}
		t.upper[at] = x
		at++
	}
	return t, nil
}

func (t *tree) key(units []uint16) string {
	b := make([]byte, 2*len(units))
	for i, u := range units {
		le.PutUint16(b[2*i:], t.upper[u])
	}
	return string(b)
}

// safeName makes a name exFAT can hold. ext4 allows more.
func safeName(name string) string {
	name = strings.Map(func(r rune) rune {
		if r < 32 || strings.ContainsRune(`"*/:<>?\|`, r) {
			return '_'
		}
		return r
	}, strings.ToValidUTF8(name, "_"))
	// Windows and Linux both drop these at the end, so a file would vanish.
	if t := strings.TrimRight(name, ". "); t != name {
		name = t + strings.Repeat("_", len(name)-len(t))
	}
	return name
}

var errTaken = errors.New("another file already has this name")

// walk finds or makes the folder of a path and returns it with the last name.
func (t *tree) put(path string, when time.Time, size int64, open func() io.Reader) error {
	at := t.root
	parts := strings.Split(path, "/")
	for i, p := range parts {
		units := utf16.Encode([]rune(p))
		if p == "" || safeName(p) != p || len(units) > 255 {
			return fmt.Errorf("%q can't be a file name on the new card", p)
		}
		key, last := t.key(units), i == len(parts)-1
		n := at.below[key]
		switch {
		case n == nil:
			n = &node{name: p, units: units, time: when}
			if last && open != nil {
				n.size, n.open = size, open
			} else {
				n.below = map[string]*node{}
			}
			at.below[key] = n
		case last && open != nil || !n.dir():
			return errTaken
		}
		at = n
	}
	return nil
}

func (t *tree) find(path string) *node {
	at := t.root
	for _, p := range strings.Split(path, "/") {
		if at == nil || at.below == nil {
			return nil
		}
		at = at.below[t.key(utf16.Encode([]rune(p)))]
	}
	return at
}

func (n *node) sorted() []*node {
	out := make([]*node, 0, len(n.below))
	for _, b := range n.below {
		out = append(out, b)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].name < out[j].name })
	return out
}

func (n *node) entries() int { // 32-byte records this name takes in its folder
	return 2 + (len(n.units)+14)/15
}

// volume is a finished plan for the partition.
type volume struct {
	head  []byte // boot regions and tables
	heap  int64  // where cluster 2 starts, from the volume's start
	parts []part
	used  int64 // clusters taken
	count int64
	bytes int64 // of the partition
}

type part struct {
	size int64
	open func() io.Reader
	name string
}

func clustersOf(size int64) int64 { return (size + newCluster - 1) / newCluster }

func (t *tree) layout(start, sectors int64, label string, serial uint32) (*volume, error) {
	const per = newCluster / sector
	const fatAt = 2048
	fatLen := ((sectors/per+2)*4 + sector - 1) / sector
	heap := (fatAt + fatLen + 2047) / 2048 * 2048
	count := (sectors - heap) / per
	if count < 16 || count > 0xfffffff0 || sectors > 1<<32 {
		return nil, errors.New("the card is too small or too large for birdOS")
	}
	v := &volume{heap: heap * sector, count: count, bytes: sectors * sector}
	next := int64(2)
	take := func(size int64) uint32 {
		n := clustersOf(size)
		if n == 0 {
			return 0
		}
		first := next
		next += n
		return uint32(first)
	}
	memory := func(b []byte) func() io.Reader {
		return func() io.Reader { return &spanReader{bytesAt(b), []Span{{0, int64(len(b))}}, 0, int64(len(b))} }
	}
	bitmap := make([]byte, (count+7)/8)
	bitmapFirst, upcaseFirst := take(int64(len(bitmap))), take(int64(len(t.upcase)))

	// Folders in walking order, then files in the same order.
	var folders []*node
	var walk func(*node)
	walk = func(n *node) {
		folders = append(folders, n)
		for _, b := range n.sorted() {
			if b.dir() {
				walk(b)
			}
		}
	}
	walk(t.root)
	for _, d := range folders {
		records := 1
		if d == t.root {
			records += 3
		}
		for _, b := range d.below {
			records += b.entries()
		}
		d.size = clustersOf(int64(records)*32) * newCluster
		if d.size > 256*mib {
			return nil, errors.New("a folder holds too many files")
		}
		d.first = take(d.size)
	}
	var files []*node
	for _, d := range folders {
		for _, b := range d.sorted() {
			if !b.dir() {
				b.first = take(b.size)
				files = append(files, b)
			}
		}
	}
	v.used = next - 2
	if v.used > count {
		return v, errFull
	}
	for i := int64(0); i < v.used; i++ {
		bitmap[i/8] |= 1 << (i % 8)
	}

	v.parts = append(v.parts, part{int64(len(bitmap)), memory(bitmap), ""}, part{int64(len(t.upcase)), memory(t.upcase), ""})
	for _, d := range folders {
		b := make([]byte, 0, d.size)
		if d == t.root {
			units := utf16.Encode([]rune(label))
			e := make([]byte, 96)
			e[0], e[1] = 0x83, byte(len(units))
			for i, u := range units {
				le.PutUint16(e[2+2*i:], u)
			}
			e[32] = 0x81
			le.PutUint32(e[52:], bitmapFirst)
			le.PutUint64(e[56:], uint64(len(bitmap)))
			e[64] = 0x82
			var sum uint32
			for _, x := range t.upcase {
				sum = sum>>1 | sum<<31
				sum += uint32(x)
			}
			le.PutUint32(e[68:], sum)
			le.PutUint32(e[84:], upcaseFirst)
			le.PutUint64(e[88:], uint64(len(t.upcase)))
			b = append(b, e...)
		}
		for _, n := range d.sorted() {
			b = append(b, t.records(n)...)
		}
		v.parts = append(v.parts, part{d.size, memory(b[:d.size]), ""})
	}
	for _, f := range files {
		v.parts = append(v.parts, part{f.size, f.open, f.name})
	}

	// Files and folders are in one piece and say so, which needs no table.
	// The three things in the root that can't say so get their chains.
	v.head = make([]byte, heap*sector)
	fat := v.head[fatAt*sector:]
	le.PutUint32(fat, 0xfffffff8)
	le.PutUint32(fat[4:], 0xffffffff)
	chain := func(first uint32, size int64) {
		for i, n := int64(0), clustersOf(size); i < n; i++ {
			x := uint32(int64(first) + i + 1)
			if i == n-1 {
				x = 0xffffffff
			}
			le.PutUint32(fat[4*(int64(first)+i):], x)
		}
	}
	chain(bitmapFirst, int64(len(bitmap)))
	chain(upcaseFirst, int64(len(t.upcase)))
	chain(t.root.first, t.root.size)

	b := v.head[:12*sector]
	copy(b, "\xeb\x76\x90EXFAT   ")
	le.PutUint64(b[64:], uint64(start))
	le.PutUint64(b[72:], uint64(sectors))
	le.PutUint32(b[80:], fatAt)
	le.PutUint32(b[84:], uint32(fatLen))
	le.PutUint32(b[88:], uint32(heap))
	le.PutUint32(b[92:], uint32(count))
	le.PutUint32(b[96:], t.root.first)
	le.PutUint32(b[100:], serial)
	le.PutUint16(b[104:], 0x100)
	b[108], b[109], b[110], b[111], b[112] = 9, 8, 1, 0x80, byte(v.used*100/count)
	for i := 120; i < 510; i++ {
		b[i] = 0xf4
	}
	for i := range 9 {
		b[i*sector+510], b[i*sector+511] = 0x55, 0xaa
	}
	var sum uint32
	for i, x := range b[:11*sector] {
		if i != 106 && i != 107 && i != 112 {
			sum = sum>>1 | sum<<31
			sum += uint32(x)
		}
	}
	for i := 11 * sector; i < 12*sector; i += 4 {
		le.PutUint32(b[i:], sum)
	}
	copy(v.head[12*sector:], b)
	return v, nil
}

var errFull = errors.New("the card is too small")

func (t *tree) records(n *node) []byte {
	b := make([]byte, 32*n.entries())
	b[0], b[1], b[4] = 0x85, byte(n.entries()-1), 0x20
	if n.dir() {
		b[4] = 0x10
	}
	stamp, when := dosStamp(n.time)
	for _, at := range []int{8, 12, 16} {
		le.PutUint32(b[at:], stamp)
	}
	b[20] = byte(when.Second()%2*100 + when.Nanosecond()/1e7)
	b[21], b[22], b[23], b[24] = b[20], 0x80, 0x80, 0x80 // times are UTC
	s := b[32:]
	s[0], s[1], s[3] = 0xc0, 1, byte(len(n.units))
	if n.first != 0 {
		s[1] = 3
	}
	var hash uint16
	for _, u := range n.units {
		up := t.upper[u]
		hash = hash>>1 | hash<<15
		hash += up & 0xff
		hash = hash>>1 | hash<<15
		hash += up >> 8
	}
	le.PutUint16(s[4:], hash)
	le.PutUint64(s[8:], uint64(n.size))
	le.PutUint32(s[20:], n.first)
	le.PutUint64(s[24:], uint64(n.size))
	for i, u := range n.units {
		at := 64 + i/15*32
		b[at] = 0xc1
		le.PutUint16(b[at+2+i%15*2:], u)
	}
	le.PutUint16(b[2:], setSum(b))
	return b
}

func dosStamp(when time.Time) (uint32, time.Time) {
	when = when.UTC()
	if y := when.Year(); y < 1980 || y > 2107 {
		when = time.Date(1980, 1, 1, 0, 0, 0, 0, time.UTC)
	}
	stamp := uint32(when.Year()-1980)<<25 | uint32(when.Month())<<21 | uint32(when.Day())<<16 |
		uint32(when.Hour())<<11 | uint32(when.Minute())<<5 | uint32(when.Second()/2)
	return stamp, when
}
