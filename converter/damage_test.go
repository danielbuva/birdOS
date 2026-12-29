// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"maps"
	"math/rand"
	"strings"
	"testing"
)

// What a bad card or a cut write leaves of a file: the same every time.
func spoil(good string, count int) []string {
	rng := rand.New(rand.NewSource(147))
	n := len(good)
	out := []string{"", strings.Repeat("\x00", n), strings.Repeat("\xff", n), good[:n/2], good[:n-1], good + good,
		good[:n/2] + strings.Repeat("\x00", n-n/2), strings.ReplaceAll(good, "\n", "\r\n"), "\ufeff" + good,
		strings.Repeat("[", 1<<17), strings.Repeat(`{"items":`, 1<<16), strings.Repeat("<game>", 1<<16), "<gameList>" + strings.Repeat("<game>", 1<<16),
		strings.Repeat("/", 1<<12), strings.Repeat("\\\n", 1<<12), "/" + strings.Repeat("x", 5000), "null", `{"items":[null,1,{},{"path":1}]}`}
	for range count {
		at := rng.Intn(n)
		switch rng.Intn(5) {
		case 0:
			out = append(out, good[:at])
		case 1:
			out = append(out, good[:at]+string(rune(rng.Intn(256)))+good[at+1:])
		case 2:
			out = append(out, good[:at]+string([]byte{byte(rng.Intn(256))})+good[at:])
		case 3:
			out = append(out, good[:at]+good[min(n, at+rng.Intn(20)):])
		case 4:
			from := rng.Intn(n)
			out = append(out, good[:at]+good[from:min(n, from+60)]+good[at:])
		}
	}
	return out
}

// A list that goes on to the new card keeps what the old one held, or the old
// one is left alone. One that can't be understood is never added to.
func TestDamagedListKept(t *testing.T) {
	const es = "<gameList>\n<game id=\"1\"><path>./Old.gb</path><favorite>false</favorite><rating>2</rating></game>\n<folder><path>./x</path></folder></gameList>\n"
	const add = `<gameList><game><path>./Old.gb</path><favorite>true</favorite></game><game><path>./New.gb</path><image>./a.png</image></game></gameList>`
	for _, test := range []struct{ file, old, add string }{
		{"gamelist.xml", es, add},
		{"gamelist.xml", strings.Replace(es, "<favorite>false</favorite>", "<favorite/>", 1), add},
		{"content_favorites.lpl", `{"version":"1.5","items":[{"path":"/a/Old.gb","label":"Mine"}],"other":[1,"]"]}`, `{"items":[{"path":"/a/New.gb"}]}`},
		{"Favorites.txt", "/Roms/GB/Mine.gb\n/Roms/GB/Second.gb\n", "/Roms/GB/New.gb\n"},
	} {
		for i, old := range spoil(test.old, 4000) {
			got := combineList(test.file, []byte(old), []byte(test.add))
			if got == nil || old == "" {
				continue
			}
			if !strings.Contains(string(got), "New.gb") {
				t.Fatalf("%s %d: nothing added to %q", test.file, i, old)
			}
			switch test.file {
			case "Favorites.txt":
				if !bytes.HasPrefix(got, []byte(old)) {
					t.Fatalf("%d: lost a line of %q", i, old)
				}
			case "content_favorites.lpl":
				if !json.Valid(got) || strings.Contains(old, `"Mine"`) != strings.Contains(string(got), `"Mine"`) {
					t.Fatalf("%d: %q became %q", i, old, got)
				}
			case "gamelist.xml":
				for _, mine := range []string{"<rating>2</rating>", `id="1"`, "<folder>"} {
					if strings.Count(old, mine) != strings.Count(string(got), mine) {
						t.Fatalf("%d: %q became %q", i, old, got)
					}
				}
			}
			if again := combineList(test.file, got, []byte(test.add)); !bytes.Equal(again, got) {
				t.Fatalf("%s %d: a second copy changes %q", test.file, i, got)
			}
		}
	}
}

// One damaged list costs its own entries, never the games and saves.
func TestDamagedListRead(t *testing.T) {
	for _, source := range sortedKeys(examples) {
		e := examples[source]
		extra := map[string]string{e.list: exampleFiles(source)[e.list]}
		if source == "muos" {
			extra[e.save+".sum"] = exampleFiles(source)[e.save+".sum"]
		}
		for _, file := range sortedKeys(extra) {
			if file == "" {
				continue
			}
			files := exampleFiles(source)
			tests := spoil(extra[file], 12)
			for i, text := range tests {
				t.Run(fmt.Sprintf("%s-%d", source, i), func(t *testing.T) {
					files := maps.Clone(files)
					files[file] = text
					card := fatFixture(t, sampleTree(t, files), 64*mib)
					c, err := look(card, card.Size())
					must(t, err)
					target := "baseos"
					if source == target {
						target = "knulli"
					}
					p, err := destinations[target].planFiles(c, card, Answers{})
					must(t, err)
					out := plannedFiles(t, p)
					if out[examples[target].game] != "rom" || file == e.list && out[examples[target].save] != sampleSave {
						t.Fatalf("game or save missing. %v %v", sortedKeys(out), p.Kept)
					}
				})
			}
		}
	}
}
