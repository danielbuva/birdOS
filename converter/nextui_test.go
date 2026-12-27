// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

// A protective MBR, a GPT, a FAT32 partition 7 and space for the backup
// table. No contents from either project.
func baseFixture(t *testing.T, expanded bool) imageCard {
	return baseFixtureWith(t, expanded, map[string]string{"baseos.conf": "settings", "README.txt": "BaseOS instructions"})
}

func baseFixtureWith(t *testing.T, expanded bool, files map[string]string) imageCard {
	t.Helper()
	size := int64(64 * mib)
	if expanded {
		size += 8 * mib
	}
	card := partitionedSize(t, sampleTree(t, files), "FAT32", "BASEOS", size)
	table := make([]byte, 4*sector)
	mbrEntry(table, 1, 0xee, 1, int(card.Size()/sector+32))
	h := table[sector:]
	copy(h, "EFI PART")
	le.PutUint64(h[72:], 2)
	le.PutUint32(h[80:], 7)
	le.PutUint32(h[84:], 128)
	p := table[2*sector+6*128:]
	p[0] = 1
	le.PutUint64(p[32:], mib/sector)
	le.PutUint64(p[40:], uint64(card.Size()/sector-1))
	_, err := card.WriteAt(table, 0)
	must(t, err)
	must(t, card.Truncate(card.Size()+33*sector))
	c, err := openCardImage(card.Name(), true)
	must(t, err)
	t.Cleanup(func() { c.Close() })
	_, err = c.WriteAt([]byte("EFI PART"), c.Size()-sector)
	must(t, err)
	return c
}
func bundleFixture(t *testing.T, extra string) string {
	t.Helper()
	var buf bytes.Buffer
	z := zip.NewWriter(&buf)
	items := map[string]string{"MinUI.zip": "still zipped", "h700/dmenu.bin": "launcher", "Roms/Game Boy (GB)/": "", "Saves/GB/": "", "README.txt": "NextUI instructions", "trimui/app/.tmp_update/h700.sh": "hidden folder"}
	if extra != "" {
		items[extra] = "invalid"
	}
	for _, name := range sortedKeys(items) {
		f, err := z.Create(name)
		must(t, err)
		_, err = f.Write([]byte(items[name]))
		must(t, err)
	}
	must(t, z.Close())
	original := nextUI
	t.Cleanup(func() { nextUI = original })
	nextUI.Digest = fmt.Sprintf("%x", sha256.Sum256(buf.Bytes()))
	nextUI.Bytes = int64(buf.Len())
	name := filepath.Join(t.TempDir(), nextUI.File)
	must(t, os.WriteFile(name, buf.Bytes(), 0600))
	return name
}

func TestAddNextUI(t *testing.T) {
	useTempRecords(t)
	card := baseFixture(t, true)
	j := Job{Card: card.Name(), Image: bundleFixture(t, ""), Target: "nextui", Backup: filepath.Join(t.TempDir(), "before.birdbackup")}
	p := person{t, &server{secret: "test", host: "localhost"}}
	defer p.s.release()
	if seen := p.look(card.Name()); seen.Initialized != "nextui" {
		t.Fatal(seen)
	}
	var plan Preview
	if bad := p.ask("preview", j, &plan); bad != "" || plan.Counts["frontend"] != 4 {
		t.Fatal(bad, plan)
	}
	p.s.release()
	if _, err := j.runOn(&cutCard{Card: card, left: 2}, quiet); !errors.Is(err, errCut) {
		t.Fatal(err)
	}
	seen := p.look(card.Name())
	if !seen.Half || seen.Target != "nextui" || len(seen.Backups) != 1 || !seen.Backups[0].Own {
		t.Fatal(seen)
	}
	if msg := p.ask("convert", j, nil); msg != "" {
		t.Fatal(msg)
	}
	if end := p.wait(""); end.Failed != "" || !end.Touched {
		t.Fatal(end.Failed)
	}
	c, err := look(card, card.Size())
	must(t, err)
	v := c.Volumes[0]
	got := filesAt(t, card, v)
	for name, want := range map[string]string{"h700/dmenu.bin": "launcher", "MinUI.zip": "still zipped", "README.txt": "BaseOS instructions", "NextUI README.txt": "NextUI instructions", "trimui/app/.tmp_update/h700.sh": "hidden folder", "Saves/GB/": "", "Roms/Game Boy (GB)/": ""} {
		if actual, ok := got[name]; !ok || actual != want {
			t.Fatal(name, got)
		}
	}
	checkVolume(t, card, v)
	header, err := readAt(card, card.Size()-sector, 8)
	must(t, err)
	if string(header) != "EFI PART" {
		t.Fatal("lost the GPT")
	}
	if _, err = j.preview(); err == nil {
		t.Fatal("overwrote pending frontend")
	}
	must(t, goBackOn(card, j.Backup, "", loseAny, quiet))
	b, err := openBackup(j.Backup)
	must(t, err)
	defer b.Close()
	must(t, b.verify(card, quiet("check")))
}

func TestNextUIGuards(t *testing.T) {
	useTempRecords(t)
	for _, reason := range []string{"unexpanded", "damaged", "traversal", "erase"} {
		t.Run(reason, func(t *testing.T) {
			extra := ""
			if reason == "traversal" {
				extra = "../unexpected"
			}
			card := baseFixture(t, reason != "unexpanded")
			j := Job{Card: card.Name(), Image: bundleFixture(t, extra), Target: "nextui", Backup: filepath.Join(t.TempDir(), "before.birdbackup"), Unsaved: reason == "erase"}
			if reason == "damaged" {
				f, err := os.OpenFile(j.Image, os.O_WRONLY, 0600)
				must(t, err)
				_, err = f.Write([]byte("xxx"))
				must(t, err)
				must(t, f.Close())
			}
			never := &cutCard{Card: card}
			if _, err := j.runOn(never, quiet); err == nil || never.made != 0 {
				t.Fatal("wrote to card", err)
			}
		})
	}
}
