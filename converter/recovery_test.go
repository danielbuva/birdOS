// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"errors"
	"io"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
)

type badRead struct{ Card }

func (c badRead) ReadAt(p []byte, off int64) (int, error) {
	if off == 0 {
		return 0, io.ErrUnexpectedEOF
	}
	return c.Card.ReadAt(p, off)
}

type lateRead struct {
	Card
	returned atomic.Bool
	active   atomic.Int32
	late     atomic.Bool
}

func (c *lateRead) ReadAt(p []byte, off int64) (int, error) {
	c.active.Add(1)
	defer c.active.Add(-1)
	n, err := c.Card.ReadAt(p, off)
	if c.returned.Load() {
		c.late.Store(true)
	}
	return n, err
}

func TestDetached(t *testing.T) {
	useTempRecords(t)
	dir := t.TempDir()
	name := filepath.Join(dir, "card.img")
	must(t, os.WriteFile(name, bytes.Repeat([]byte{0x72}, 20*piece), 0600))
	card, err := openCardImage(name, true)
	must(t, err)
	defer card.Close()
	path := filepath.Join(dir, "copy.birdbackup")
	wrapped := &lateRead{Card: card}
	err = makeBackup(wrapped, []Span{{0, card.Size()}}, Header{Size: card.Size()}, path, func(int64, int64) error { return errStopped })
	wrapped.returned.Store(true)
	if !errors.Is(err, errStopped) || wrapped.active.Load() != 0 || wrapped.late.Load() {
		t.Fatal("still using a card after Stop", err)
	}
	if _, err = os.Stat(path); !os.IsNotExist(err) {
		t.Fatal("published a stopped backup")
	}
	if _, err = study(badRead{card}); err == nil {
		t.Fatal("a read failure was shown as an empty card")
	}
	if _, err = snapshot(badRead{card}, path, quiet); err == nil {
		t.Fatal("accepted unreadable first sector")
	}
}

func TestChangedLoader(t *testing.T) {
	useTempRecords(t)
	dir := t.TempDir()
	name := filepath.Join(dir, "synthetic.img")
	must(t, os.WriteFile(name, bytes.Repeat([]byte{0x48}, 4*mib), 0600))
	r, _ := published("knulli")
	img, _ := standIn(t, r, fakeImage("knulli"))
	j := Job{Target: r.Target, Image: img, Card: name, Backup: filepath.Join(dir, "old.birdbackup")}
	_, err := j.run(quiet)
	must(t, err)
	card, err := openCardImage(name, true)
	must(t, err)
	defer card.Close()
	_, err = card.WriteAt([]byte("loader after first start"), 16*sector)
	must(t, err)
	if len(suggestions(card)) != 0 {
		t.Fatal("stale match")
	}
	p := person{t, &server{secret: "test", host: "localhost"}}
	defer p.s.release()
	seen := p.look(name)
	if len(seen.Backups) != 0 || len(seen.Other) != 1 || seen.Other[0].Path != j.Backup || seen.Other[0].Own {
		t.Fatal(seen)
	}
	if err = goBackOn(card, j.Backup, "", loseBird, quiet); err == nil {
		t.Fatal("a suggestion authorized a restore")
	}
	must(t, goBackOn(card, j.Backup, filepath.Join(dir, "keep.birdbackup"), loseNothing, quiet))
	if len(otherRecords(nil)) != 2 {
		t.Fatal("lost the backup of the initialized card")
	}
	must(t, mark(card, unsaved))
	if !errors.Is(finish(&cutCard{Card: card}, make([]byte, sector)), errCut) || !cutShort(card) {
		t.Fatal("a torn final sector was not recognized")
	}
}
