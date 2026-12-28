// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"os"
	"path/filepath"
	"slices"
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

// The old card comes back by mistake, after something else had it open. The
// first program that compared cards took it for another one when it had been
// pulled out without an unmount, and would have written over it.
func TestMoveOldCard(t *testing.T) {
	cards, image := fixtures(t)
	kinds := map[string]bool{}
	for _, name := range cards {
		if filepath.Base(name) == "unknown.img" {
			continue
		}
		t.Run(filepath.Base(name), func(t *testing.T) {
			old, err := openCard(name, false)
			must(t, err)
			defer old.Close()
			off := Job{Card: name, Image: image, Other: true, Backup: filepath.Join(t.TempDir(), "x"+moveEnding)}
			if _, _, err = off.moveOff(old, quiet); err != nil {
				t.Fatal(err)
			}
			b, err := openMove(off.Backup)
			must(t, err)
			defer b.Close()
			if len(b.Moving.Names) == 0 {
				t.Fatal("no names to know the card by")
			}
			parts, err := partitions(old, old.Size())
			must(t, err)
			each := func(c Card, change func(head []byte) bool) (did bool) {
				for _, p := range parts {
					head, err := readAt(c, p.span.Off, 4096)
					must(t, err)
					if change(head) {
						did = true
						_, err = c.WriteAt(head, p.span.Off)
						must(t, err)
					}
				}
				return
			}
			fat := func(h []byte) bool {
				return h[510] == 0x55 && h[511] == 0xaa && string(h[3:11]) != "EXFAT   " && h[16] != 0
			}
			exfat := func(h []byte) bool { return string(h[3:11]) == "EXFAT   " }
			for what, change := range map[string]func(Card) bool{
				"as it was": func(Card) bool { return true },
				"FAT pulled out": func(c Card) bool {
					return each(c, func(h []byte) bool {
						if !fat(h) {
							return false
						}
						if h[22] == 0 && h[23] == 0 {
							h[65] |= 1
						} else {
							h[37] |= 1
						}
						return true
					})
				},
				"FAT renamed": func(c Card) bool {
					return each(c, func(h []byte) bool {
						if fat(h) {
							copy(h[3:11], "BSD  4.4")
							copy(h[71:82], "MY CARD    ")
						}
						return fat(h)
					})
				},
				"exFAT pulled out": func(c Card) bool {
					return each(c, func(h []byte) bool {
						if exfat(h) {
							h[106] |= 2
							h[112] = 0xff
						}
						return exfat(h)
					})
				},
				"signature of the disk": func(c Card) bool {
					_, err := c.WriteAt([]byte{1, 2, 3, 4}, 440)
					must(t, err)
					return true
				},
				"another number in each file system": func(c Card) bool { // then the files tell
					return each(c, func(h []byte) bool {
						if exfat(h) {
							h[100] ^= 0x55
						} else if fat(h) {
							h[67], h[39] = h[67]^0x55, h[39]^0x55
						}
						return exfat(h) || fat(h)
					})
				},
				"no table": func(c Card) bool {
					_, err := c.WriteAt(make([]byte, 2*sector), 0)
					must(t, err)
					return true
				},
				"another reader": func(c Card) bool {
					must(t, os.Truncate(c.(imageCard).Name(), c.Size()+mib))
					return true
				},
			} {
				c := copyOf(t, name)
				if !change(c) {
					continue
				}
				kinds[what] = true
				again, err := openCardImage(c.Name(), true)
				must(t, err)
				made := &cutCard{Card: again, left: 0}
				if _, err := (Job{Card: c.Name(), Move: off.Backup, Unsaved: true}).runOn(made, quiet); !errors.Is(err, errOldCard) || made.made != 0 {
					t.Errorf("%s: %v, %d writes", what, err, made.made)
				}
				if s, err := study(again); err != nil {
					t.Error(what, err)
				} else if _, err := (Job{Card: c.Name(), Move: off.Backup, Target: "birdos"}).previewOn(again, s); !errors.Is(err, errOldCard) {
					t.Errorf("%s, in the window: %v", what, err)
				}
				again.Close()
				c.Close()
				os.Remove(c.Name())
			}
			// The files that moved were renamed or deleted since the copy was
			// made. What is left there is nowhere else.
			moved := map[string]bool{}
			for _, n := range b.Moving.Names {
				moved[n] = true
			}
			for what, change := range map[string]func(v *Volume, f File) []File{
				"folders renamed": func(v *Volume, f File) []File { f.Path = "Old/" + f.Path; return []File{f} },
				"files deleted": func(v *Volume, f File) []File {
					if moved[nameOf(source{v, &f}.String(), f.Size)] {
						f.Path, f.Size = "Letters/one of mine.txt", 5
					}
					return []File{f}
				},
				"formatted since": func(v *Volume, f File) []File {
					return []File{{Path: ".Spotlight-V100", Dir: true}, {Path: ".Spotlight-V100/store.db", Size: 9}}
				},
			} {
				c, err := look(old, old.Size())
				must(t, err)
				for _, v := range c.Volumes {
					if !slices.Contains(b.Moving.Volumes, v.Number) {
						continue
					}
					var files []File
					for _, f := range v.Files {
						files = append(files, change(v, f)...)
					}
					v.Files = files
				}
				// A file system that can't be read may hold anything.
				bad := slices.ContainsFunc(c.Volumes, func(v *Volume) bool { return v.Bad != "" })
				want := what != "formatted since" || bad
				if same, err := sameCard(old, c, b); same != want || err != nil {
					t.Errorf("%s: taken for the old card: %v, %v", what, same, err)
				}
				if !want {
					kinds[what] = true
				}
			}
			// birdOS alone has the numbers of every birdOS card and none of the files.
			fresh := copyOf(t, image)
			s, err := study(fresh)
			must(t, err)
			if same, err := sameCard(fresh, s.c, b); same || err != nil {
				t.Errorf("a card with birdOS alone was taken for the old one: %v", err)
			}
		})
	}
	for _, what := range []string{"FAT pulled out", "exFAT pulled out", "FAT renamed", "formatted since"} {
		if !kinds[what] {
			t.Errorf("no card to try %q on", what)
		}
	}
}
