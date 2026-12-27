// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"

	"github.com/klauspost/compress/zstd"
)

var errPack = errors.New("the birdOS image is damaged: its small files can't be read")

// packed reads one file from the top folder of bird.sqfs, a release's small
// files as one read-only file (docs/BIRD_PACK.md). The pack is ours: squashfs 4.0
// with zstd. An absent file is nil. Everything read from it is checked for length.
func packed(p []byte, name string) (out []byte, err error) {
	defer func() { // a damaged pack points anywhere
		if recover() != nil {
			out, err = nil, errPack
		}
	}()
	if len(p) < 96 || string(p[:4]) != "hsqs" || le.Uint16(p[20:]) != 6 || le.Uint16(p[28:]) != 4 {
		return nil, errPack
	}
	z, err := zstd.NewReader(nil, zstd.WithDecoderConcurrency(1), zstd.WithDecoderMaxMemory(8*mib))
	if err != nil {
		return nil, err
	}
	defer z.Close()
	block := int(le.Uint32(p[12:]))
	inodes, folders, fragments := int(le.Uint64(p[64:])), int(le.Uint64(p[72:])), int(le.Uint64(p[80:]))
	unpack := func(raw []byte, plain bool) []byte {
		if plain {
			return raw
		}
		b, err := z.DecodeAll(raw, nil)
		if err != nil {
			panic(err)
		}
		return b
	}
	// table reads n bytes at off inside the unpacked blocks that begin at at.
	table := func(at, off, n int) []byte {
		var b []byte
		for len(b) < off+n {
			h := int(le.Uint16(p[at:]))
			size := h & 0x7fff
			b = append(b, unpack(p[at+2:at+2+size], h&0x8000 != 0)...)
			at += 2 + size
		}
		return b[off : off+n]
	}
	data := func(at int, word uint32) []byte { return unpack(p[at:at+int(word&0xffffff)], word&(1<<24) != 0) }

	root := int(le.Uint64(p[32:]))
	at, off := inodes+root>>16, root&0xffff
	d := table(at, off, 32)
	var start, size, skip int
	switch le.Uint16(d) {
	case 1:
		start, size, skip = int(le.Uint32(d[16:])), int(le.Uint16(d[24:])), int(le.Uint16(d[26:]))
	case 8:
		d = table(at, off, 40)
		size, start, skip = int(le.Uint32(d[20:])), int(le.Uint32(d[24:])), int(le.Uint16(d[34:]))
	default:
		return nil, errPack
	}
	list := table(folders+start, skip, size-3)
	for len(list) > 0 {
		count, where := int(le.Uint32(list))+1, int(le.Uint32(list[4:]))
		list = list[12:]
		for ; count > 0; count-- {
			n := int(le.Uint16(list[6:])) + 1
			if off := int(le.Uint16(list)); string(list[8:8+n]) == name {
				i := table(inodes+where, off, 32)
				if le.Uint16(i) != 2 { // a small file, stored the usual way
					return nil, errPack
				}
				at, fragment, from, size := int(le.Uint32(i[16:])), le.Uint32(i[20:]), int(le.Uint32(i[24:])), int(le.Uint32(i[28:]))
				blocks := size / block
				if fragment == 0xffffffff {
					blocks = (size + block - 1) / block
				}
				if size > 4*mib {
					return nil, errPack
				}
				words := table(inodes+where, off+32, 4*blocks)
				for ; blocks > 0; blocks-- {
					word := le.Uint32(words)
					if word == 0 { // a hole
						out = append(out, make([]byte, min(block, size-len(out)))...)
					} else {
						out = append(out, data(at, word)...)
					}
					at, words = at+int(word&0xffffff), words[4:]
				}
				if fragment != 0xffffffff {
					index := int(le.Uint64(p[fragments+int(fragment)/512*8:]))
					f := table(index, int(fragment)%512*16, 16)
					out = append(out, data(int(le.Uint64(f)), le.Uint32(f[8:]))[from:from+size%block]...)
				}
				if len(out) != size {
					return nil, errPack
				}
				return out, nil
			}
			list = list[8+n:]
		}
	}
	return nil, nil
}
