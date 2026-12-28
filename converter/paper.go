// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"errors"
	"fmt"
	"time"
)

// PaperPlane makes GAMES once, only if the third partition entry is empty.
// An odd length or type DA tells it that formatting was interrupted. Publish
// its finished type and even length only after the files have been checked.
func paperLayout(base *baseImage, p *Plan, size int64) (*dataLayout, error) {
	const start = paperGames * sector
	sectors := (size/sector - paperGames) &^ 1
	if sectors < 64*mib/sector || size/sector > 1<<32 {
		return nil, errFull
	}
	if base.f != nil {
		head, err := readAt(base.f, 0, sector)
		if err != nil {
			return nil, err
		}
		parts, err := partitions(base.f, size)
		if err != nil {
			return nil, err
		}
		if !zero(head[478:494]) || base.size > start {
			return nil, errors.New("this PaperPlane image does not leave entry 3 free for GAMES")
		}
		for _, part := range parts {
			if part.span.end() > start {
				return nil, errors.New("another partition would overlap GAMES")
			}
		}
	}
	tree := fatTree()
	for _, dir := range []string{"Roms", "Saves", "States", "Bios", "Screenshots", "Update", "PaperPlane/logs"} {
		if err := tree.put(dir, time.Time{}, 0, nil); err != nil {
			return nil, err
		}
	}
	keep := p.Moves[:0]
	for _, m := range p.Moves {
		if m.size > 0xffffffff {
			p.remove(m, "FAT32 cannot hold a file of 4 GiB or more")
			continue
		}
		if err := tree.put(m.To, m.time, m.size, m.open); err != nil {
			p.remove(m, err.Error())
			continue
		}
		keep = append(keep, m)
	}
	p.Moves = keep
	if len(keep) == 0 {
		return nil, nil
	}
	v, cluster, err := tree.fat32(paperGames, sectors, "GAMES", uint32(time.Now().Unix()))
	if err != nil {
		if v != nil && errors.Is(err, errFull) {
			return nil, fmt.Errorf("%w. GAMES needs %s and has %s", errFull, human(v.heap+v.used*cluster), human(v.bytes))
		}
		return nil, err
	}
	p.Next = "GAMES has been prepared. Start PaperPlane on the handheld and check your games before putting the backup away."
	return &dataLayout{v, start, cluster}, nil
}

func (d *dataLayout) paperEntry(first []byte) {
	e := first[478:494]
	// LBA addressing. These CHS addresses mean the geometry is not expressible.
	copy(e[1:], []byte{0xfe, 0xff, 0xff, 0x0c, 0xfe, 0xff, 0xff})
	le.PutUint32(e[8:], paperGames)
	le.PutUint32(e[12:], uint32(d.bytes/sector))
}
