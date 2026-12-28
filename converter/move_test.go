// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// The new card is pulled out at several writes. The copy stays until one try
// was whole, and the old card is never written to.
func TestMoveCuts(t *testing.T) {
	cards, image := fixtures(t)
	for _, name := range cards {
		if filepath.Base(name) != "stock.img" {
			continue
		}
		old := &cutCard{Card: copyOf(t, name), left: 0} // any write fails
		off := Job{Card: name, Image: image, Other: true, Backup: filepath.Join(t.TempDir(), "x"+moveEnding)}
		plan, m, err := off.moveOff(old, quiet)
		must(t, err)
		if old.made != 0 || m.Files != len(plan.Moves) {
			t.Fatal("the old card was written to")
		}
		if _, err := openBackup(off.Backup); err == nil {
			t.Fatal("a copy of some files passed for a backup")
		}
		file := filepath.Join(t.TempDir(), "new.img")
		must(t, os.WriteFile(file, nil, 0600))
		must(t, os.Truncate(file, 4<<30))
		card, err := openCardImage(file, true)
		must(t, err)
		defer card.Close()
		on := Job{Card: file, Move: off.Backup, Unsaved: true}
		if _, err := (Job{Card: file, Move: off.Backup}).runOn(card, quiet); err == nil {
			t.Fatal("wrote over a card nobody gave up")
		}
		for _, cut := range []int{0, 1, 2, 9, 40} {
			if _, err := on.runOn(&cutCard{Card: card, left: cut}, quiet); !errors.Is(err, errCut) {
				t.Fatalf("cut %d: %v", cut, err)
			}
			if _, err := os.Stat(off.Backup); err != nil {
				t.Fatal("the copy went before the card was done")
			}
		}
		_, err = on.runOn(card, quiet)
		must(t, err)
		s, err := study(card)
		must(t, err)
		if s.half || s.cut || detect(s.c) != "birdos" {
			t.Fatal("the new card is not whole")
		}
		if _, err := os.Stat(off.Backup); !os.IsNotExist(err) {
			t.Fatal("the copy was left behind")
		}
	}
}
