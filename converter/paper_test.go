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

func sampleTree(t *testing.T, files map[string]string) *tree {
	t.Helper()
	tree := fatTree()
	for name, body := range files {
		must(t, tree.put(name, time.Time{}, int64(len(body)), func() io.Reader { return strings.NewReader(body) }))
	}
	return tree
}

func filesAt(t *testing.T, r io.ReaderAt, v *Volume) map[string]string {
	t.Helper()
	if v.Bad != "" {
		t.Fatal(v.Bad)
	}
	out := map[string]string{}
	for i := range v.Files {
		f := &v.Files[i]
		if f.Dir {
			out[f.Path+"/"] = ""
			continue
		}
		if f.Path == upcaseName {
			continue
		}
		b, err := f.read(r, 4*mib)
		must(t, err)
		out[f.Path] = string(b)
	}
	return out
}

func expectKept(t *testing.T, p *Plan, part, reason string) {
	t.Helper()
	for _, k := range append(p.Kept[:len(p.Kept):len(p.Kept)], p.Details...) {
		if strings.Contains(k.Path, part) && strings.Contains(k.Why, reason) {
			return
		}
	}
	t.Errorf("missing %q (%s) in %v %v", part, reason, p.Kept, p.Details)
}

func TestPaperTransfer(t *testing.T) {
	useTempRecords(t)
	battery := strings.Repeat("s", 8192)
	oldFiles := map[string]string{
		"Bird/layout": "birdos", "ROMS/GBA/Sub/Game.gba": "rom", "ROMS/GB/Small.gb": "small",
		"ROMS/GBA/images/Game.png": "picture", "Saves/mgba_p2/GBA/Sub/Game.gba/Game.srm": battery,
		"ROMS/GBA/Bad.gba": "game", "Saves/mgba_p2/GBA/Bad.gba/Bad.srm": "this is not a known portable size",
		"States/mgba_p2_s1/GBA/Sub/Game.gba/Game.state":  "different core",
		"States/gambatte_p2_s1/GB/Small.gb/Small.state1": "state",
		"Bird/state/favorites.txt":                       "/storage/roms/GBA/Sub/Game.gba\n",
		"Bird/state/collections/Old.txt":                 "/storage/roms/GB/Small.gb\n",
		"ROMS/bios/gba_bios.bin":                         "bios", "ROMS/screenshots/S.png": "shot",
		"ROMS/NDS/Other.nds": "not supported", ".DS_Store": "housekeeping",
	}
	const size = paperGames*sector + 64*mib + sector
	card := fatFixture(t, sampleTree(t, oldFiles), size)
	r, _ := published("paperplane")
	raw := fakeImage(r.Target)
	// The real image stops before the end of the second and fourth partitions.
	mbrEntry(raw, 2, 0x83, 4096, 4100000)
	mbrEntry(raw, 4, 0x83, 4104096, paperGames-4104096)
	img, _ := standIn(t, r, raw)
	j := Job{Target: r.Target, Card: card.Name(), Image: img, Backup: filepath.Join(t.TempDir(), "old.birdbackup")}
	pre, err := j.preview()
	must(t, err)
	if pre.System != "birdos" || pre.Counts["saves"] != 1 || len(pre.States) != 1 || pre.Counts["states"] != 0 || pre.Used >= size {
		t.Fatal(pre)
	}
	expectKept(t, pre.Plan, "Bad.srm", "gpsp")
	expectKept(t, pre.Plan, "Game.state", "same emulator")
	expectKept(t, pre.Plan, "favorites.txt > ", "favorites")
	expectKept(t, pre.Plan, "Old.txt > ", "collections")
	expectKept(t, pre.Plan, "Other.nds", "folder")
	expectKept(t, pre.Plan, ".DS_Store", "housekeeping")
	j.Answers.Builds = map[string]bool{"GBA": true, "GB": true}
	// Each interruption must keep entry 3 invisible, including the final
	// torn sector. A second run uses the card's own saved copy.
	for _, stage := range []string{"write", "check"} {
		_, err = j.runOn(card, func(s string) Progress {
			return func(done, total int64) error {
				if s == stage && done > 0 && done*10 >= 9*total {
					return errCut
				}
				return nil
			}
		})
		if !errors.Is(err, errCut) {
			t.Fatalf("did not cut %s: %v", stage, err)
		}
		id, half := whose(card, card.Size())
		if !half || recorded(id).Path != j.Backup {
			t.Fatal("lost the backup")
		}
		if _, err := partitions(card, card.Size()); err == nil {
			t.Fatal("published before checking")
		}
	}
	p, err := j.runOn(card, quiet)
	must(t, err)
	if p.Counts["states"] != 1 || p.Counts["saves"] != 1 || p.Counts["art"] != 1 {
		t.Fatal(p.Counts)
	}
	head, err := readAt(card, 0, sector)
	must(t, err)
	if !bytes.Equal(head[:478], raw[:478]) || !bytes.Equal(head[494:], raw[494:sector]) || head[482] != 0x0c || le.Uint32(head[486:]) != paperGames || le.Uint32(head[490:]) != 64*mib/sector {
		t.Fatal("wrong GAMES entry")
	}
	parts, err := partitions(card, card.Size())
	must(t, err)
	var v *Volume
	for _, part := range parts {
		if part.number == 3 {
			v = readVolume(card, part)
		}
	}
	if v == nil || v.Label != "GAMES" || v.Kind != "FAT32" || v.Bad != "" {
		t.Fatal("missing or broken GAMES")
	}
	got := filesAt(t, card, v)
	for _, dir := range []string{"Roms/", "Saves/", "States/", "Bios/", "Screenshots/", "Update/", "PaperPlane/logs/"} {
		if _, ok := got[dir]; !ok {
			t.Errorf("missing %s", dir)
		}
	}
	for name, want := range map[string]string{"Roms/gba/Sub/Game.gba": "rom", "Saves/gba/Game.srm": battery, "Roms/gba/Sub/boxart/Game.png": "picture", "States/gb/Small.state1": "state", "Bios/gba_bios.bin": "bios", "Screenshots/S.png": "shot"} {
		if got[name] != want {
			t.Errorf("wrong %s", name)
		}
	}
	if _, ok := got["Saves/gba/Bad.srm"]; ok {
		t.Fatal("assumed a gpSP save")
	}
	if _, ok := got["States/gba/Game.state"]; ok {
		t.Fatal("mGBA state went to gpSP")
	}
	if _, err := exec.LookPath("mtype"); err == nil {
		out, err := exec.Command("mtype", "-i", fmt.Sprintf("%s@@%d", card.Name(), paperGames*sector), "::/Saves/gba/Game.srm").CombinedOutput()
		if err != nil || string(out) != battery {
			t.Fatal("mtools", err)
		}
	}
	report, err := os.ReadFile(p.Report)
	must(t, err)
	if !bytes.Contains(report, []byte("Bad.srm")) || !bytes.Contains(report, []byte("favorites.txt")) || !bytes.Contains(report, []byte(".DS_Store")) {
		t.Fatal("incomplete report")
	}
	must(t, goBackOn(card, j.Backup, "", loseAny, quiet))
	b, err := openBackup(j.Backup)
	must(t, err)
	defer b.Close()
	must(t, b.verify(card, quiet("")))
}

func TestPaperSaveChoices(t *testing.T) {
	a, b := strings.Repeat("a", 8192), strings.Repeat("b", 8192)
	card := fatFixture(t, sampleTree(t, map[string]string{
		"ROMS/gba/Two.gba": "rom", "MUOS/save/file/mGBA/Two.srm": a, "MUOS/save/file/gpSP/Two.srm": b,
		"ROMS/gb/Neither.gb": "rom", "MUOS/save/file/mGBA/Neither.srm": a, "MUOS/save/file/SameBoy/Neither.srm": b,
		"ROMS/gba/Equal.gba": "rom", "MUOS/save/file/mGBA/Equal.srm": a, "MUOS/save/file/gpSP/Equal.srm": a,
	}), 64*mib)
	c, err := look(card, card.Size())
	must(t, err)
	for _, target := range []string{"paperplane", "birdos"} {
		base := &baseImage{cores: starts}
		if target == "paperplane" {
			base.dest = destinations[target]
			base.cores = base.dest.cores()
		}
		p, err := makePlan(c, card, base, Answers{})
		must(t, err)
		for _, m := range p.Moves {
			if m.Kind != "saves" {
				continue
			}
			got, err := io.ReadAll(m.open())
			must(t, err)
			if strings.HasSuffix(m.To, "Two.srm") && ((target == "paperplane" && string(got) != b) || (target == "birdos" && string(got) != a)) {
				t.Fatal("wrong save", m)
			}
			if strings.HasSuffix(m.To, "Neither.srm") {
				t.Fatal("picked one arbitrarily", m)
			}
		}
		if p.Counts["saves"] != 2 {
			t.Fatal(p.Counts, p.Kept)
		}
		expectKept(t, p, "Two.srm", "Two different saves")
		expectKept(t, p, "Neither.srm", "Two different saves")
	}
}

func TestPaperEntryRefusals(t *testing.T) {
	raw := fakeImage("paperplane")
	f, err := os.CreateTemp(t.TempDir(), "paper")
	must(t, err)
	defer f.Close()
	r, _ := published("paperplane")
	base := &baseImage{release: &r, f: f, size: int64(len(raw))}
	put := func() { _, err = f.WriteAt(raw, 0); must(t, err) }
	put()
	p := &Plan{Moves: []Move{{Kind: "games", To: "Roms/gba/Game.gba", size: 8, open: func() io.Reader { return zeros{} }}}}
	if _, err := paperLayout(base, p, paperGames*sector+16*mib); !errors.Is(err, errFull) {
		t.Fatal(err)
	}
	mbrEntry(raw, 3, 0xda, paperGames, 1)
	put()
	if _, err := paperLayout(base, p, paperGames*sector+64*mib); err == nil {
		t.Fatal("reused an unfinished partition")
	}
	clear(raw[478:494])
	mbrEntry(raw, 4, 0x83, 7168, paperGames)
	put()
	if _, err := paperLayout(base, p, paperGames*sector+64*mib); err == nil {
		t.Fatal("overlapped system partition")
	}
}
