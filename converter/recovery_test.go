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

type oneReadFailure struct {
	Card
	seen bool
}

func (c *oneReadFailure) ReadAt(b []byte, off int64) (int, error) {
	if off == 0 && !c.seen {
		c.seen = true
		return 0, io.ErrUnexpectedEOF
	}
	return c.Card.ReadAt(b, off)
}

func TestUnreadableMark(t *testing.T) {
	useTempRecords(t)
	old := sourceFixture(t, "knulli")
	r, _ := published("knulli")
	image, _ := standIn(t, r, fakeImage("knulli"))
	card := fatFixture(t, sampleTree(t, exampleFiles("muos")), 64*mib)
	id := newID()
	must(t, mark(card, id))
	blocked := &cutCard{Card: card}
	fail := func() Card { return &oneReadFailure{Card: blocked} }
	j := Job{Image: image, Card: card.Name(), Target: r.Target, Answers: Answers{Fresh: true}, Unsaved: true}
	if _, err := j.runOn(fail(), quiet); !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatal("erase", err)
	}
	j.Unsaved = false
	j.Backup = filepath.Join(t.TempDir(), "new.birdbackup")
	if _, err := j.runOn(fail(), quiet); !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatal("install", err)
	}
	if err := goBackOn(fail(), old, "", loseAny, quiet); !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatal("restore", err)
	}
	if _, err := carryJob(t, card, old, "muos").runOn(fail(), quiet); !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatal("transfer", err)
	}
	if blocked.made != 0 {
		t.Fatal("ignored failed recovery read")
	}
	if got, half := whose(card, card.Size()); got != id || !half {
		t.Fatal("lost mark", got)
	}
	if err := goBackOn(blocked, old, "", loseAny, quiet); !errors.Is(err, errOtherBackup) {
		t.Fatal(err)
	}
	_, err := card.WriteAt([]byte(unfinished+newID()), sector/2)
	must(t, err)
	if _, err := study(card); err == nil {
		t.Fatal("accepted inconsistent recovery IDs")
	}
}

func TestUnfinishedSnapshot(t *testing.T) {
	useTempRecords(t)
	card := fatFixture(t, sampleTree(t, exampleFiles("stock")), 64*mib)
	head, err := readAt(card, 0, sector)
	must(t, err)
	must(t, mark(card, unsaved))
	file := filepath.Join(t.TempDir(), "unfinished.birdbackup")
	must(t, makeBackup(card, []Span{{0, card.Size()}}, Header{Size: card.Size()}, file, quiet("backup")))
	must(t, finish(card, head))
	blocked := &cutCard{Card: card}
	if err := goBackOn(blocked, file, "", loseAny, quiet); err == nil || blocked.made != 0 {
		t.Fatal("restored a snapshot of an incomplete installation", err)
	}
}
