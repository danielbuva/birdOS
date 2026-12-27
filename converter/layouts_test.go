// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"errors"
	"fmt"
	"hash/crc32"
	"io"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"
)

const sampleTitle = "One & Two"

var sampleSave = strings.Repeat("x", 8192)

// Independent examples of each known 1-card layout. A portable GB save
// should survive all pairs. A state is never implied by that evidence.
type example struct {
	game, save, art, state, list string
	marker                       string
}

var examples = map[string]example{
	"birdos":     {"ROMS/GB/One & Two.gb", "Saves/gambatte_p2/GB/One & Two.gb/One & Two.srm", "ROMS/GB/images/One & Two.png", "States/gambatte_p2_s1/GB/One & Two.gb/One & Two.state1", "Bird/state/favorites.txt", "Bird/layout"},
	"paperplane": {"Roms/gb/One & Two.gb", "Saves/gb/One & Two.srm", "Roms/gb/boxart/One & Two.png", "States/gb/One & Two.state1", "", "PaperPlane/logs/start.txt"},
	"muos":       {"ROMS/GB/One & Two.gb", "MUOS/pickles/sram/gambatte/GB/One & Two.srm", "MUOS/info/catalogue/Nintendo Game Boy/box/One & Two.png", "MUOS/save/state/Gambatte/One & Two.state1", "MUOS/info/collection/One & Two-22222222.cfg", "MUOS/info/config.ini"},
	"knulli":     {"roms/gb/One & Two.gb", "saves/gb/One & Two.srm", "roms/gb/images/One & Two-image.png", "saves/gb/One & Two.state1", "roms/gb/gamelist.xml", "system/knulli.conf"},
	"rocknix":    {"roms/gb/One & Two.gb", "roms/gb/One & Two.srm", "roms/gb/images/One & Two-image.png", "roms/savestates/gb/One & Two.state1", "roms/gb/gamelist.xml", ".config/system/configs/system.cfg"},
	"baseos":     {"Roms/Game Boy (GB)/One & Two.gb", "Saves/GB/One & Two.gb.sav", "Roms/Game Boy (GB)/.media/One & Two.png", "", "Collections/Favorites.txt", ".system/frontend"},
	"stock":      {"Roms/GB/One & Two.gb", "saves_RA/Roms/GB/One & Two.srm", "Roms/GB/Imgs/One & Two.png", "states_RA/Roms/GB/One & Two.state1", "lists/content_favorites.lpl", "anbernic/boot"},
}

func exampleFiles(system string) map[string]string {
	e := examples[system]
	files := map[string]string{e.game: "rom", e.save: sampleSave, e.art: "picture", e.marker: "version", "Unrecognised.txt": "note"}
	if e.state != "" {
		files[e.state] = "state"
	}
	switch system {
	case "birdos":
		files[e.list] = "/storage/roms/GB/One & Two.gb\n"
	case "muos":
		files[e.list] = "/mnt/union/ROMS/GB/One & Two.gb\nGB\nOne & Two"
		files[e.save+".sum"] = fmt.Sprintf("%08X 8192 0 0 0\n", crc32.ChecksumIEEE([]byte(sampleSave)))
	case "knulli", "rocknix":
		files[e.list] = "<gameList><game><path>./One &amp; Two.gb</path><favorite>true</favorite></game></gameList>"
	case "baseos":
		files[e.list] = "/Roms/Game Boy (GB)/One & Two.gb\n"
	case "stock":
		files[e.list] = `{"items":[{"path":"/mnt/mmc/Roms/GB/One & Two.gb"}]}`
	}
	return files
}

func plannedFiles(t *testing.T, p *Plan) map[string]string {
	t.Helper()
	out := map[string]string{}
	for _, m := range p.Moves {
		b, err := io.ReadAll(m.open())
		must(t, err)
		if _, ok := out[m.To]; ok || int64(len(b)) != m.size {
			t.Fatal("overlap or bad length", m.To)
		}
		out[m.To] = string(b)
	}
	return out
}

func TestLayoutPairs(t *testing.T) {
	for _, source := range sortedKeys(examples) {
		t.Run(source, func(t *testing.T) {
			card := fatFixture(t, sampleTree(t, exampleFiles(source)), 64*mib)
			c, err := look(card, card.Size())
			must(t, err)
			if dataSystem(detect(c)) != source {
				t.Fatalf("detected %q", detect(c))
			}
			for _, target := range sortedKeys(examples) {
				if source == target {
					continue
				}
				t.Run("to-"+target, func(t *testing.T) {
					e := examples[target]
					var p *Plan
					answers := Answers{Builds: map[string]bool{"GB": true}}
					if target == "birdos" {
						p, err = makePlan(c, card, &baseImage{cores: starts}, answers)
					} else {
						p, err = destinations[target].planFiles(c, card, answers)
					}
					must(t, err)
					out := plannedFiles(t, p)
					if out[e.game] != "rom" || out[e.save] != sampleSave {
						t.Errorf("game or save missing. %v %v", sortedKeys(out), p.Kept)
					}
					if out[artPath(source, target)] != "picture" {
						t.Errorf("box art missing. %v %v", sortedKeys(out), p.Kept)
					}
					if e.state != "" && target != "muos" && examples[source].state != "" && out[e.state] != "state" {
						t.Errorf("state missing. %v %v", sortedKeys(out), p.Kept)
					}
					expectKept(t, p, "Unrecognised.txt", "recognized")
					if source != "paperplane" {
						if target == "paperplane" {
							expectKept(t, p, " > ", "favorites")
						} else if target == "muos" {
							if !strings.Contains(out["MUOS/info/collection/One & Two-F7D139BD.cfg"], "/mnt/union/"+e.game) {
								t.Errorf("missing muOS favorite %v", sortedKeys(out))
							}
						} else if !strings.Contains(out[e.list], "One ") {
							t.Errorf("favorite missing %v %v", sortedKeys(out), p.Kept)
						}
					}
					if target == "muos" && out[e.save+".sum"] != exampleFiles("muos")[e.save+".sum"] {
						t.Error("missing new checksum")
					}
					if (target == "knulli" || target == "rocknix") && source != "paperplane" && (!strings.Contains(out[e.list], "One &amp; Two.gb") || !strings.Contains(out[e.list], "<favorite>true</favorite>")) {
						t.Error("bad gamelist", out[e.list])
					}
				})
			}
		})
	}
}

func TestFavoriteValues(t *testing.T) {
	files := exampleFiles("knulli")
	var games strings.Builder
	for _, value := range []string{"1", "TRUE", "false", "0", "unknown"} {
		files["roms/gb/"+value+".gb"] = "rom"
		fmt.Fprintf(&games, "<game><path>./%s.gb</path><favorite>%s</favorite></game>", value, value)
	}
	files[examples["knulli"].list] = "<gameList>" + games.String() + "</gameList>"
	card := fatFixture(t, sampleTree(t, files), 64*mib)
	c, err := look(card, card.Size())
	must(t, err)
	p, err := destinations["baseos"].planFiles(c, card, Answers{})
	must(t, err)
	if got := plannedFiles(t, p)[examples["baseos"].list]; got != "/Roms/Game Boy (GB)/1.gb\n/Roms/Game Boy (GB)/TRUE.gb\n" {
		t.Fatal("favorites", got)
	}
	expectKept(t, p, "gamelist.xml > ./unknown.gb", "Unrecognized favorite")
}

func TestPicklesChecksum(t *testing.T) {
	e := examples["muos"]
	for _, cause := range []string{"bad sum", "missing sum", "wrong parent"} {
		files := exampleFiles("muos")
		switch cause {
		case "bad sum":
			files[e.save+".sum"] = "00000000 8192 0 0 0"
		case "missing sum":
			delete(files, e.save+".sum")
		case "wrong parent":
			delete(files, e.game)
			files["ROMS/GB/Other/One & Two.gb"] = "rom"
		}
		card := fatFixture(t, sampleTree(t, files), 64*mib)
		c, err := look(card, card.Size())
		must(t, err)
		p, err := destinations["paperplane"].planFiles(c, card, Answers{})
		must(t, err)
		if p.Counts["saves"] != 0 {
			t.Fatal("accepted", cause)
		}
		expectKept(t, p, e.save, "")
	}
}

func TestStateNeedsBuild(t *testing.T) {
	tree := sampleTree(t, exampleFiles("knulli"))
	must(t, tree.put("saves/gb/Other.state1", time.Time{}, 5, func() io.Reader { return strings.NewReader("other") }))
	card := fatFixture(t, tree, 64*mib)
	c, err := look(card, card.Size())
	must(t, err)
	p, err := destinations["rocknix"].planFiles(c, card, Answers{Cores: map[string]bool{"GB": true}})
	must(t, err)
	if p.Counts["states"] != 0 || len(p.States) != 1 {
		t.Fatal(p)
	}
	expectKept(t, p, "Other.state", "single game")
}

// birdOS also looks for pictures in the original folders of these systems.
func artPath(from, target string) string {
	if target == "birdos" {
		switch from {
		case "paperplane":
			return "ROMS/GB/boxart/One & Two.png"
		case "knulli", "rocknix":
			return "ROMS/GB/images/One & Two-image.png"
		case "stock":
			return "ROMS/GB/Imgs/One & Two.png"
		}
	}
	return examples[target].art
}

// A minimal stand-in with a small boot partition, emulator route and data
// volume. This keeps the direction tests independent of external fixtures.
func birdFixture(t *testing.T) string {
	t.Helper()
	const length = 8 * mib
	boot := sampleTree(t, map[string]string{
		"bird-releases/v1/bird/core-routes.tsv": "bird-core-routes\t1\tfixture\nGB\tgambatte\t1\t2\t3\t4\n",
	})
	card := partitionedSize(t, boot, "FAT32", "BIRD", 36*mib)
	start := card.Size()
	card.size += length
	must(t, card.Truncate(card.size))
	first, err := readAt(card, 0, sector)
	must(t, err)
	mbrEntry(first, 2, 7, int(start/sector), length/sector)
	_, err = card.WriteAt(first, 0)
	must(t, err)
	tree := sampleTree(t, map[string]string{"Bird/layout": "fixture"})
	compactCaseTable(tree)
	v, err := tree.layout(start/sector, length/sector, "BIRD-DATA", 1234)
	must(t, err)
	d := dataLayout{v, start, newCluster}
	w := &writer{card: card, all: d.written(), progress: quiet("write")}
	must(t, d.write(w))
	must(t, w.flush())
	return card.Name()
}

func TestDirectTransfers(t *testing.T) {
	useTempRecords(t)
	r, err := published("paperplane")
	must(t, err)
	paper, _ := standIn(t, r, fakeImage(r.Target))
	bird := birdFixture(t)
	for _, from := range sortedKeys(examples) {
		for _, target := range []string{"birdos", "paperplane"} {
			if from == target {
				continue
			}
			t.Run(from+"-to-"+target, func(t *testing.T) {
				image, size := bird, int64(64*mib)
				if target == "paperplane" {
					image, size = paper, paperGames*sector+64*mib
				}
				j := Job{Target: target, Image: image, Backup: filepath.Join(t.TempDir(), "before.birdbackup"), Answers: Answers{Builds: map[string]bool{"GB": true}}}
				small := fatFixture(t, sampleTree(t, exampleFiles(from)), 36*mib)
				j.Card = small.Name()
				blocked := &cutCard{Card: small}
				if _, err := j.runOn(blocked, quiet); err == nil || !strings.Contains(err.Error(), "small") && !errors.Is(err, errFull) || blocked.made != 0 {
					t.Fatal("small card", err)
				}
				card := fatFixture(t, sampleTree(t, exampleFiles(from)), size)
				j.Card = card.Name()
				cutTransfer(t, j, card)
				p, err := j.runOn(card, quiet)
				must(t, err)
				if dataSystem(p.System) != from {
					t.Fatal("wrong source", p.System)
				}
				if _, half := whose(card, card.Size()); half {
					t.Fatal("still half written")
				}
				c, err := look(card, card.Size())
				must(t, err)
				if dataSystem(detect(c)) != target {
					t.Fatal("wrong result", detect(c))
				}
				e := examples[target]
				got := filesAt(t, card, c.Volumes[len(c.Volumes)-1])
				if got[e.game] != "rom" || got[e.save] != sampleSave || got[artPath(from, target)] != "picture" || examples[from].state != "" && got[e.state] != "state" {
					t.Fatal("missing files", sortedKeys(got), p.Kept)
				}
				if target == "paperplane" {
					expectKept(t, p, " > ", "favorites")
				} else if from != "paperplane" && !strings.Contains(got[e.list], sampleTitle) {
					t.Fatal("favorite", got[e.list])
				}
				must(t, goBackOn(card, j.Backup, "", loseAny, quiet))
				b, err := openBackup(j.Backup)
				must(t, err)
				defer b.Close()
				must(t, b.verify(card, quiet("compare")))
			})
		}
	}
}

func TestExactProgressOwner(t *testing.T) {
	e := examples["birdos"]
	for _, game := range []string{"ROMS/GB/Hacks/One & Two.gb", "ROMS/GB/One & Two.zip"} {
		files := exampleFiles("birdos")
		delete(files, e.game)
		files[game] = "unrelated"
		card := fatFixture(t, sampleTree(t, files), 64*mib)
		c, err := look(card, card.Size())
		must(t, err)
		p, err := destinations["paperplane"].planFiles(c, card, Answers{Builds: map[string]bool{"GB": true}})
		must(t, err)
		if p.Counts["saves"]+p.Counts["states"] != 0 {
			t.Fatal("attached progress to", game)
		}
		expectKept(t, p, e.save, "No game")
		expectKept(t, p, e.state, "No single game")
	}
}

func TestIdenticalGames(t *testing.T) {
	files := exampleFiles("knulli")
	files["roms/Game Boy (GB)/One & Two.gb"] = "rom"
	card := fatFixture(t, sampleTree(t, files), 64*mib)
	c, err := look(card, card.Size())
	must(t, err)
	p, err := destinations["muos"].planFiles(c, card, Answers{})
	must(t, err)
	if p.Counts["games"] != 1 || p.Counts["twice"] != 1 || p.Counts["saves"] != 1 || p.Counts["favorites"] != 1 {
		t.Fatal(p.Counts, p.Kept)
	}
	expectKept(t, p, "One & Two.gb", "Identical")
}

func TestBlockedLists(t *testing.T) {
	useTempRecords(t)
	old := sourceFixture(t, "birdos")
	for _, target := range []string{"knulli", "rocknix", "baseos", "stock"} {
		e := examples[target]
		card := afterStart(t, target, "FAT32", map[string]string{e.list: "unreadable list", e.save: "other progress"})
		j := carryJob(t, card, old, target)
		p, err := j.run(quiet)
		must(t, err)
		expectKept(t, p, sampleTitle+".gb", "already uses "+e.list)
		if !slices.ContainsFunc(p.Kept, func(k Kept) bool { return k.Kind == "save" && strings.Contains(k.Why, "Two different saves") }) {
			t.Fatal("save missing from warning", p.Kept)
		}
		c, err := look(card, card.Size())
		must(t, err)
		if filesAt(t, card, c.Volumes[0])[e.list] != "unreadable list" {
			t.Fatal("changed list")
		}
	}
}
