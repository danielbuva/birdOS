// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func fatFixture(t *testing.T, tree *tree, size int64) imageCard {
	t.Helper()
	v, cluster, err := tree.fat32(0, size/sector, "GAMES", 123)
	must(t, err)
	name := filepath.Join(t.TempDir(), "games.img")
	must(t, os.WriteFile(name, nil, 0600))
	must(t, os.Truncate(name, size))
	card, err := openCardImage(name, true)
	must(t, err)
	t.Cleanup(func() { card.Close() })
	data := dataLayout{v, 0, cluster}
	w := &writer{card: card, all: data.written(), progress: quiet("write")}
	must(t, data.write(w))
	must(t, w.flush())
	must(t, w.check(quiet("check")))
	return card
}

func TestMakeFAT32(t *testing.T) {
	tree := fatTree()
	now := time.Date(2026, 12, 27, 8, 0, 0, 0, time.UTC)
	body := []byte("old game progress")
	put := func(name string) error {
		return tree.put(name, now, int64(len(body)), func() io.Reader { return bytes.NewReader(body) })
	}
	must(t, put("Saves/gba/Game.srm"))
	must(t, put("Roms/gba/~0000001"))
	must(t, put("Roms/gba/abcdefghijklm"))
	must(t, put("Roms/gba/"+strings.Repeat("x", 251)+".gba"))
	must(t, put("Roms/gba/Série/鳥 🐦.gba"))
	must(t, tree.put("PaperPlane/logs", now, 0, nil))
	must(t, tree.put("Empty", now, 0, func() io.Reader { return bytes.NewReader(nil) }))
	if !errors.Is(put("ROMS/GBA/SÉRIE/鳥 🐦.gba"), errTaken) {
		t.Fatal("name collision")
	}
	for i := range 80 {
		must(t, put(fmt.Sprintf("Roms/gba/Long game (%03d).gba", i)))
	}
	card := fatFixture(t, tree, 64*mib)
	c, err := look(card, card.Size())
	must(t, err)
	if len(c.Volumes) != 1 || detect(c) != "paperplane" {
		t.Fatal(c)
	}
	v := c.Volumes[0]
	if v.Bad != "" || v.Label != "GAMES" || v.Kind != "FAT32" {
		t.Fatal(v.Bad, v.Label, v.Kind)
	}
	for _, f := range v.Files {
		if tree.find(f.Path) == nil {
			t.Fatalf("unrecognized name %q", f.Path)
		}
		if !f.Dir && f.Size > 0 {
			got, err := f.read(card, mib)
			must(t, err)
			if !bytes.Equal(got, body) {
				t.Fatal(f.Path)
			}
		}
	}
	if len(v.Files) != 93 {
		t.Fatal("missing files", len(v.Files))
	}
	t.Run("independent readers", func(t *testing.T) {
		for _, tool := range []string{"fsck.fat", "mtype"} {
			if _, err := exec.LookPath(tool); err != nil {
				t.Skip(tool + " missing")
			}
		}
		if out, err := exec.Command("fsck.fat", "-n", card.Name()).CombinedOutput(); err != nil {
			t.Fatalf("%v: %s", err, out)
		}
		if out, err := exec.Command("mtype", "-i", card.Name(), "::/Saves/gba/Game.srm").CombinedOutput(); err != nil || !bytes.Equal(out, body) {
			t.Fatalf("%v: %s", err, out)
		}
	})
}

func TestFATCapacity(t *testing.T) {
	tree := fatTree()
	if _, _, err := tree.fat32(0, 16*mib/sector, "GAMES", 1); !errors.Is(err, errFull) {
		t.Fatal(err)
	}
	must(t, tree.put("Large", time.Time{}, 128*mib, func() io.Reader { return zeros{} }))
	if _, _, err := tree.fat32(0, 64*mib/sector, "GAMES", 1); !errors.Is(err, errFull) {
		t.Fatal(err)
	}
	tree.find("Large").size = 1 << 32
	if _, _, err := tree.fat32(0, 64*1024*mib/sector, "GAMES", 1); err == nil {
		t.Fatal("a FAT32 file of 4 GiB")
	}
}
