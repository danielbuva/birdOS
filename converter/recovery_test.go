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
