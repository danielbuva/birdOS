// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
)

// A retry can reuse only this card's backup. Once marked, only the named
// backup can stand in for the card.
func snapshot(card Card, name string, say func(string) Progress) (*Backup, error) {
	id, err := recoveryMark(card)
	if err != nil {
		return nil, err
	}
	half := id != "" && id != unsaved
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
		need := total(c.Used)
		if free := freeSpace(filepath.Dir(name)); free >= 0 && free < need+need/100+64*mib {
			return nil, fmt.Errorf("the backup needs up to %s, and there is room for %s. Nothing was changed", human(need), human(free))
		}
		if err = makeBackup(card, c.Used, Header{System: detect(c), Size: card.Size()}, name, say("backup")); err != nil {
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

// An alternate GPT normally ends at the end of the card. On an image
// that has not yet expanded, the primary points to an earlier copy.
func alternateTables(old io.ReaderAt, size int64) []Span {
	var spans []Span
	clear := func(off, n int64) {
		start := max(int64(sector), off)
		if end := min(size, off+n); end > start {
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
	return merge(spans)
}

// A backup restores its own tables and all its used bytes. Remove a
// different system's alternate tables only in the gaps between those bytes.
func (b *Backup) staleTables(card Card) []Span {
	var spans []Span
	for _, s := range alternateTables(card, card.Size()) {
		at := s.Off
		for _, r := range b.rows {
			if r.off >= s.end() || at >= s.end() {
				break
			}
			if r.off > at {
				spans = append(spans, Span{at, r.off - at})
			}
			at = max(at, r.off+int64(r.length))
		}
		if at < s.end() {
			spans = append(spans, Span{at, s.end() - at})
		}
	}
	return spans
}

// Seek straight to each header. An ordinary writer seek may zero a small
// intervening gap when laying out a new filesystem.
func (w *writer) clearHeaders(spans []Span) error {
	if err := w.flush(); err != nil {
		return err
	}
	for _, s := range spans {
		w.at = s.Off
		if _, err := io.CopyN(w, zeros{}, s.Len); err != nil {
			return err
		}
		if err := w.flush(); err != nil {
			return err
		}
	}
	return nil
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
	for _, s := range alternateTables(old, size) {
		clear(s.Off, s.Len)
	}
	// Boot sectors and their copies (FAT32 and exFAT), ext superblocks
	// and the Btrfs signature. Include starts omitted from short images.
	for i, r := range []io.ReaderAt{old, base.f} {
		parts, err := partitions(r, size)
		if err != nil {
			continue
		}
		var end int64
		for _, p := range parts {
			end = max(end, p.span.end())
			clear(p.span.Off, min(p.span.Len, 24*sector))
			if p.span.Len >= 68*1024 {
				clear(p.span.Off+64*1024, 4096)
			}
		}
		// First start may create a new partition just after the last one.
		if i == 1 && end >= base.size {
			clear(end, 24*sector)
			clear(end+64*1024, 4096)
		}
	}
	if base.release.Target == "paperplane" {
		clear(paperGames*sector, 24*sector)
		clear(paperGames*sector+64*1024, 4096)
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
	extra := int64(0)
	if d := base.paper; d != nil {
		d.paperEntry(first)
		extra = d.written()
		// Do not clear (and later check as blank) anything that the new FAT
		// or a file will occupy. The old backup GPT may be in the free tail.
		valid := spans[:0:0]
		for _, s := range spans {
			if s.Off < d.start {
				valid = append(valid, Span{s.Off, min(d.start, s.end()) - s.Off})
			}
			from := max(s.Off, d.start+d.heap+d.used*d.cluster)
			if from < s.end() {
				valid = append(valid, Span{from, s.end() - from})
			}
		}
		spans = valid
	}
	if err = say("write")(0, 1); err != nil {
		return err
	}
	if err = mark(card, id); err != nil {
		return err
	}
	w := &writer{card: card, at: sector, all: base.size - sector + total(spans) + extra, progress: say("write"), buf: make([]byte, 0, piece)}
	// First, because a retry after a cut can't read the old partitions any more.
	if err = w.clearHeaders(spans); err != nil {
		return err
	}
	w.at = sector
	if _, err = io.CopyN(w, io.NewSectionReader(base.f, sector, base.size-sector), base.size-sector); err != nil {
		return err
	}
	if d := base.paper; d != nil {
		if err = d.write(w); err != nil {
			return err
		}
	}
	if err = w.flush(); err != nil {
		return err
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
		if base.release != nil {
			r = *base.release
		}
		var p *Plan
		if j.Target == "paperplane" && !j.Answers.Fresh && slices.ContainsFunc(c.Volumes, func(v *Volume) bool { return v.Bad == "" }) {
			base.dest = destinations[j.Target]
			base.cores = base.dest.cores()
			p, err = makePlan(c, from, base, j.Answers)
			if err != nil {
				return nil, err
			}
			p.Next = r.Next
			base.paper = nil
			if len(p.Moves) > 0 {
				if base.paper, err = paperLayout(base, p, c.Size); err != nil {
					return nil, err
				}
			}
			p.account(c)
		} else {
			p = inventory(c, j.Target, "Only the published image is being installed")
			p.Next = r.Next
		}
		if r.Digest == "" {
			p.Warning = noStockSum
			if base.sum != "" {
				p.Warning += ". Local SHA-256 " + base.sum
			}
		}
		return p, nil
	}
	p, err := makePlan(c, from, base, j.Answers)
	if err == nil {
		p.account(c)
	}
	return p, err
}
