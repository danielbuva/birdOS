// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
)

// A complete backup covers even unallocated sectors. Keep the original
// BIRDBAK1 format so older readers can restore these backups as well.
func (b *Backup) complete() bool {
	var off int64
	for _, r := range b.rows {
		if r.off != off {
			return false
		}
		off += int64(r.length)
	}
	return off == b.Size && off >= sector
}

// A retry can reuse only this card's backup. Once marked, only the named
// backup can stand in for the card.
func snapshot(card Card, name string, say func(string) Progress) (*Backup, error) {
	id, half := whose(card, card.Size())
	created := false
	if _, err := os.Lstat(name); os.IsNotExist(err) {
		created = true
		if half {
			return nil, errors.New("this card is half converted. Choose the backup that was made of it")
		}
		c, err := look(card, card.Size())
		if err != nil {
			return nil, err
		}
		need := card.Size()
		if free := freeSpace(filepath.Dir(name)); free >= 0 && free < need+need/100+64*mib {
			return nil, fmt.Errorf("the backup needs up to %s, and there is room for %s. Nothing was changed", human(need), human(free))
		}
		if err = makeBackup(card, []Span{{0, need}}, Header{System: detect(c), Size: need}, name, say("backup")); err != nil {
			return nil, err
		}
	} else if err != nil {
		return nil, err
	}
	b, err := openBackup(name)
	if err != nil {
		return nil, err
	}
	switch {
	case b.Size != card.Size() || half && id != b.ID:
		err = errOtherBackup
	case !b.complete() && !half:
		err = errors.New("this backup does not cover the whole card. Choose a new backup file")
	case !half && !created:
		err = b.verify(card, say("compare"))
	}
	if err == nil {
		err = b.verify(nil, say("verify"))
	}
	if err != nil {
		b.Close()
		return nil, err
	}
	return b, nil
}

// Outside the image only clear headers that can be mistaken for a live
// filesystem or partition table. Never touch the publisher's own GPT, even
// on a larger card. An unstarted image can still need a card-size backup.
func staleHeaders(old io.ReaderAt, base *baseImage, size int64) []Span {
	var spans []Span
	clear := func(off, n int64) {
		start, end := max(base.size, off), min(size, off+n)
		if start < end {
			spans = append(spans, Span{start, end - start})
		}
	}
	// Usual alternate GPT (128 entries and its header), including the case
	// where the previous primary is unreadable.
	clear(size-33*sector, 33*sector)
	if h, err := readAt(old, sector, sector); err == nil && string(h[:8]) == "EFI PART" {
		// A smaller image may have left another alternate inside this card.
		if last := le.Uint64(h[32:]); last > 0 && last < uint64(size/sector) {
			count, each := le.Uint32(h[80:]), le.Uint32(h[84:])
			if count <= 1024 && each <= 4096 {
				n := (int64(count)*int64(each)+sector-1)/sector + 1
				clear((int64(last)+1-n)*sector, n*sector)
			}
		}
	}
	// Boot sectors and their copies (FAT32 and exFAT), ext superblocks
	// and the Btrfs signature. Include starts omitted from short images.
	for _, r := range []io.ReaderAt{old, base.f} {
		parts, err := partitions(r, size)
		if err != nil {
			continue
		}
		for _, p := range parts {
			clear(p.span.Off, min(p.span.Len, 24*sector))
			if p.span.Len >= 68*1024 {
				clear(p.span.Off+64*1024, 4096)
			}
		}
	}
	if base.release.Target == "paperplane" {
		clear(paperGames*sector, 24*sector)
	}
	return merge(spans)
}

const paperGames = 4751360

// Only the first sector makes the image visible.
func writeImage(card Card, base *baseImage, old io.ReaderAt, id string, say func(string) Progress) error {
	spans := staleHeaders(old, base, card.Size())
	first, err := readAt(base.f, 0, sector)
	if err != nil {
		return err
	}
	if err = say("write")(0, 1); err != nil {
		return err
	}
	if err = mark(card, id); err != nil {
		return err
	}
	w := &writer{card: card, at: sector, all: base.size - sector + total(spans), progress: say("write"), buf: make([]byte, 0, piece)}
	if _, err = io.CopyN(w, io.NewSectionReader(base.f, sector, base.size-sector), base.size-sector); err != nil {
		return err
	}
	if err = w.flush(); err != nil {
		return err
	}
	for _, s := range spans {
		w.at = s.Off
		if _, err = io.CopyN(w, zeros{}, s.Len); err != nil {
			return err
		}
		if err = w.flush(); err != nil {
			return err
		}
	}
	if err = w.check(say("check")); err != nil {
		return err
	}
	return finish(card, first)
}

// A release that makes the games partition on first start cannot receive
// files yet. Account for each one, including unreadable volumes.
func inventory(c *Contents, target, why string) *Plan {
	p := &Plan{System: detect(c), Target: target, Counts: map[string]int{}}
	if c.Table != "" {
		p.Kept = append(p.Kept, Kept{Path: "Whole card", Size: c.Size, Why: c.Table})
	}
	for _, v := range c.Volumes {
		if v.Bad != "" {
			p.Kept = append(p.Kept, Kept{Path: fmt.Sprintf("%d: whole volume", v.Number), Size: v.Span.Len, Why: v.Bad})
			continue
		}
		for i := range v.Files {
			f := &v.Files[i]
			if !f.Dir && f.Path != upcaseName {
				p.Kept = append(p.Kept, Kept{Path: source{v, f}.String(), Size: f.Size, Why: why})
			}
		}
	}
	return p
}

func (j Job) plan(c *Contents, from io.ReaderAt, base *baseImage) (*Plan, error) {
	if j.foreign() {
		r, err := published(j.Target)
		if err != nil {
			return nil, err
		}
		p := inventory(c, j.Target, "Only the published image is being installed")
		p.Next = r.Next
		if r.Digest == "" {
			p.Warning = noStockSum
			if base.sum != "" {
				p.Warning += ". Local SHA-256 " + base.sum
			}
		}
		return p, nil
	}
	return makePlan(c, from, base, j.Answers)
}
