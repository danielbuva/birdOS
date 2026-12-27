// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"fmt"
	"hash/crc32"
	"io"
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
						p, err = planFiles(c, card, target, answers)
					}
					must(t, err)
					out := plannedFiles(t, p)
					if out[e.game] != "rom" || out[e.save] != sampleSave {
						t.Errorf("game or save missing. %v %v", sortedKeys(out), p.Kept)
					}
					if target != "birdos" && out[e.art] != "picture" {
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
		p, err := planFiles(c, card, "paperplane", Answers{})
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
	p, err := planFiles(c, card, "rocknix", Answers{Cores: map[string]bool{"GB": true}})
	must(t, err)
	if p.Counts["states"] != 0 || len(p.States) != 1 {
		t.Fatal(p)
	}
	expectKept(t, p, "Other.state", "single game")
}
