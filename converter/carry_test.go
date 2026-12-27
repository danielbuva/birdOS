// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"errors"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"
)

func sourceFixture(t *testing.T, from string) string {
	t.Helper()
	card := fatFixture(t, sampleTree(t, exampleFiles(from)), 64*mib)
	name := filepath.Join(t.TempDir(), from+".birdbackup")
	b, err := snapshot(card, name, quiet)
	must(t, err)
	must(t, b.Close())
	return name
}

// Stand in for setup on the handheld. Use a different loader, layout and
// directory, keeping the very same card file throughout the round trip.
func simulateSetup(t *testing.T, card, setup imageCard) {
	t.Helper()
	if card.Size() != setup.Size() {
		t.Fatal("wrong size for first start")
	}
	c, err := look(setup, setup.Size())
	must(t, err)
	for _, span := range c.Used {
		_, err := io.CopyN(io.NewOffsetWriter(card, span.Off), io.NewSectionReader(setup, span.Off, span.Len), span.Len)
		must(t, err)
	}
	must(t, card.Sync())
}

func TestStagedRoundTrip(t *testing.T) {
	for _, target := range []string{"muos", "knulli", "rocknix-ddr3", "rocknix-ddr4", "baseos", "stock"} {
		t.Run(target, func(t *testing.T) {
			useTempRecords(t)
			dir, data := t.TempDir(), dataSystem(target)
			var setup imageCard
			if data == "baseos" {
				setup = baseFixture(t, true)
			} else {
				setup = afterStart(t, data, "exFAT", nil)
			}
			card := fatFixture(t, sampleTree(t, exampleFiles("birdos")), setup.Size())
			r, err := published(target)
			must(t, err)
			j := Job{Target: target, Card: card.Name(), Backup: filepath.Join(dir, "old.birdbackup")}
			if target == "stock" {
				j.Image, j.NoChecksum = filepath.Join(dir, r.File), true
				must(t, os.WriteFile(j.Image, fakeImage(target), 0600))
			} else {
				j.Image, _ = standIn(t, r, fakeImage(target))
			}
			plan, err := j.run(quiet)
			must(t, err)
			expectKept(t, plan, examples["birdos"].save, "published image")
			bring := carryJob(t, card, j.Backup, data)
			if _, err := bring.preview(); err == nil {
				t.Fatal("offered a transfer before first start")
			}
			simulateSetup(t, card, setup)
			if target == "baseos" {
				frontend := Job{Target: "nextui", Card: card.Name(), Image: bundleFixture(t, ""), Backup: filepath.Join(dir, "base.birdbackup")}
				_, err := frontend.run(quiet)
				must(t, err)
				files := map[string]string{"baseos.conf": "settings", "MinUI.zip": "unpacking", ".system/frontend": "started", "Roms/readme": "empty", "Saves/readme": "empty"}
				simulateSetup(t, card, baseFixtureWith(t, true, files))
				if _, err = bring.preview(); err == nil || !strings.Contains(err.Error(), "NextUI") {
					t.Fatal("offered a transfer during NextUI setup")
				}
				blocked := &cutCard{Card: card}
				if _, err = bring.runOn(blocked, quiet); err == nil || blocked.made != 0 {
					t.Fatal("wrote during NextUI setup", err)
				}
				delete(files, "MinUI.zip")
				simulateSetup(t, card, baseFixtureWith(t, true, files))
			}
			choices := suggestions(card)
			if !slices.ContainsFunc(otherRecords(choices), func(a About) bool { return a.Path == j.Backup && !a.Own }) {
				t.Fatal("the original backup was not listed after setup changed the loader")
			}
			cutTransfer(t, bring, card)
			_, err = bring.run(quiet)
			must(t, err)
			c, err := look(card, card.Size())
			must(t, err)
			v, err := initialized(c, data)
			must(t, err)
			got := filesAt(t, card, v)
			if got[examples[data].game] != "rom" || got[examples[data].save] != sampleSave {
				t.Fatal("missing game or progress after setup")
			}
			keep := filepath.Join(dir, "current.birdbackup")
			must(t, goBackOn(card, j.Backup, keep, loseNothing, quiet))
			old, err := openBackup(j.Backup)
			must(t, err)
			defer old.Close()
			must(t, old.verify(card, quiet("compare")))
		})
	}
}

func afterStart(t *testing.T, target, kind string, extra map[string]string) imageCard {
	t.Helper()
	files := map[string]string{examples[target].marker: "after first start", "manual.txt": "still here"}
	for name, text := range extra {
		files[name] = text
	}
	tree := sampleTree(t, files)
	roms, _, _ := strings.Cut(examples[target].game, "/")
	for _, name := range []string{roms, strings.Split(examples[target].save, "/")[0], "lists"} {
		must(t, tree.put(name, time.Time{}, 0, nil))
	}
	return partitioned(t, tree, kind, "GAMES")
}

func carryJob(t *testing.T, card imageCard, from, target string) Job {
	return Job{Card: card.Name(), Source: from, Target: target, Backup: filepath.Join(t.TempDir(), "initialized.birdbackup"), Answers: Answers{Builds: map[string]bool{"GB": true}}}
}

// Every pair gets a torn body write. A second call opens the backup
// named by the mark, even if the card no longer has a partition table.
func cutTransfer(t *testing.T, j Job, card imageCard) {
	t.Helper()
	if _, err := j.runOn(&cutCard{Card: card, left: 1}, quiet); !errors.Is(err, errCut) {
		t.Fatal("did not cut the transfer", err)
	}
	id, half := whose(card, card.Size())
	if !half || recorded(id).Path != j.Backup {
		t.Fatal("missing mark or backup record")
	}
	pre, err := j.preview()
	must(t, err)
	if !pre.Resume || pre.Counts["saves"] != 1 {
		t.Fatal("could not restart with the saved files", pre)
	}
}

func TestCarryAfterStart(t *testing.T) {
	useTempRecords(t)
	for _, from := range sortedKeys(examples) {
		old := sourceFixture(t, from)
		for _, target := range []string{"muos", "knulli", "rocknix", "baseos", "stock"} {
			if target == from {
				continue
			}
			t.Run(from+"-to-"+target, func(t *testing.T) {
				kind := "FAT32"
				if target == "muos" || target == "knulli" {
					kind = "exFAT"
				}
				card := afterStart(t, target, kind, nil)
				j := carryJob(t, card, old, target)
				pre, err := j.preview()
				must(t, err)
				if pre.Target != target || pre.Counts["saves"] != 1 || pre.Resume || pre.Used >= card.Size() {
					t.Fatal(pre)
				}
				if _, err = os.Stat(j.Backup); !os.IsNotExist(err) {
					t.Fatal("preview wrote a backup")
				}
				cutTransfer(t, j, card)
				if from == "birdos" && target == "stock" {
					if err = command([]string{"carry", "-to", target, "-same-build", "GB", j.Card, old, j.Backup}); err != nil {
						t.Fatal(err)
					}
				} else {
					p, err := j.run(quiet)
					must(t, err)
					report, err := os.ReadFile(p.Report)
					must(t, err)
					if !strings.Contains(string(report), pre.Original) || !strings.Contains(string(report), "Unrecognised.txt") {
						t.Fatal(string(report))
					}
				}
				if _, half := whose(card, card.Size()); half {
					t.Fatal("still half")
				}
				c, err := look(card, card.Size())
				must(t, err)
				v, err := initialized(c, target)
				must(t, err)
				got := filesAt(t, card, v)
				e := examples[target]
				if got[e.game] != "rom" || got[e.save] != sampleSave || got[e.art] != "picture" || got["manual.txt"] != "still here" || got[e.marker] != "after first start" {
					t.Fatal("missing file", sortedKeys(got))
				}
				if e.state != "" && target != "muos" && examples[from].state != "" && got[e.state] != "state" {
					t.Fatal("missing state", sortedKeys(got))
				}
				if from != "paperplane" {
					list := e.list
					if target == "muos" {
						list = "MUOS/info/collection/One & Two-F7D139BD.cfg"
					}
					if !strings.Contains(got[list], "One ") {
						t.Error("missing favorite", sortedKeys(got))
					}
				}
				if from == "birdos" {
					checkVolume(t, card, v)
				}
			})
		}
	}
}

func TestCarryRecovery(t *testing.T) {
	useTempRecords(t)
	from, wrong := sourceFixture(t, "birdos"), sourceFixture(t, "knulli")
	for _, target := range []string{"muos", "knulli", "rocknix", "baseos", "stock"} {
		t.Run(target, func(t *testing.T) {
			card := afterStart(t, target, "FAT32", nil)
			j := carryJob(t, card, from, target)
			cut := &cutCard{Card: card, left: 2}
			if _, err := j.runOn(cut, quiet); !errors.Is(err, errCut) {
				t.Fatal(err)
			}
			id, half := whose(card, card.Size())
			rec := recorded(id)
			if !half || rec.Path != j.Backup || rec.Source != from || rec.Target != target || rec.SourceID == "" {
				t.Fatal(rec)
			}
			bad := j
			bad.Source = wrong
			if _, err := bad.runOn(cut, quiet); !errors.Is(err, errOtherBackup) {
				t.Fatal("wrong source", err)
			}
			bad = j
			bad.Backup = wrong
			if _, err := bad.runOn(cut, quiet); !errors.Is(err, errOtherBackup) {
				t.Fatal("wrong rollback", err)
			}
			if err := goBackOn(cut, wrong, "", loseAny, quiet); !errors.Is(err, errOtherBackup) {
				t.Fatal(err)
			}
			pre, err := j.preview()
			must(t, err)
			if !pre.Resume || rec.SourceID != pre.Original {
				t.Fatal(pre)
			}
			j.Answers.Builds = nil
			if _, err := j.run(quiet); err != nil {
				t.Fatal(err)
			}
			c, err := look(card, card.Size())
			must(t, err)
			got := filesAt(t, card, c.Volumes[0])
			if got[examples[target].save] != sampleSave || got[examples[target].state] != "" {
				t.Fatal("bad retry")
			}
			must(t, goBackOn(card, j.Backup, "", loseAny, quiet))
			b, err := openBackup(j.Backup)
			must(t, err)
			defer b.Close()
			must(t, b.verify(card, quiet("check")))
		})
	}
}

func TestCarryGuards(t *testing.T) {
	useTempRecords(t)
	old := sourceFixture(t, "birdos")
	for _, target := range []string{"muos", "knulli", "rocknix", "baseos", "stock"} {
		e := examples[target]
		card := afterStart(t, target, "FAT32", map[string]string{e.game: "rom", e.save: "played here"})
		j := carryJob(t, card, old, target)
		p, err := j.run(quiet)
		must(t, err)
		expectKept(t, p, ".srm", "Two different saves")
		c, err := look(card, card.Size())
		must(t, err)
		files := filesAt(t, card, c.Volumes[0])
		if files[e.save] != "played here" || files[e.save+".sum"] != "" || p.Counts["saves"] != 0 {
			t.Fatal("overwrote destination progress")
		}
		blocked := &cutCard{Card: card}
		j.Target = "paperplane"
		if _, err = j.runOn(blocked, quiet); err == nil || blocked.made > 0 {
			t.Fatal("wrong system", err)
		}
		j.Target = target
		j.Unsaved = true
		if _, err = j.runOn(blocked, quiet); err == nil || blocked.made > 0 {
			t.Fatal("no snapshot", err)
		}
	}
	card := afterStart(t, "knulli", "FAT32", map[string]string{examples["knulli"].game: "a different game"})
	j := carryJob(t, card, old, "knulli")
	blocked := &cutCard{Card: card}
	if _, err := j.runOn(blocked, quiet); err == nil || blocked.made > 0 {
		t.Fatal("save placed with different game", err)
	}
	src, err := openBackup(old)
	must(t, err)
	at := src.rows[0].at
	must(t, src.Close())
	f, err := os.OpenFile(old, os.O_WRONLY, 0600)
	must(t, err)
	_, err = f.WriteAt([]byte("xx"), at)
	must(t, err)
	must(t, f.Close())
	if _, err := j.runOn(blocked, quiet); !errors.Is(err, errDamaged) || blocked.made > 0 {
		t.Fatal("damaged source", err)
	}
}

func TestFullDataPartition(t *testing.T) {
	useTempRecords(t)
	for _, from := range sortedKeys(examples) {
		old := sourceFixture(t, from)
		for _, target := range []string{"muos", "knulli", "rocknix", "baseos", "stock"} {
			if from == target {
				continue
			}
			t.Run(from+"-to-"+target, func(t *testing.T) {
				e := examples[target]
				tree := sampleTree(t, map[string]string{e.marker: "initialized"})
				dir, _, _ := strings.Cut(e.game, "/")
				for _, name := range []string{dir, "Saves"} {
					must(t, tree.put(name, time.Time{}, 0, nil))
				}
				size := int64(5 * mib)
				v, err := tree.layout(mib/sector, size/sector, "TEST", 123)
				must(t, err)
				// The real table takes one more cluster than the empty one.
				free := (v.count - v.used - 1) * newCluster
				m := testMove("large.bin", strings.Repeat("x", int(free)))
				must(t, tree.put(m.To, m.time, m.size, m.open))
				card := partitionedSize(t, tree, "exFAT", "TEST", size)
				j := carryJob(t, card, old, target)
				if _, err = j.preview(); !errors.Is(err, errFull) {
					t.Fatal(err)
				}
				blocked := &cutCard{Card: card}
				if _, err = j.runOn(blocked, quiet); !errors.Is(err, errFull) || blocked.made > 0 {
					t.Fatal("wrote to full card", err)
				}
			})
		}
	}
}

func TestConfiguredEmulators(t *testing.T) {
	useTempRecords(t)
	files := map[string]string{}
	mgba, gpsp := strings.Repeat("m", 8192), strings.Repeat("g", 8192)
	for _, name := range []string{"Default", "Override", "Automatic"} {
		files["ROMS/GBA/"+name+".gba"] = "rom"
		files["MUOS/save/file/mGBA/"+name+".srm"] = mgba
		files["MUOS/save/file/gpSP/"+name+".srm"] = gpsp
		files["MUOS/save/state/mGBA/"+name+".state1"] = "mGBA state"
	}
	card := fatFixture(t, sampleTree(t, files), 64*mib)
	src := filepath.Join(t.TempDir(), "old.birdbackup")
	b, err := snapshot(card, src, quiet)
	must(t, err)
	must(t, b.Close())
	for _, target := range []string{"knulli", "rocknix"} {
		t.Run(target, func(t *testing.T) {
			setup := `gba.core=mgba
gba["Override.gba"].core=gpsp
gba["Automatic.gba"].core=auto
`
			dest := afterStart(t, target, "FAT32", map[string]string{examples[target].marker: setup})
			j := carryJob(t, dest, src, target)
			j.Answers.Builds = map[string]bool{"GBA": true}
			p, err := j.run(quiet)
			must(t, err)
			c, err := look(dest, dest.Size())
			must(t, err)
			got := filesAt(t, dest, c.Volumes[0])
			saves, states := "saves/gba/", "saves/gba/"
			if target == "rocknix" {
				saves, states = "roms/gba/", "roms/savestates/gba/"
			}
			if got[saves+"Default.srm"] != mgba || got[saves+"Override.srm"] != gpsp || got[saves+"Automatic.srm"] != "" || p.Counts["saves"] != 2 {
				t.Fatal("ignored configured emulator", sortedKeys(got), p.Kept)
			}
			if got[states+"Default.state1"] != "mGBA state" || got[states+"Override.state1"] != "" {
				t.Fatal("mismatched state", sortedKeys(got))
			}
			expectKept(t, p, "gpSP/Default.srm", "Two different saves")
			expectKept(t, p, "mGBA/Override.srm", "Two different saves")
			expectKept(t, p, "Override.state1", "same emulator")
			expectKept(t, p, "Automatic.srm", "Two different saves")
			if len(destinations[target].config) != 0 {
				t.Fatal("leaked settings across cards")
			}
		})
	}
}
