// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"strings"
	"time"
	"unicode"
)

// FAT32 data volumes, with long names. Use the same tree and streaming parts
// as BIRD-DATA. Lay out all directories and chains before marking the card.
func fatTree() *tree {
	t, _ := newTree(nil)
	for i := range t.upper {
		if u := unicode.ToUpper(rune(i)); u < 65536 {
			t.upper[i] = uint16(u)
		}
	}
	return t
}

func (t *tree) fat32(start, sectors int64, label string, serial uint32) (*volume, int64, error) {
	if len(label) > 11 || strings.IndexFunc(label, func(r rune) bool { return r < 32 || r > 126 }) >= 0 {
		return nil, 0, errors.New("unsupported FAT volume name")
	}
	if sectors <= 0 || sectors > 0xffffffff || start < 0 || start > 0xffffffff {
		return nil, 0, errFull
	}
	const reserved = 32
	// Keep two identical FATs. Small cards need smaller clusters to be
	// recognised as FAT32 rather than FAT16.
	per := int64(8)
	for per < 64 && sectors > per*(1<<21) {
		per *= 2
	}
	var count, heap, fatLen int64
	for {
		fatLen = ((sectors/per+2)*4 + sector - 1) / sector
		heap = reserved + 2*fatLen
		count = (sectors - heap) / per
		if count >= 65525 {
			break
		}
		if per == 1 {
			return nil, 0, errFull
		}
		per /= 2
	}
	cluster := per * sector
	v := &volume{heap: heap * sector, count: count, bytes: sectors * sector}
	clusters := func(n int64) int64 { return (n + cluster - 1) / cluster }
	var dirs, files []*node
	parent := map[*node]*node{}
	var visit func(*node) error
	visit = func(d *node) error {
		dirs = append(dirs, d)
		entries := 3 // . and .. (or root label), and an end marker
		for _, n := range d.sorted() {
			entries += 1 + (len(n.units)+12)/13
			if n.dir() {
				parent[n] = d
				if err := visit(n); err != nil {
					return err
				}
			} else {
				if n.size > 0xffffffff {
					return fmt.Errorf("%s is too large for FAT32", n.name)
				}
				files = append(files, n)
			}
		}
		if entries > 65536 {
			return errors.New("a FAT32 folder holds too many names")
		}
		d.size = clusters(int64(entries)*32) * cluster
		return nil
	}
	if err := visit(t.root); err != nil {
		return nil, 0, err
	}
	all := append(dirs, files...)
	for _, n := range all {
		if n.size != 0 {
			n.first = uint32(v.used + 2)
		}
		v.used += clusters(n.size)
	}
	if v.used > count {
		return v, cluster, errFull
	}
	v.head = make([]byte, v.heap)
	boot := v.head[:sector]
	copy(boot, []byte{0xeb, 0x58, 0x90})
	copy(boot[3:], "MSWIN4.1")
	le.PutUint16(boot[11:], sector)
	boot[13], boot[14], boot[16], boot[21] = byte(per), reserved, 2, 0xf8
	le.PutUint16(boot[24:], 63)
	le.PutUint16(boot[26:], 255)
	le.PutUint32(boot[28:], uint32(start))
	le.PutUint32(boot[32:], uint32(sectors))
	le.PutUint32(boot[36:], uint32(fatLen))
	boot[44], boot[48], boot[50] = 2, 1, 6
	boot[64], boot[66] = 0x80, 0x29
	le.PutUint32(boot[67:], serial)
	volumeLabel := fmt.Sprintf("%-11s", label)
	if label == "" {
		volumeLabel = "NO NAME    "
	}
	copy(boot[71:], volumeLabel)
	copy(boot[82:], "FAT32   ")
	boot[510], boot[511] = 0x55, 0xaa
	info := v.head[sector : 2*sector]
	le.PutUint32(info, 0x41615252)
	le.PutUint32(info[484:], 0x61417272)
	le.PutUint32(info[488:], uint32(count-v.used))
	next := uint32(0xffffffff)
	if count > v.used {
		next = uint32(v.used + 2)
	}
	le.PutUint32(info[492:], next)
	info[510], info[511] = 0x55, 0xaa
	copy(v.head[6*sector:], v.head[:2*sector])
	fat := v.head[reserved*sector : (reserved+fatLen)*sector]
	le.PutUint32(fat, 0x0ffffff8)
	le.PutUint32(fat[4:], 0x0fffffff)
	for _, n := range all {
		for i, k := int64(0), clusters(n.size); i < k; i++ {
			at := int64(n.first) + i
			next := uint32(at + 1)
			if i == k-1 {
				next = 0x0fffffff
			}
			le.PutUint32(fat[4*at:], next)
		}
		open := n.open
		if n.dir() {
			data := make([]byte, n.size)
			at := 0
			if n == t.root {
				if label != "" {
					copy(data, volumeLabel)
					data[11] = 8
					at = 32
				}
			} else {
				fatEntry(data, ".          ", n.first, true, 0, n.time)
				up := parent[n].first
				if parent[n] == t.root {
					up = 0
				}
				fatEntry(data[32:], "..         ", up, true, 0, n.time)
				at = 64
			}
			reservedNames := map[string]bool{}
			for _, child := range n.below {
				reservedNames[strings.ToUpper(child.name)] = true
			}
			alias := 0
			for _, child := range n.sorted() {
				// Keep generated 8.3 aliases distinct from all the real names, even
				// a real name that happens to look like an alias.
				alias++
				for reservedNames[fmt.Sprintf("~%07X", alias)] {
					alias++
				}
				short := fmt.Sprintf("~%07X   ", alias)
				at += fatLongName(data[at:], child.units, short)
				fatEntry(data[at:], short, child.first, child.dir(), uint32(child.size), child.time)
				at += 32
			}
			open = func() io.Reader { return bytes.NewReader(data) }
		}
		v.parts = append(v.parts, part{n.size, open, n.name})
	}
	copy(v.head[(reserved+fatLen)*sector:], fat)
	return v, cluster, nil
}

func fatEntry(e []byte, short string, first uint32, dir bool, size uint32, when time.Time) {
	copy(e, short)
	if dir {
		e[11] = 0x10
	} else {
		e[11] = 0x20
		le.PutUint32(e[28:], size)
	}
	le.PutUint16(e[20:], uint16(first>>16))
	le.PutUint16(e[26:], uint16(first))
	stamp, _ := dosStamp(when)
	le.PutUint32(e[14:], stamp)
	le.PutUint16(e[18:], uint16(stamp>>16))
	le.PutUint32(e[22:], stamp)
}

func fatLongName(e []byte, name []uint16, short string) int {
	var sum byte
	for i := range len(short) {
		sum = (sum>>1 | sum<<7) + short[i]
	}
	records := (len(name) + 12) / 13
	for i := 0; i < records; i++ {
		b := e[i*32:]
		b[0], b[11], b[13] = byte(records-i), 15, sum
		if i == 0 {
			b[0] |= 0x40
		}
		for j, off := range [...]int{1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30} {
			k := (records-1-i)*13 + j
			u := uint16(0xffff)
			if k < len(name) {
				u = name[k]
			} else if k == len(name) {
				u = 0
			}
			le.PutUint16(b[off:], u)
		}
	}
	return records * 32
}
