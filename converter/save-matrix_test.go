//go:build save_matrix

// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

type matrixRow struct {
	Seed                           int
	Mode, ForwardCut, ReverseCut   int
	Image, Card, Checker, Manifest string
	Answers                        Answers
	Source, Target, TargetAfter    map[string]string
	ProgressPath                   string
	OnlyBackup                     []string
}

func matrixHave(t *testing.T, r io.ReaderAt, size int64, want map[string]string) {
	t.Helper()
	c, e := look(r, size)
	must(t, e)
	seen := map[string]bool{}
	for _, v := range c.Volumes {
		for i := range v.Files {
			f := &v.Files[i]
			k := fmt.Sprintf("%d:%s", v.Number, f.Path)
			expected, ok := want[k]
			if !ok {
				continue
			}
			h := sha256.New()
			n, e := io.Copy(h, f.open(r))
			must(t, e)
			if n != f.Size || hex.EncodeToString(h.Sum(nil)) != expected {
				t.Fatalf("save/state differs: %q", k)
			}
			seen[k] = true
		}
	}
	for k := range want {
		if !seen[k] {
			t.Fatalf("save/state missing: %q", k)
		}
	}
}

func matrixBackup(t *testing.T, p string, want map[string]string) {
	t.Helper()
	b, e := openBackup(p)
	must(t, e)
	defer b.Close()
	must(t, b.verify(nil, quiet("verify")))
	matrixHave(t, b, b.Size, want)
}

func matrixExternal(t *testing.T, m matrixRow, card, side string) {
	t.Helper()
	out, e := exec.Command("python3", "-B", m.Checker, "--verify", m.Manifest, card, side).CombinedOutput()
	if e != nil {
		t.Fatalf("independent %s read failed: %s", side, out)
	}
}

func matrixStopPhase(phase string) func(string) Progress {
	return func(s string) Progress {
		return func(i, n int64) error {
			if s == phase && i > 0 {
				return errCut
			}
			return nil
		}
	}
}

func TestSaveMatrix(t *testing.T) {
	path := os.Getenv("BIRD_MATRIX")
	if path == "" {
		t.Fatal("BIRD_MATRIX is required")
	}
	data, e := os.ReadFile(path)
	must(t, e)
	var m matrixRow
	must(t, json.Unmarshal(data, &m))
	m.Manifest = path
	dir := filepath.Dir(path)
	orig, e := openCardImage(m.Card, false)
	must(t, e)
	defer orig.Close()
	work := filepath.Join(dir, "working.img")
	out, e := exec.Command("cp", "--sparse=always", m.Card, work).CombinedOutput()
	if e != nil {
		t.Fatal(string(out))
	}
	card, e := openCardImage(work, true)
	must(t, e)
	defer card.Close()
	matrixHave(t, orig, orig.Size(), m.Source)
	matrixExternal(t, m, m.Card, "source")
	j := Job{Card: work, Image: m.Image, Backup: filepath.Join(dir, "old.birdbackup"), Answers: m.Answers}
	if m.Mode < 0 || m.Mode > 5 || m.ForwardCut < 1 || m.ForwardCut > 16 || m.ReverseCut < 1 || m.ReverseCut > 20 {
		t.Fatal("matrix requires explicit bounded mode and cut counters")
	}
	cut := &cutCard{Card: card, left: m.ForwardCut}
	mode := m.Mode
	var p *Plan
	switch mode {
	case 0:
		p, e = j.runOn(card, quiet)
		must(t, e)
	case 1:
		p, e = j.runOn(card, matrixStopPhase("backup"))
	case 2:
		p, e = j.runOn(card, matrixStopPhase("verify"))
	case 3, 5:
		p, e = j.runOn(cut, quiet)
	case 4:
		p, e = j.runOn(card, matrixStopPhase("check"))
	}
	if mode != 0 {
		if !errors.Is(e, errCut) {
			t.Fatalf("expected ordinary interruption: %v", e)
		}
		if mode <= 2 {
			equalUsed(t, orig, card)
		}
		if mode >= 2 {
			matrixBackup(t, j.Backup, m.Source)
		}
		if mode == 5 {
			must(t, goBackOn(card, j.Backup, "", loseBird, quiet))
			equalUsed(t, orig, card)
			matrixHave(t, card, card.Size(), m.Source)
			matrixExternal(t, m, work, "source")
		}
		p, e = j.runOn(card, quiet)
		must(t, e)
	}
	matrixBackup(t, j.Backup, m.Source)
	matrixHave(t, card, card.Size(), m.Target)
	matrixExternal(t, m, work, "target")
	for _, k := range m.OnlyBackup {
		found := false
		for _, v := range p.Kept {
			if v.Path == k {
				found = true
			}
		}
		if !found {
			t.Fatalf("backup-only save/state unreported: %q", k)
		}
		for _, v := range p.Moves {
			if v.From == k {
				t.Fatalf("backup-only save/state copied: %q", k)
			}
		}
	}
	newTarget := m.Target
	newSide := "target"
	if m.ProgressPath != "" {
		matrixExternal(t, m, work, "progress")
		newTarget = m.TargetAfter
		newSide = "new"
		matrixHave(t, card, card.Size(), newTarget)
	}
	keep := filepath.Join(dir, "bird.birdbackup")
	e = goBackOn(&cutCard{Card: card, left: m.ReverseCut}, j.Backup, keep, loseNothing, quiet)
	if !errors.Is(e, errCut) {
		t.Fatalf("expected rollback interruption: %v", e)
	}
	matrixBackup(t, keep, newTarget)
	must(t, goBackOn(card, j.Backup, keep, loseNothing, quiet))
	equalUsed(t, orig, card)
	matrixHave(t, card, card.Size(), m.Source)
	matrixExternal(t, m, work, "source")
	must(t, goBackOn(card, keep, "", loseAny, quiet))
	matrixHave(t, card, card.Size(), newTarget)
	matrixExternal(t, m, work, newSide)
	must(t, goBackOn(card, j.Backup, "", loseBird, quiet))
	equalUsed(t, orig, card)
	matrixHave(t, card, card.Size(), m.Source)
	matrixExternal(t, m, work, "source")
}
