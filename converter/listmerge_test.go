// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"encoding/xml"
	"errors"
	"strings"
	"testing"
)

func TestCombineLists(t *testing.T) {
	const game = `<game><path>./One &amp; Two.gb</path><name>One &amp; Two</name><favorite>true</favorite><image>./images/One &amp; Two-image.png</image></game>`
	const incoming = "<gameList>" + game + "</gameList>"
	const old = `<game id="147"><path>./Old.gb</path><name>Old game</name><playcount>23</playcount><custom>mine</custom></game>`
	const mine = `<path>One &amp; Two.gb</path><name>Personal label</name><rating>2</rating>`
	for _, oldList := range []string{"<gameList/>", "<gameList>" + old + "</gameList>", "<gameList>" + old + "<game>" + mine + "</game></gameList>", "<gameList>" + old + "<game>" + mine + "<favorite>false</favorite></game></gameList>"} {
		b := combineList("gamelist.xml", []byte(oldList), []byte(incoming))
		if len(b) < len(oldList) || strings.Contains(oldList, old) && !bytes.Contains(b, []byte(old)) || strings.Contains(oldList, mine) && !bytes.Contains(b, []byte(mine)) {
			t.Fatal("lost metadata", oldList, string(b))
		}
		var got esList
		must(t, xml.Unmarshal(b, &got))
		last := got.Games[len(got.Games)-1]
		if !last.Favorite || last.Image != "./images/One & Two-image.png" || len(got.Games) > 2 {
			t.Fatal("wrong result", string(b))
		}
		if again := combineList("gamelist.xml", b, []byte(incoming)); !bytes.Equal(again, b) {
			t.Fatal("second copy", string(again))
		}
	}
	for _, s := range []string{"<gameList><game>", "<wrong/>", "<gameList/><gameList/>", "<gameList>" + old + old + "</gameList>", "<gameList><game/></gameList>"} {
		if b := combineList("gamelist.xml", []byte(s), []byte(incoming)); b != nil {
			t.Fatalf("accepted %s", s)
		}
	}
	for _, test := range []struct{ file, before, add, keep, check string }{
		{"custom-Hits.cfg", "/storage/roms/gb/Mine.gb\n", "/storage/roms/gb/Other.gb\n", "Mine.gb", "Other.gb"},
		{"Favorites.txt", "\ufeff/Roms/GB/Mine.gb\r\n", "/Roms/GB/Mine.gb\n/Roms/GB/Other.gb\n", "Mine.gb", "Other.gb"},
		{"Favorites.txt", "/Roms/GB/Mine.gb", "/Roms/GB/Other.gb\n", "Mine.gb\n", "Other.gb"},
		{"content_favorites.lpl", `{"items":[{"path":"Old.gb","label":"My Label"}],"other":[1]}`, `{"items":[{"path":"Old.gb"},{"path":"New.gb"}]}`, `{"path":"Old.gb","label":"My Label"}`, "New.gb"},
		{"content_favorites.lpl", `{"extra":"[[]]","items":[]}`, `{"items":[{"path":"New.gb"}]}`, `"extra":"[[]]"`, "New.gb"},
	} {
		got := combineList(test.file, []byte(test.before), []byte(test.add))
		if !bytes.Contains(got, []byte(test.keep)) || !bytes.Contains(got, []byte(test.check)) {
			t.Fatal(string(got))
		}
		if !bytes.Equal(combineList(test.file, got, []byte(test.add)), got) {
			t.Fatal("second copy", string(got))
		}
	}
}

func TestCarryLists(t *testing.T) {
	useTempRecords(t)
	old := sourceFixture(t, "birdos")
	for _, pair := range [][2]string{{"rocknix", "FAT32"}, {"knulli", "exFAT"}, {"knulli", "ext4"}, {"rocknix", "ext4"}, {"stock", "FAT32"}, {"baseos", "FAT32"}} {
		target, kind := pair[0], pair[1]
		t.Run(target+"-"+kind, func(t *testing.T) {
			e := examples[target]
			keep := "Old.gb"
			before := "<gameList><game><path>./Old.gb</path><custom>played</custom><playcount>79</playcount></game></gameList>"
			switch target {
			case "stock":
				before = `{"items":[{"path":"/mnt/mmc/Roms/GB/Old.gb","label":"Mine"}]}`
			case "baseos":
				before = "/Roms/Game Boy (GB)/Old.gb\n"
			default:
				// Make the existing list just fit one cluster.
				n := 512
				if kind == "exFAT" {
					n = newCluster
				}
				before += strings.Repeat(" ", n-len(before))
				keep = "<custom>played</custom><playcount>79</playcount>"
			}
			extra := map[string]string{e.list: before}
			var card imageCard
			if kind == "ext4" {
				card = extFixture(t, target, extra)
			} else {
				card = afterStart(t, target, kind, extra)
			}
			j := carryJob(t, card, old, target)
			p, err := j.preview()
			must(t, err)
			if len(p.Combined) != 1 || p.Combined[0] != e.list {
				t.Fatal("missing warning", p.Combined, p.Kept)
			}
			// Cut after writing content and metadata, before publication.
			_, err = j.runOn(card, func(phase string) Progress {
				return func(int64, int64) error {
					if phase == "check" {
						return errCut
					}
					return nil
				}
			})
			if !errors.Is(err, errCut) {
				t.Fatal(err)
			}
			if _, half := whose(card, card.Size()); !half {
				t.Fatal("cut lost mark")
			}
			_, err = j.run(quiet)
			must(t, err)
			c, err := look(card, card.Size())
			must(t, err)
			v, err := initialized(c, target)
			must(t, err)
			got := filesAt(t, card, v)[e.list]
			if !strings.Contains(got, keep) || !strings.Contains(got, "One ") {
				t.Fatal("missing entry", got)
			}
			checkVolume(t, card, v)
			j.Backup += ".second"
			again, err := j.preview()
			must(t, err)
			if len(again.Moves) != 0 || len(again.Combined) != 0 {
				t.Fatal("duplicate transfer", again.Moves)
			}
			must(t, goBackOn(card, strings.TrimSuffix(j.Backup, ".second"), "", loseAny, quiet))
			c, err = look(card, card.Size())
			must(t, err)
			if filesAt(t, card, c.Volumes[0])[e.list] != before {
				t.Fatal("lost original list")
			}
		})
	}
}
