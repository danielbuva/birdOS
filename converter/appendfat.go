// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"strings"
	"unicode/utf16"
)

// Add to initialized data partitions. Only recognized lists can grow. Keep
// short names, boot records and geometry in place. All reads are from the
// verified pre-transfer backup, including on a second run after a cut.
type fatEdit struct {
	clusters
	tree              *tree
	ex                bool
	boot, fat, bitmap []byte
	fatAt, fatLen     int64
	bitSpans, root    []Span
	existing          map[string]*File
	combine           map[string]bool
	nextFree, free    uint32
	out               changes
}

func (e *fatEdit) allocated(n uint32) bool {
	if e.ex {
		i := n - 2
		return e.bitmap[i/8]&(1<<(i%8)) != 0
	}
	return le.Uint32(e.fat[4*n:])&0x0fffffff != 0
}
func (e *fatEdit) link(n, to uint32) {
	if !e.ex {
		to = (le.Uint32(e.fat[4*n:]) & 0xf0000000) | (to & 0x0fffffff)
	}
	le.PutUint32(e.fat[4*n:], to)
}
func (e *fatEdit) number(off int64) uint32 { return uint32((off-e.heap)/e.size) + 2 }

func (e *fatEdit) allocate(size int64) ([]Span, error) {
	var prev uint32
	var spans []Span
	for ; size > 0; size -= e.size {
		if e.free == 0 {
			return nil, errFull
		}
		for e.ok(e.nextFree) && e.allocated(e.nextFree) {
			e.nextFree++
		}
		n := e.nextFree
		if !e.ok(n) {
			return nil, errFull
		}
		e.free--
		if e.ex {
			i := n - 2
			e.bitmap[i/8] |= 1 << (i % 8)
		}
		if prev != 0 {
			e.link(prev, n)
		}
		e.link(n, 0xffffffff)
		spans = add(spans, e.at(n), e.size)
		prev = n
	}
	return spans, nil
}

func openFATEdit(r io.ReaderAt, v *Volume) (*fatEdit, error) {
	if v.Bad != "" || v.Whole != "" || v.Span.Off < sector {
		return nil, errors.New("need a clean, separate data partition")
	}
	b, err := readAt(r, v.Span.Off, sector)
	if err != nil {
		return nil, err
	}
	e := &fatEdit{ex: v.Kind == "exFAT", boot: b, existing: map[string]*File{}, nextFree: 2}
	e.r = r
	var root uint32
	if e.ex {
		if le.Uint16(b[106:])&6 != 0 {
			return nil, errors.New("exFAT volume is dirty or has media errors")
		}
		e.fatAt = v.Span.Off + int64(le.Uint32(b[80:]))*sector
		e.fatLen = int64(le.Uint32(b[84:])) * sector
		e.heap = v.Span.Off + int64(le.Uint32(b[88:]))*sector
		e.count = le.Uint32(b[92:])
		root = le.Uint32(b[96:])
		e.size = sector << b[109]
	} else {
		if v.Kind != "FAT32" || b[16] < 1 || b[16] > 2 || le.Uint16(b[40:])&0x80 != 0 || le.Uint16(b[17:]) != 0 {
			return nil, errors.New("need a FAT32 volume with mirrored allocation tables")
		}
		e.fatAt = v.Span.Off + int64(le.Uint16(b[14:]))*sector
		e.fatLen = int64(le.Uint32(b[36:])) * sector
		e.heap = e.fatAt + int64(b[16])*e.fatLen
		e.size = int64(b[13]) * sector
		if e.size == 0 || e.heap >= v.Span.end() {
			return nil, errors.New("damaged FAT32 geometry")
		}
		e.count = uint32((int64(le.Uint32(b[32:]))*sector - (e.heap - v.Span.Off)) / e.size)
		root = le.Uint32(b[44:])
		e.tree = fatTree()
	}
	length := (int64(e.count) + 2) * 4
	if length > e.fatLen || length > 512*mib || e.size == 0 || e.heap+int64(e.count)*e.size > v.Span.end() {
		return nil, errors.New("damaged or unsupported allocation table")
	}
	if e.fat, err = readAt(r, e.fatAt, length); err != nil {
		return nil, err
	}
	if !e.ex {
		if le.Uint32(e.fat[4:])&0x0c000000 != 0x0c000000 {
			return nil, errors.New("FAT32 was not shut down cleanly")
		}
		if b[16] == 2 {
			other, err := readAt(r, e.fatAt+e.fatLen, length)
			if err != nil {
				return nil, err
			}
			if !bytes.Equal(e.fat, other) {
				return nil, errors.New("the FAT32 allocation tables disagree")
			}
		}
	}
	e.next = func(n uint32) (uint32, bool) {
		x := le.Uint32(e.fat[4*n:])
		if e.ex {
			return x, x < 0xfffffff8
		}
		x &= 0x0fffffff
		return x, x < 0x0ffffff8
	}
	if e.root, err = e.chain(root, -1, false); err != nil {
		return nil, err
	}
	if e.ex {
		data, err := e.directory(e.root)
		if err != nil {
			return nil, err
		}
		for ; len(data) >= 32 && data[0] != 0; data = data[32:] {
			if data[0] != 0x81 {
				continue
			}
			length := (int64(e.count) + 7) / 8
			if e.bitmap != nil || int64(le.Uint64(data[24:])) != length {
				return nil, errors.New("damaged exFAT bitmap")
			}
			spans, err := e.chain(le.Uint32(data[20:]), length, false)
			if err != nil {
				return nil, err
			}
			e.bitSpans = spans
			e.bitmap, err = io.ReadAll(&spanReader{r, spans, 0, length})
			if err != nil {
				return nil, err
			}
		}
		if e.bitmap == nil {
			return nil, errors.New("no exFAT bitmap")
		}
		for i := range v.Files {
			if f := &v.Files[i]; f.Path == upcaseName {
				table, err := f.read(r, 128*1024)
				if err != nil {
					return nil, err
				}
				e.tree, err = newTree(table)
				if err != nil {
					return nil, err
				}
			}
		}
		if e.tree == nil {
			return nil, errors.New("no exFAT upper-case table")
		}
	}
	// Never reuse an occupied cluster even if the bitmap says it is free.
	for _, s := range v.Used {
		for at := max(e.heap, s.Off); at < min(e.at(e.count+2), s.end()); at += e.size {
			if !e.allocated(e.number(at)) {
				return nil, errors.New("the allocation table has a file marked as free")
			}
		}
	}
	for n := uint32(2); e.ok(n); n++ {
		if !e.allocated(n) {
			e.free++
		}
	}
	// A damaged directory can point to a live file. Never append to it.
	occupied := append([]Span{}, e.root...)
	occupied = append(occupied, e.bitSpans...)
	for i := range v.Files {
		f := &v.Files[i]
		if f.Odd != "" && f.Path != upcaseName {
			return nil, fmt.Errorf("%s %s", f.Path, f.Odd)
		}
		for _, s := range f.Spans {
			if s.Off >= 0 {
				occupied = append(occupied, s)
			}
		}
		key := e.key(f.Path)
		if e.existing[key] != nil {
			return nil, fmt.Errorf("two files named %s", f.Path)
		}
		e.existing[key] = f
	}
	if n := total(occupied); total(merge(occupied)) != n {
		return nil, errors.New("files on the data partition overlap")
	}
	return e, nil
}

func (e *fatEdit) key(name string) string { return e.tree.key(utf16.Encode([]rune(name))) }
func (e *fatEdit) directory(spans []Span) ([]byte, error) {
	n := total(spans)
	if n > 256*mib {
		return nil, errors.New("a folder is too large")
	}
	return io.ReadAll(&spanReader{e.r, spans, 0, n})
}

// An existing exFAT folder that grows needs its new size and chain flag
// in the parent. A formerly contiguous directory now has explicit links.
func growRecord(b []byte, n *node) error {
	for ; len(b) >= 32 && b[0] != 0; b = b[32:] {
		if b[0] != 0x85 {
			continue
		}
		length := (int(b[1]) + 1) * 32
		if length < 96 || length > len(b) || setSum(b[:length]) != le.Uint16(b[2:]) {
			break
		}
		if b[4]&16 == 0 || le.Uint32(b[52:]) != n.first {
			continue
		}
		b[33] = 1
		le.PutUint64(b[40:], uint64(n.size))
		le.PutUint64(b[56:], uint64(n.size))
		le.PutUint16(b[2:], setSum(b[:length]))
		return nil
	}
	return errors.New("could not extend the exFAT folder " + n.name)
}

func (e *fatEdit) links(spans []Span) {
	var prev uint32
	for _, s := range spans {
		for at := s.Off; at < s.end(); at += e.size {
			n := e.number(at)
			if prev != 0 {
				e.link(prev, n)
			}
			prev = n
		}
	}
	e.link(prev, 0xffffffff)
}

// Grow a single list. Retain its directory record, long and short names,
// attributes and existing clusters. A cut can be retried from the verified
// pre-transfer copy just like any other change to a folder.
func (e *fatEdit) extendList(dir []byte, n *node, f *File) error {
	bad := fmt.Errorf("cannot extend the list at %s", f.Path)
	if n.size < f.Size || n.size <= 0 || n.size > listLimit || f.record < 0 || f.record > len(dir)-32 {
		return bad
	}
	b := dir[f.record:]
	var first uint32
	if len(f.Spans) > 0 {
		first = e.number(f.Spans[0].Off)
	}
	used := total(f.Spans)
	if used != ((f.Size+e.size-1)/e.size)*e.size {
		return bad
	}
	for _, s := range f.Spans {
		if s.Off < e.heap || (s.Off-e.heap)%e.size != 0 || s.Len%e.size != 0 {
			return bad
		}
	}
	spans := f.Spans
	if n.size > used {
		extra, err := e.allocate(n.size - used)
		if err != nil {
			return err
		}
		spans = append(spans[:len(spans):len(spans)], extra...)
	}
	n.first = e.number(spans[0].Off)
	if e.ex {
		length := 32 * (1 + int(b[1]))
		if b[0] != 0x85 || length < 96 || length > len(b) || b[4]&0x11 != 0 || le.Uint32(b[52:]) != first ||
			le.Uint64(b[40:]) != uint64(f.Size) || le.Uint64(b[56:]) != uint64(f.Size) || le.Uint16(b[2:]) != setSum(b[:length]) {
			return bad
		}
		b[33] = 1
		le.PutUint64(b[40:], uint64(n.size))
		le.PutUint32(b[52:], n.first)
		le.PutUint64(b[56:], uint64(n.size))
		le.PutUint16(b[2:], setSum(b[:length]))
	} else {
		if b[0] == 0 || b[0] == 0xe5 || b[11]&0x19 != 0 || uint32(le.Uint16(b[20:]))<<16|uint32(le.Uint16(b[26:])) != first || int64(le.Uint32(b[28:])) != f.Size {
			return bad
		}
		le.PutUint16(b[20:], uint16(n.first>>16))
		le.PutUint16(b[26:], uint16(n.first))
		le.PutUint32(b[28:], uint32(n.size))
	}
	e.links(spans)
	e.out = append(e.out, addition{spans, n.size, n.open})
	return nil
}

// Reserve space in a folder first so that its children know where '..' is.
func (e *fatEdit) folder(dir *node, prefix string, spans []Span, up uint32) error {
	root := prefix == ""
	data, err := e.directory(spans)
	if err != nil {
		return err
	}
	start := 0
	names := map[string]bool{}
	for start < len(data) && data[start] != 0 {
		b := data[start:]
		if !e.ex && b[0] != 0xe5 && b[11]&15 != 15 {
			names[strings.ToUpper(shortName(b))] = true
		}
		start += 32
	}
	fresh := len(spans) == 0
	if fresh && !e.ex {
		start = 64
	}
	length := start
	children := dir.sorted()
	for _, n := range children {
		if f := e.existing[e.key(prefix+n.name)]; f != nil {
			if e.combine[e.key(f.Path)] && !f.Dir && !n.dir() {
				continue
			}
			if !f.Dir || !n.dir() || len(f.Spans) == 0 {
				return fmt.Errorf("%s already exists on the card", f.Path)
			}
			continue
		}
		if e.ex {
			length += 32 * n.entries()
		} else {
			if names[strings.ToUpper(n.name)] {
				return fmt.Errorf("a short name already uses %s", n.name)
			}
			names[strings.ToUpper(n.name)] = true
			length += 32 * (1 + (len(n.units)+12)/13)
		}
	}
	length = max(length, 32)
	if length > 256*mib || !e.ex && length > 65536*32 {
		return errors.New("too many names in " + prefix)
	}
	if int64(length) > total(spans) {
		more, err := e.allocate(int64(length) - total(spans))
		if err != nil {
			return err
		}
		spans = append(spans, more...)
		e.links(spans)
		data = append(data, make([]byte, total(more))...)
	}
	dir.size = total(spans)
	dir.first = e.number(spans[0].Off)
	clear(data[start:min(len(data), length+32)])
	if fresh && !e.ex {
		fatEntry(data, ".          ", dir.first, true, 0, dir.time)
		fatEntry(data[32:], "..         ", up, true, 0, dir.time)
	}
	parent := dir.first
	if root {
		parent = 0
	}
	at, alias := start, 0
	for _, n := range children {
		name := prefix + n.name
		if f := e.existing[e.key(name)]; f != nil {
			if e.combine[e.key(name)] {
				if err := e.extendList(data[:start], n, f); err != nil {
					return err
				}
				continue
			}
			if err := e.folder(n, name+"/", f.Spans, parent); err != nil {
				return err
			}
			if e.ex && total(f.Spans) != n.size {
				if err := growRecord(data[:start], n); err != nil {
					return err
				}
			}
			continue
		}
		if n.dir() {
			if err := e.folder(n, name+"/", nil, parent); err != nil {
				return err
			}
		} else if n.size > 0 {
			if !e.ex && n.size > 0xffffffff {
				return fmt.Errorf("%s is too large for FAT32", name)
			}
			alloc, err := e.allocate(n.size)
			if err != nil {
				return err
			}
			n.first = e.number(alloc[0].Off)
			e.out = append(e.out, addition{alloc, n.size, n.open})
		}
		if e.ex {
			b := e.tree.records(n)
			b[33] = 1 // use the chain, even for a contiguous file
			le.PutUint16(b[2:], setSum(b))
			at += copy(data[at:], b)
		} else {
			alias++
			for names[fmt.Sprintf("~%07X", alias)] || e.existing[e.key(prefix+fmt.Sprintf("~%07X", alias))] != nil {
				alias++
			}
			short := fmt.Sprintf("~%07X   ", alias)
			// A bootloader can look up dtb.img by its 8.3 name alone.
			if root && n.name == "dtb.img" {
				short = "DTB     IMG"
			}
			at += fatLongName(data[at:], n.units, short)
			fatEntry(data[at:], short, n.first, n.dir(), uint32(n.size), n.time)
			at += 32
		}
	}
	e.out.bytes(spans, data)
	return nil
}

func appendFAT(r io.ReaderAt, v *Volume, moves []Move) (changes, error) {
	e, err := openFATEdit(r, v)
	if err != nil {
		return nil, err
	}
	e.combine = map[string]bool{}
	for _, m := range moves {
		if m.combine {
			e.combine[e.key(m.To)] = true
		}
		if err := e.tree.put(m.To, m.time, m.size, m.open); err != nil {
			return nil, fmt.Errorf("%s: %w", m.To, err)
		}
	}
	if err = e.folder(e.tree.root, "", e.root, 0); err != nil {
		return nil, err
	}
	write := func(at int64, data []byte) { e.out.bytes([]Span{{at, int64(len(data))}}, data) }
	write(e.fatAt, e.fat)
	if e.ex {
		e.out.bytes(e.bitSpans, e.bitmap)
		// PercentInUse is advisory and excluded from the boot checksum.
		e.boot[112] = byte(uint64(e.count-e.free) * 100 / uint64(e.count))
		write(v.Span.Off, e.boot)
	} else {
		if e.boot[16] == 2 {
			write(e.fatAt+e.fatLen, e.fat)
		}
		info := int64(le.Uint16(e.boot[48:])) * sector
		backup := int64(le.Uint16(e.boot[50:])) * sector
		for i, off := range []int64{info, info + backup} {
			at := v.Span.Off + off
			if info == 0 || i == 1 && backup == 0 || at >= e.fatAt {
				continue
			}
			b, err := readAt(r, at, sector)
			if err != nil {
				return nil, err
			}
			if le.Uint32(b) == 0x41615252 && le.Uint32(b[484:]) == 0x61417272 {
				le.PutUint32(b[488:], e.free)
				le.PutUint32(b[492:], 0xffffffff)
				write(at, b)
			}
		}
	}
	if _, err = e.out.check(v.Span); err != nil {
		return nil, err
	}
	return e.out, nil
}
