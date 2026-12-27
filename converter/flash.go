// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
)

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

// writeImage puts a published image on a card. Only the first sector makes it
// visible. What lies behind it stays, as with every other program that writes
// images, except where an old file system or partition table could be taken for
// a new one: the start of all the image leaves out, and the very end.
func writeImage(card Card, base *baseImage, id string, say func(string) Progress) error {
	first, err := readAt(base.f, 0, sector)
	if err != nil {
		return err
	}
	parts, err := partitions(base.f, card.Size())
	if err != nil {
		return err
	}
	blank, end := []Span{{base.size, mib}, {card.Size() - mib, mib}}, base.size
	for _, p := range parts {
		if p.span.end() > base.size {
			blank = append(blank, Span{max(p.span.Off, base.size), 4 * mib})
		}
		end = max(end, p.span.end())
	}
	blank = append(blank, Span{end, 8 * mib}) // where a first start makes its own
	for i := range blank {
		s := &blank[i]
		s.Off = max(s.Off, base.size)
		s.Len = min(s.Len, card.Size()-s.Off)
	}
	blank = merge(blank)
	if err = say("write")(0, 1); err != nil {
		return err
	}
	if err = mark(card, id); err != nil {
		return err
	}
	w := &writer{card: card, at: sector, all: base.size - sector + total(blank), progress: say("write"), buf: make([]byte, 0, piece)}
	if _, err = io.CopyN(w, io.NewSectionReader(base.f, sector, base.size-sector), base.size-sector); err != nil {
		return err
	}
	for _, s := range blank {
		if err = w.seek(s.Off); err != nil {
			return err
		}
		if _, err = io.CopyN(w, zeros{}, s.Len); err != nil {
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
