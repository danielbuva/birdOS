// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"encoding/json"
	"net/http/httptest"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"
)

type windowState struct {
	Busy, Touched, Open bool
	Failed, Job         string
	Result              json.RawMessage
}

// person does over the window's own calls what a person does with clicks.
type person struct {
	*testing.T
	s *server
}

func (p person) ask(what string, body, out any) string {
	p.Helper()
	b, _ := json.Marshal(body)
	r := httptest.NewRequest("POST", "/"+what, bytes.NewReader(b))
	r.Host = p.s.host
	r.Header.Set("X-Secret", p.s.secret)
	w := httptest.NewRecorder()
	p.s.handler().ServeHTTP(w, r)
	var bad struct{ Error string }
	json.Unmarshal(w.Body.Bytes(), &bad)
	if out != nil && bad.Error == "" {
		must(p.T, json.Unmarshal(w.Body.Bytes(), out))
	}
	return bad.Error
}

// wait lets the job end. It presses Stop once the job is at the stage.
func (p person) wait(stop string) (e windowState) {
	p.Helper()
	for {
		p.s.mu.Lock()
		if stop != "" && p.s.stage == stop {
			p.s.stop = true
		}
		p.s.mu.Unlock()
		if p.ask("state", nil, &e); !e.Busy {
			return
		}
		time.Sleep(100 * time.Microsecond)
	}
}

func (p person) look(card string) (seen Seen) {
	p.Helper()
	if bad := p.ask("open", map[string]string{"card": card}, nil); bad != "" {
		p.Fatal(bad)
	}
	e := p.wait("")
	if e.Failed != "" {
		p.Fatal(e.Failed)
	}
	must(p.T, json.Unmarshal(e.Result, &seen))
	return
}

func TestPerson(t *testing.T) {
	cards, image := fixtures(t)
	at := slices.IndexFunc(cards, func(c string) bool { return strings.HasPrefix(filepath.Base(c), "muos") })
	if at < 0 {
		t.Skip("no muOS card")
	}
	for _, name := range []string{"HOME", "USERPROFILE", "XDG_CACHE_HOME", "LocalAppData"} {
		t.Setenv(name, t.TempDir())
	}
	must(t, os.MkdirAll(home(), 0o755))
	c := copyOf(t, cards[at])
	card := c.Name()
	c.Close()
	p := person{t, &server{secret: "s", host: "127.0.0.1:1"}}

	// Stopped before the writing, the card is the old one.
	seen := p.look(card)
	first := map[string]any{"image": image, "backup": seen.Suggest}
	p.ask("convert", first, nil)
	if e := p.wait("verify"); e.Failed != "stopped" || e.Touched || !strings.Contains(string(e.Result), "birdbackup") {
		t.Fatalf("stopped before writing: %+v %s", e, e.Result)
	}
	p.ask("leave", nil, nil)
	if seen = p.look(card); seen.System != "muos" || seen.Half {
		t.Fatalf("a stopped card: %+v", seen)
	}

	muos := seen.Suggest
	p.ask("convert", map[string]any{"image": image, "backup": muos}, nil)
	if e := p.wait(""); e.Failed != "" || e.Job != "convert" || e.Open {
		t.Fatalf("convert: %+v", e)
	}
	seen = p.look(card)
	if seen.System != "birdos" || len(seen.Backups) != 1 || seen.Backups[0].Path != muos || !seen.Backups[0].Own {
		t.Fatalf("a birdOS card: %+v", seen)
	}

	// Going back is cut: the card names both files, and knows where the
	// one it needs was when it can't be found.
	p.ask("back", map[string]any{"backup": muos, "keep": true}, nil)
	if e := p.wait("write"); !e.Touched || e.Failed != "stopped" {
		t.Fatalf("stopped while writing: %+v", e)
	}
	seen = p.look(card)
	if !seen.Half || len(seen.Backups) != 1 || seen.Backups[0].Path != muos || seen.Saved == nil || seen.Saved.Was != "birdos" {
		t.Fatalf("a half-done card: %+v", seen)
	}
	bird := seen.Saved.Path
	must(t, os.Rename(muos, muos+".away"))
	if seen = p.look(card); len(seen.Backups) != 0 || seen.Missing != muos {
		t.Fatalf("a missing backup: %+v", seen)
	}
	must(t, os.Rename(muos+".away", muos))
	p.look(card)
	p.ask("back", map[string]any{"backup": muos}, nil)
	if e := p.wait(""); e.Failed != "" || !strings.Contains(string(e.Result), filepath.Base(bird)) {
		t.Fatalf("back: %+v %s", e, e.Result)
	}

	// birdOS again from its file: what was on muOS since then is offered too.
	p.look(card)
	p.ask("back", map[string]any{"backup": bird, "keep": true}, nil)
	if e := p.wait(""); e.Failed != "" {
		t.Fatal(e.Failed)
	}
	seen = p.look(card)
	if len(seen.Backups) != 2 || seen.Backups[1].Was != "muos" || seen.Backups[1].Own || seen.Backups[1].When < seen.Backups[0].When {
		t.Fatalf("two old cards: %+v", seen.Backups)
	}
	p.ask("leave", nil, nil)
}

func TestTables(t *testing.T) {
	n := 0
	table("a\tb\r\n#c\td\r\ne\tf", 2, func(f []string) {
		if n++; strings.Contains(f[1], "\r") {
			t.Error("a line end of Windows stays in a table")
		}
	})
	if n != 2 {
		t.Error("lines of a table", n)
	}
	if out := leftOut("bird-choices 1\n-scummvm\nkoreader\n"); !out["scummvm"] || len(out) != 1 {
		t.Error("choices", out)
	}
	drawn, _ := filepath.Glob("art/*.svg")
	for _, f := range drawn {
		a, _ := os.ReadFile(f)
		b, err := os.ReadFile("../brand/svg/quail-" + filepath.Base(f))
		if err == nil && !bytes.Equal(a, b) {
			t.Errorf("%s is not the one in brand/svg", f)
		}
	}
}

// What people paste into the field for a path: as Finder, Terminal and a browser give it.
func TestTyped(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("HOME", dir)
	t.Setenv("USERPROFILE", dir)
	at := filepath.Join(dir, "bird OS 26.img")
	must(t, os.WriteFile(at, []byte("x"), 0o644))
	must(t, os.WriteFile(filepath.Join(dir, "notes.txt"), nil, 0o644))
	ways := []string{at, " " + at + "\n", `"` + at + `"`, "'" + at + "'", "~/bird OS 26.img", "bird OS 26.img"}
	if filepath.Separator == '/' {
		ways = append(ways, strings.ReplaceAll(at, " ", `\ `), "file://"+strings.ReplaceAll(at, " ", "%20"))
	}
	p := person{t, &server{secret: "s", host: "127.0.0.1:1"}}
	for _, way := range ways {
		var out struct{ Folder, Chosen string }
		if bad := p.ask("browse", map[string]any{"folder": way, "kind": "image", "typed": true}, &out); bad != "" || out.Chosen != at || out.Folder != dir {
			t.Errorf("%q: %+v %s", way, out, bad)
		}
	}
	for _, way := range []string{filepath.Join(dir, "none.img"), filepath.Join(dir, "notes.txt")} {
		if p.ask("browse", map[string]any{"folder": way, "kind": "image", "typed": true}, nil) == "" {
			t.Errorf("%q is taken", way)
		}
	}
}

// The page may say that a card is ejected only when the system did it.
func TestEjected(t *testing.T) {
	for _, wrote := range []bool{false, true} {
		for _, works := range []bool{false, true} {
			card := &deviceCard{wrote: wrote, close: func(w bool) (bool, error) { return w && works, nil }}
			p := person{t, &server{secret: "s", host: "127.0.0.1:1", card: card}}
			p.s.release()
			var out struct{ Ejected bool }
			if p.ask("state", nil, &out); out.Ejected != (wrote && works) {
				t.Errorf("wrote %v, ejecting works %v: the page hears %v", wrote, works, out.Ejected)
			}
		}
	}
}
