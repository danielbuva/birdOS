// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

func extFixture(t *testing.T, target string, extra ...map[string]string) imageCard {
	t.Helper()
	for _, tool := range []string{"mke2fs", "e2fsck", "debugfs"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skip(tool)
		}
	}
	dir := t.TempDir()
	root := filepath.Join(dir, "files")
	for _, name := range []string{examples[target].marker, "roms/gb/Old.gb", "manual.txt"} {
		p := filepath.Join(root, name)
		must(t, os.MkdirAll(filepath.Dir(p), 0755))
		must(t, os.WriteFile(p, []byte("present"), 0644))
	}
	for _, files := range extra {
		for name, data := range files {
			p := filepath.Join(root, name)
			must(t, os.MkdirAll(filepath.Dir(p), 0755))
			must(t, os.WriteFile(p, []byte(data), 0644))
		}
	}
	must(t, os.Symlink("manual.txt", filepath.Join(root, "link")))
	part := filepath.Join(dir, "share.img")
	if out, err := exec.Command("mke2fs", "-q", "-F", "-t", "ext4", "-L", "SHARE", "-d", root, part, "32M").CombinedOutput(); err != nil {
		t.Fatal(err, string(out))
	}
	f, err := os.Open(part)
	must(t, err)
	defer f.Close()
	name := filepath.Join(dir, "card.img")
	cardFile, err := os.Create(name)
	must(t, err)
	first := make([]byte, mib)
	mbrEntry(first, 1, 0x83, mib/sector, 32*mib/sector)
	_, err = cardFile.Write(first)
	must(t, err)
	_, err = io.Copy(cardFile, f)
	must(t, err)
	must(t, cardFile.Close())
	card, err := openCardImage(name, true)
	must(t, err)
	t.Cleanup(func() { card.Close() })
	return card
}

func TestCarryExt4(t *testing.T) {
	useTempRecords(t)
	old := sourceFixture(t, "birdos")
	for _, target := range []string{"knulli", "rocknix"} {
		t.Run(target, func(t *testing.T) {
			card := extFixture(t, target)
			j := carryJob(t, card, old, target)
			p, err := j.preview()
			must(t, err)
			if p.Counts["games"] != 1 {
				t.Fatal(p)
			}
			if _, err := j.runOn(&cutCard{Card: card, left: 1}, quiet); !errors.Is(err, errCut) {
				t.Fatal(err)
			}
			if _, half := whose(card, card.Size()); !half {
				t.Fatal("cut not detected")
			}
			_, err = j.run(quiet)
			must(t, err)
			c, err := look(card, card.Size())
			must(t, err)
			v, err := initialized(c, target)
			must(t, err)
			got := filesAt(t, card, v)
			e := examples[target]
			if got[e.game] != "rom" || got[e.save] != sampleSave || got[e.state] != "state" || got[e.art] != "picture" || got[e.list] == "" || got["manual.txt"] != "present" || got["roms/gb/Old.gb"] != "present" {
				t.Fatal(sortedKeys(got))
			}
			checkVolume(t, card, v)
			must(t, goBackOn(card, j.Backup, "", loseAny, quiet))
			b, err := openBackup(j.Backup)
			must(t, err)
			defer b.Close()
			must(t, b.verify(card, quiet("check")))
		})
	}
}

func TestExtPath(t *testing.T) {
	v := &Volume{Files: []File{{Path: "link", Odd: oddLink}}}
	for _, name := range []string{"link/game", "../save", "roms/g\\b/thing", "roms/gb/quote\"", "roms/gb/x\nline", "/not-here", "roms//empty", "roms/./dot"} {
		if _, err := extScript(t.TempDir(), v, []Move{testMove(name, "data")}); err == nil {
			t.Fatal(name)
		}
	}
}
