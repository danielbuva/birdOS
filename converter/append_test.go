// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func partitioned(t *testing.T, tree *tree, kind, label string) imageCard {
	t.Helper()
	return partitionedSize(t, tree, kind, label, 64*mib)
}

func compactCaseTable(tree *tree) {
	// Compact runs of unchanged characters as in exFAT's upcase table.
	for i := 0; i < len(tree.upper); {
		j := i
		for j < len(tree.upper) && tree.upper[j] == uint16(j) {
			j++
		}
		if j-i > 2 {
			tree.upcase = le.AppendUint16(tree.upcase, 0xffff)
			tree.upcase = le.AppendUint16(tree.upcase, uint16(j-i))
			i = j
		} else {
			tree.upcase = le.AppendUint16(tree.upcase, tree.upper[i])
			i++
		}
	}
}

func partitionedSize(t *testing.T, tree *tree, kind, label string, length int64) imageCard {
	t.Helper()
	var v *volume
	var cluster int64
	var err error
	typ := byte(0xc)
	if kind == "exFAT" {
		compactCaseTable(tree)
		v, err = tree.layout(mib/sector, length/sector, label, 123)
		typ, cluster = 7, newCluster
	} else {
		v, cluster, err = tree.fat32(mib/sector, length/sector, label, 123)
	}
	must(t, err)
	name := filepath.Join(t.TempDir(), "card.img")
	head := make([]byte, mib)
	mbrEntry(head, 1, typ, mib/sector, int(length/sector))
	copy(head[16*sector:], "made-up loader")
	must(t, os.WriteFile(name, head, 0600))
	must(t, os.Truncate(name, mib+length))
	card, err := openCardImage(name, true)
	must(t, err)
	t.Cleanup(func() { card.Close() })
	d := dataLayout{v, mib, cluster}
	w := &writer{card: card, all: d.written(), progress: quiet("write")}
	must(t, d.write(w))
	must(t, w.flush())
	return card
}

func checkVolume(t *testing.T, card Card, v *Volume) {
	t.Helper()
	checker := map[string]string{"FAT32": "fsck.fat", "exFAT": "fsck.exfat", "ext4": "e2fsck"}[v.Kind]
	if _, err := exec.LookPath(checker); err != nil {
		t.Log("external check skipped", err)
		return
	}
	path := filepath.Join(t.TempDir(), "data.img")
	f, err := os.Create(path)
	must(t, err)
	_, err = io.CopyN(f, io.NewSectionReader(card, v.Span.Off, v.Span.Len), v.Span.Len)
	must(t, err)
	must(t, f.Close())
	if out, err := exec.Command(checker, "-n", path).CombinedOutput(); err != nil {
		t.Fatalf("%s: %v\n%s", checker, err, out)
	}
}

func testMove(name, body string) Move {
	return Move{To: name, size: int64(len(body)), open: func() io.Reader { return strings.NewReader(body) }}
}

func TestAddToFAT(t *testing.T) {
	for _, kind := range []string{"FAT32", "exFAT"} {
		t.Run(kind, func(t *testing.T) {
			old := map[string]string{"Roms/GB/Old.gb": "mine", "Roms/GB/Other.gb": "theirs", "untouched.txt": "ordinary data"}
			card := partitioned(t, sampleTree(t, old), kind, "TEST")
			c, err := look(card, card.Size())
			must(t, err)
			before := c.Volumes[0]
			if before.Bad != "" || before.Whole != "" {
				t.Fatal(before.Bad, before.Whole)
			}
			for _, m := range []Move{testMove("roms/gb/OLD.GB", "different"), testMove("untouched.txt/nested.bin", "bad"), testMove("bad/../name", "bad"), {To: "too big", size: 65 * mib, open: func() io.Reader { panic("should only plan") }}} {
				if _, err := appendFAT(card, before, []Move{m}); err == nil || m.To == "too big" && !errors.Is(err, errFull) {
					t.Fatal(m.To, err)
				}
			}
			moves := []Move{testMove("Roms/GB/From elsewhere/鳥 🐦.gb", "a game"), testMove("Saves/GB/Empty.srm", "")}
			n := 50
			if kind == "exFAT" {
				n = 1100
			}
			for i := range n {
				moves = append(moves, testMove(fmt.Sprintf("Roms/GB/Test game number %d.gb", i), ""))
			}
			add, err := appendFAT(card, before, moves)
			must(t, err)
			size, err := add.check(before.Span)
			must(t, err)
			w := &writer{card: card, progress: quiet("write"), all: size}
			must(t, add.write(w))
			must(t, w.check(quiet("check")))
			c, err = look(card, card.Size())
			must(t, err)
			after := c.Volumes[0]
			got := filesAt(t, card, after)
			if len(got) < n+len(old)+2 || after.Label != "TEST" || got[moves[0].To] != "a game" {
				t.Fatal(len(got), after.Label)
			}
			for name, value := range old {
				if got[name] != value {
					t.Errorf("lost %s", name)
				}
				at := func(v *Volume) int64 {
					for _, f := range v.Files {
						if f.Path == name {
							return f.Spans[0].Off
						}
					}
					return -1
				}
				if at(before) != at(after) {
					t.Errorf("moved %s", name)
				}
			}
			checkVolume(t, card, after)
		})
	}
}
