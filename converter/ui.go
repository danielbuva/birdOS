// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"crypto/subtle"
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strings"
	"sync"
	"time"
)

//go:embed page.html
var page []byte

//go:embed art
var art embed.FS // the quail, as in brand/svg

// The window is a page in the person's own browser. The program answers only
// on this computer, only under its own address, and only with the secret that
// is in the link it opened.
type server struct {
	secret, host string

	mu        sync.Mutex
	stage     string
	done, all int64
	busy      bool
	failed    string
	result    any
	stop      bool
	target    string    // the destination survives a page reload during the write
	moving    string    // the copy a "place" job works from
	job       string    // "convert", "off", "on", "carry" or "back": kept with its result until the page moves on
	saves     bool      // the job makes a backup
	unsaved   bool      // the person let it go without one
	touched   bool      // the card is marked, now or by an earlier run
	gone      bool      // the card was ejected after the job
	told      bool      // the page has seen the result
	away      bool      // the person is choosing on the website
	asked     time.Time // when the page last said something

	// The card stays open from the look to the end: one question for the
	// password, and nothing else can use it in between.
	card  Card
	name  string // disk6-1f0c22ab, or the path of a card image
	seen  *studied
	offer *Offer
}

var errStopped = errors.New("stopped")

func (s *server) say(stage string) Progress {
	return func(done, all int64) error {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.stage, s.done, s.all = stage, done, all
		// Stopping is free until the card is being written. Then a second
		// run finishes it, or going back does.
		if s.stop {
			return errStopped
		}
		s.touched = s.touched || stage == "write"
		return nil
	}
}

func (s *server) start(job, stage string, work func() (any, error)) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.busy {
		return errors.New("still busy")
	}
	s.busy, s.stop, s.failed, s.result, s.stage, s.done, s.all = true, false, "", nil, stage, 0, 0
	s.target, s.gone = "", false
	s.job, s.saves, s.unsaved, s.told, s.touched = job, true, false, false, s.seen != nil && s.seen.half
	go func() {
		result, err := work()
		s.mu.Lock()
		defer s.mu.Unlock()
		s.busy, s.result = false, result
		if err != nil {
			s.failed = err.Error()
			if errors.Is(err, errStopped) {
				s.failed = errStopped.Error() // without the file it was at
			}
		}
	}()
	return nil
}

// release lets go of the card. After writing that also ejects it.
func (s *server) release() {
	s.mu.Lock()
	card := s.card
	s.card, s.seen, s.name = nil, nil, ""
	s.mu.Unlock()
	if card != nil {
		card.Close()
		s.mu.Lock()
		s.gone = ejected(card)
		s.mu.Unlock()
	}
}

// Seen is what the page shows about an open card.
type Seen struct {
	Other       []About `json:"other,omitempty"`
	Initialized string  `json:"initialized,omitempty"`
	Source      string  `json:"source,omitempty"` // original backup on an interrupted transfer
	Target      string  `json:"target,omitempty"` // on a retry
	Returning   bool    `json:"returning,omitempty"`
	Card        string  `json:"card"`
	Size        int64   `json:"size"`
	Copy        bool    `json:"copy"` // a file, not a card
	System      string  `json:"system"`
	Half        bool    `json:"half"`
	Backups     []About `json:"backups"` // files this card can go back with, the last one first
	Saved       *About  `json:"saved"`   // half done: what the card held before, saved by going back
	Missing     string  `json:"missing"` // half done: where the backup it needs was
	Rate        int64   `json:"rate"`    // bytes a second it was read with just now, 0 unknown
	Suggest     string  `json:"suggest"` // a new backup of it
	Blank       bool    `json:"blank"`   // nothing on it can be read
	Cut         bool    `json:"cut"`     // half done without a backup: it can only start again
	Birds       bool    `json:"birds"`   // it was made by this program
}

func (s *server) open(name string) (any, error) {
	s.release()
	var card Card
	if diskName.MatchString(name) {
		d, err := openDisk(name, true)
		if err != nil {
			return nil, err
		}
		card = d
	} else {
		c, err := openCardImage(name, true)
		if err != nil {
			return nil, err
		}
		card = c
	}
	seen, err := study(card)
	if err != nil {
		card.Close()
		return nil, err
	}
	_, real := card.(*deviceCard)
	out := &Seen{Card: name, Copy: !real, Size: card.Size(), Half: seen.half, Cut: seen.cut, Birds: seen.id != ""}
	if d, ok := card.(*deviceCard); ok {
		if name, err = d.code(); err != nil {
			card.Close()
			return nil, err
		}
	}
	if !seen.half {
		out.System = detect(seen.c)
		target := dataSystem(out.System)
		if _, e := baseStorage(seen.c); e == nil {
			out.Initialized, out.System = "nextui", "baseos-setup"
		} else if destinations[target] != nil {
			if _, e := initialized(seen.c, target); e == nil {
				out.Initialized = target
			}
		}
	}
	out.Backups = history(seen.id)
	if seen.id == "" && !seen.half {
		out.Backups = append(out.Backups, suggestions(card)...)
	}
	if seen.half {
		r := recorded(seen.id)
		out.Target, out.Returning = r.Target, r.Returning
		if r.SourceID != "" && !r.Returning {
			out.Source = r.Source
		}
		out.Saved = kept(seen.id)
		if len(out.Backups) == 0 {
			out.Missing = recorded(seen.id).Path
			if out.Missing == "" {
				out.Missing = noted("made", seen.id)
			}
		}
	} else if k := kept(seen.id); k != nil && !slices.ContainsFunc(out.Backups, func(b About) bool { return b.Path == k.Path }) {
		out.Backups = append(out.Backups, *k)
	}
	if seen.c != nil {
		out.Other = otherRecords(out.Backups)
		out.Blank = !slices.ContainsFunc(seen.c.Volumes, func(v *Volume) bool { return v.Bad == "" })
		out.Rate = speed(card, seen.c.Used)
	}
	out.Suggest = freshName(filepath.Join(home(), "birdOS backups"), out.System)
	s.mu.Lock()
	s.card, s.seen, s.name = card, seen, name
	s.mu.Unlock()
	return out, nil
}

// Waiting is a copy of an old card's files that has not reached a new card yet.
type Waiting struct {
	About
	Moving
	Size int64 `json:"size"`
}

func waiting() []Waiting {
	out := []Waiting{}
	b, _ := os.ReadFile(notebook("moving"))
	for _, l := range lines(b) {
		_, path, _ := strings.Cut(l, "\t")
		if slices.ContainsFunc(out, func(w Waiting) bool { return w.Path == path }) {
			continue
		}
		m, err := openMove(path)
		if err != nil {
			continue
		}
		w := Waiting{oldBackup{path, m.ID, m.System, m.Made}.about(false), *m.Moving, 0}
		w.Names = nil // the page has no use for them
		if info, err := m.f.Stat(); err == nil {
			w.Size = info.Size()
		}
		m.Close()
		out = append(out, w)
	}
	slices.SortFunc(out, func(a, b Waiting) int { return int(b.When - a.When) })
	return out
}

// moveName is a free name for a copy, beside where a backup would go.
func moveName(backup string) string {
	stem := strings.TrimSuffix(backup, ".birdbackup") + " to a new card"
	name := stem + moveEnding
	if _, err := os.Lstat(name); err == nil {
		name = stem + " " + newID() + moveEnding
	}
	return name
}

// About is a backup in words for the page.
type About struct {
	Path string `json:"path"`
	Made string `json:"made"`
	When int64  `json:"when"`
	Was  string `json:"was"`
	Own  bool   `json:"own"` // of the card that is open now, as it was before
}

func (b oldBackup) about(own bool) About {
	return About{b.path, b.made.Local().Format("2006-01-02 15:04"), b.made.Unix(), b.system, own}
}

// history finds the backup a card belongs to. When birdOS was put on it more
// than once, that backup is of a birdOS card, which had one before it.
func history(id string) []About {
	out, all := []About{}, []oldBackup(nil)
	if id != "" {
		all = backups()
	}
next:
	for range 8 {
		for _, b := range all {
			if b.id != id || id == "" {
				continue
			}
			out = append(out, b.about(len(out) == 0))
			id = ""
			if b.system == "birdos" {
				if f, err := openBackup(b.path); err == nil {
					id, _ = whose(f, f.Size)
					f.Close()
				}
			}
			continue next
		}
		break
	}
	if len(out) == 0 && id != "" {
		if a := recorded(id).about(true); a != nil {
			out = append(out, *a)
		}
	}
	return out
}

// speed reads some of what the card holds, to tell how long saving it takes.
func speed(card Card, used []Span) int64 {
	best := Span{}
	for _, s := range used {
		if s.Len > best.Len {
			best = s
		}
	}
	b := make([]byte, 4*mib)
	from, n := time.Now(), int64(0)
	for at := best.Off + best.Len/2/mib*mib; at+int64(len(b)) <= best.end() && n < 64*mib && time.Since(from) < 2*time.Second; at += int64(len(b)) {
		if _, err := card.ReadAt(b, at); err != nil {
			return 0
		}
		n += int64(len(b))
	}
	if n < 16*mib {
		return 0
	}
	return int64(float64(n) / time.Since(from).Seconds())
}

// held gives the open card, after making sure that it is still the same one.
func (s *server) held() (Card, *studied, string, error) {
	s.mu.Lock()
	card, seen, name := s.card, s.seen, s.name
	s.mu.Unlock()
	if card == nil {
		return nil, nil, "", errors.New("choose the card again")
	}
	if d, ok := card.(*deviceCard); ok {
		d.forget()
		if now, err := d.code(); err != nil || now != name {
			s.release()
			return nil, nil, "", errors.New("the card was changed or taken out. Nothing was written. Choose it again")
		}
	}
	return card, seen, name, nil
}

// before is the file with what a half-done card held, "" when there is none.
func before(seen *studied) string {
	if k := kept(seen.id); k != nil && seen.half {
		return k.Path
	}
	return ""
}

// copyOfCard is the path of a card that is only a file, "" for a real one.
func copyOfCard(card Card, name string) string {
	if _, real := card.(*deviceCard); real {
		return ""
	}
	return name
}

func home() string {
	h, _ := os.UserHomeDir()
	return h
}

var systemNames = map[string]string{"muos": "muOS", "knulli": "Knulli", "rocknix": "ROCKNIX", "stock": "Anbernic", "minui": "MinUI",
	"paperplane": "PaperPlane", "rocknix-ddr3": "ROCKNIX (DDR3)", "rocknix-ddr4": "ROCKNIX (DDR4)", "baseos": "BaseOS with NextUI", "nextui": "NextUI", "baseos-setup": "BaseOS", "plorpos": "plorpOS", "birdos": "birdOS"}

// freshName is a file that doesn't exist yet, in words a person knows again.
func freshName(folder, system string) string {
	name := systemNames[system]
	if name == "" {
		name = "Card"
	}
	for _, form := range []string{"2006-01-02", "2006-01-02 15.04", "2006-01-02 15.04.05"} {
		f := filepath.Join(folder, name+" "+time.Now().Format(form)+".birdbackup")
		if _, err := os.Lstat(f); err != nil {
			return f
		}
	}
	return filepath.Join(folder, name+" "+newID()+".birdbackup")
}

type oldBackup struct {
	path, id, system string
	made             time.Time
}

func notebook(name string) string {
	dir, err := os.UserCacheDir()
	if err != nil {
		dir = os.TempDir()
	}
	dir = filepath.Join(dir, "birdOS converter")
	os.MkdirAll(dir, 0o700)
	return filepath.Join(dir, name)
}

// note keeps which file belongs to a card's mark, the last one for each:
// "made" is the backup with that mark, "kept" what a card held before a backup
// was put on it, under the mark of the backup and the one the card has then.
func note(book, id, path string) {
	if id == "" || path == "" {
		return
	}
	b, _ := os.ReadFile(notebook(book))
	all := slices.DeleteFunc(lines(b), func(l string) bool { return strings.HasPrefix(l, id+"\t") })
	os.WriteFile(notebook(book), []byte(strings.Join(append(all, id+"\t"+path), "\n")+"\n"), 0o600)
}

func noted(book, id string) string {
	b, _ := os.ReadFile(notebook(book))
	for _, l := range lines(b) {
		if of, path, _ := strings.Cut(l, "\t"); of == id && id != "" {
			return path
		}
	}
	return ""
}

func kept(id string) *About {
	path := noted("kept", id)
	if path == "" {
		return nil
	}
	b, err := openBackup(path)
	if err != nil {
		return nil
	}
	defer b.Close()
	a := oldBackup{path, b.ID, b.System, b.Made}.about(false)
	return &a
}

// remember notes a folder that got a backup, so going back finds it again.
func remember(folder string) {
	b, _ := os.ReadFile(notebook("folders"))
	if all := lines(b); !slices.Contains(all, folder) {
		os.WriteFile(notebook("folders"), []byte(strings.Join(append(all, folder), "\n")+"\n"), 0o600)
	}
}

func backups() (out []oldBackup) {
	b, _ := os.ReadFile(notebook("folders"))
	seen := map[string]bool{}
	for _, dir := range append(lines(b), filepath.Join(home(), "birdOS backups"), home(), filepath.Join(home(), "Downloads")) {
		found, _ := filepath.Glob(filepath.Join(globless(dir), "*.birdbackup"))
		for _, f := range found {
			if seen[f] {
				continue
			}
			seen[f] = true
			if b, err := openBackup(f); err == nil {
				out = append(out, oldBackup{f, b.ID, b.System, b.Made})
				b.Close()
			}
		}
	}
	return
}

func globless(path string) string {
	if runtime.GOOS == "windows" {
		return path
	}
	return strings.NewReplacer(`\`, `\\`, "[", `\[`, "*", `\*`, "?", `\?`).Replace(path)
}

// Found is a birdOS file the person already has.
type Found struct {
	Path string `json:"path"`
	Name string `json:"name"`
	when time.Time
}

func images() []Found {
	out := []Found{}
	for _, dir := range []string{"Downloads", "Desktop", "birdOS backups"} {
		all, _ := os.ReadDir(filepath.Join(home(), dir))
		for _, e := range all {
			name := strings.ToLower(e.Name())
			if info, err := e.Info(); err == nil && !e.IsDir() && strings.HasPrefix(name, "birdos") &&
				(strings.HasSuffix(name, ".img.gz") || strings.HasSuffix(name, ".img")) {
				out = append(out, Found{filepath.Join(home(), dir, e.Name()), e.Name(), info.ModTime()})
			}
		}
	}
	slices.SortFunc(out, func(a, b Found) int { return b.when.Compare(a.when) })
	return out
}

type entry struct {
	Name string `json:"name"`
	Path string `json:"path"`
	Size int64  `json:"size"`
}

// typed is a path as people paste it: from Terminal, in quotes, as a link, or from the home folder.
func typed(path string) string {
	path = strings.TrimSpace(path)
	if n := len(path); n > 1 && path[0] == path[n-1] && (path[0] == '"' || path[0] == '\'') {
		path = path[1 : n-1]
	} else if rest, ok := strings.CutPrefix(path, "file://"); ok {
		if plain, err := url.PathUnescape(rest); err == nil {
			path = plain
		}
	} else if runtime.GOOS != "windows" {
		path = strings.ReplaceAll(path, "\\ ", " ")
	}
	if path == "~" || strings.HasPrefix(path, "~/") {
		path = home() + path[1:]
	}
	if path != "" && !filepath.IsAbs(path) {
		path = filepath.Join(home(), path)
	}
	return path
}

// browse lists a folder for choosing a file in the page: a browser never
// tells a page where a file is.
func browse(folder, kind string) (any, error) {
	if folder == "" {
		folder = home()
		if f := filepath.Join(folder, "birdOS backups"); kind == "backup" {
			if _, err := os.Stat(f); err == nil {
				folder = f
			}
		}
	}
	ends := map[string][]string{"package": {".zip"}, "image": {".img", ".img.gz", ".img.xz", ".img.zip"}, "card": {".img"}, "backup": {".birdbackup"}}[kind]
	fits := func(name string) bool {
		return slices.ContainsFunc(ends, func(x string) bool { return strings.HasSuffix(strings.ToLower(name), x) })
	}
	chosen := ""
	if info, err := os.Stat(folder); err != nil {
		return nil, fmt.Errorf("nothing was found at %s", folder)
	} else if !info.IsDir() {
		if !fits(folder) {
			return nil, fmt.Errorf("%s is not the kind of file that is needed here", filepath.Base(folder))
		}
		folder, chosen = filepath.Dir(folder), folder
	}
	all, err := os.ReadDir(folder)
	if err != nil && chosen == "" {
		return nil, errors.New("this folder can't be opened")
	}
	out := struct {
		Folder  string  `json:"folder"`
		Chosen  string  `json:"chosen"` // the file, when the path was one
		Up      string  `json:"up"`
		Free    int64   `json:"free"`
		Folders []entry `json:"folders"`
		Files   []entry `json:"files"`
		Places  []entry `json:"places"`
	}{Folder: folder, Chosen: chosen, Free: freeSpace(folder), Folders: []entry{}, Files: []entry{}, Places: []entry{}}
	if up := filepath.Dir(folder); up != folder {
		out.Up = up
	}
	for _, e := range all {
		at := filepath.Join(folder, e.Name())
		info, err := os.Stat(at)
		if err != nil || strings.HasPrefix(e.Name(), ".") || strings.HasPrefix(e.Name(), "$") {
			continue
		}
		if info.IsDir() {
			out.Folders = append(out.Folders, entry{e.Name(), at, 0})
		} else if fits(e.Name()) {
			out.Files = append(out.Files, entry{e.Name(), at, info.Size()})
		}
	}
	add := func(name, path string) {
		if _, err := os.Stat(path); err == nil {
			out.Places = append(out.Places, entry{name, path, freeSpace(path)})
		}
	}
	add("Home", home())
	for _, n := range []string{"Downloads", "Desktop", "birdOS backups"} {
		add(n, filepath.Join(home(), n))
	}
	for _, p := range places(home()) {
		name := filepath.Base(p)
		if runtime.GOOS == "windows" {
			name = p
		}
		add(name, p)
	}
	return out, nil
}

func (s *server) handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write(page)
	})
	mux.Handle("GET /art/", http.FileServerFS(art))
	api := func(name string, work func(*json.Decoder) (any, error)) {
		mux.HandleFunc("POST /"+name, func(w http.ResponseWriter, r *http.Request) {
			if subtle.ConstantTimeCompare([]byte(r.Header.Get("X-Secret")), []byte(s.secret)) != 1 {
				http.Error(w, "no", http.StatusForbidden)
				return
			}
			s.mu.Lock()
			s.asked, s.away = time.Now(), false
			s.mu.Unlock()
			out, err := work(json.NewDecoder(http.MaxBytesReader(w, r.Body, mib)))
			if err != nil {
				out = map[string]string{"error": err.Error()}
			}
			w.Header().Set("Content-Type", "application/json")
			json.NewEncoder(w).Encode(out)
		})
	}
	api("begin", func(*json.Decoder) (any, error) {
		return map[string]any{"releases": releases, "nextui": nextUI, "code": named(program()), "systems": called, "names": systemNames, "ask": askWho, "page": pageAddress, "moving": waiting(), "os": runtime.GOOS}, nil
	})
	api("about", func(d *json.Decoder) (any, error) {
		var j struct{ Backup string }
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		b, err := openBackup(j.Backup)
		if err != nil {
			return nil, errors.New("this is not a complete backup. Choose another one")
		}
		defer b.Close()
		s.mu.Lock()
		own := s.seen != nil && s.seen.id == b.ID
		s.mu.Unlock()
		return oldBackup{j.Backup, b.ID, b.System, b.Made}.about(own), nil
	})
	api("cards", func(*json.Decoder) (any, error) {
		all, err := disks()
		if err != nil {
			return nil, err
		}
		type shown struct {
			Name    string   `json:"name"`
			Media   string   `json:"media"`
			Size    int64    `json:"size"`
			Volumes []string `json:"volumes"`
			Why     string   `json:"why"`
		}
		out := []shown{}
		for _, d := range all {
			out = append(out, shown{d.Name, d.Media, d.Size, append([]string{}, d.Volumes...), d.refuse(testImages)})
		}
		return out, nil
	})
	api("open", func(d *json.Decoder) (any, error) {
		var j struct{ Card string }
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		return true, s.start("", "open", func() (any, error) { return s.open(j.Card) })
	})
	api("leave", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		busy := s.busy
		s.mu.Unlock()
		if busy {
			return nil, errors.New("still busy")
		}
		s.release()
		s.mu.Lock()
		s.job, s.failed, s.result = "", "", nil
		s.mu.Unlock()
		return true, nil
	})
	api("moving", func(*json.Decoder) (any, error) { return waiting(), nil })
	api("drop", func(d *json.Decoder) (any, error) { // the old card still holds what is in the copy
		var j struct{ Move string }
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		s.mu.Lock()
		busy := s.busy
		s.mu.Unlock()
		if busy || !slices.ContainsFunc(waiting(), func(w Waiting) bool { return w.Path == j.Move }) {
			return nil, errors.New("this copy can't be deleted now")
		}
		return true, os.Remove(j.Move)
	})
	api("browse", func(d *json.Decoder) (any, error) {
		var j struct {
			Folder, Kind string
			Typed        bool // a path from the person, also of a file
		}
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		if j.Typed {
			j.Folder = typed(j.Folder)
		}
		return browse(j.Folder, j.Kind)
	})
	api("birdos", func(*json.Decoder) (any, error) { return images(), nil })
	api("offer", func(*json.Decoder) (any, error) {
		o, err := offered()
		if err != nil {
			return nil, err
		}
		s.mu.Lock()
		s.offer = o
		s.mu.Unlock()
		return map[string]any{"version": o.Version, "ready": o.Download != nil}, nil
	})
	api("away", func(*json.Decoder) (any, error) { // choosing on the website takes a while
		s.mu.Lock()
		defer s.mu.Unlock()
		s.away = true
		return true, nil
	})
	api("build", func(d *json.Decoder) (any, error) {
		var j struct{ Text string }
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		o, err := offered()
		if err != nil {
			return nil, err
		}
		b, err := o.read(j.Text)
		if err != nil {
			return nil, err
		}
		s.mu.Lock()
		s.offer = o
		s.mu.Unlock()
		return o.told(b), nil
	})
	type wanted struct {
		Job
		Build string `json:"build"` // without an image: what to fetch, a link's text or a code
		Needs []Need `json:"needs"` // and what the card's files need besides
	}
	job := func(d *json.Decoder) (j wanted, err error) {
		if err = d.Decode(&j); err == nil && j.Backup != "" {
			if !filepath.IsAbs(j.Backup) {
				return j, errors.New("choose a folder for the backup")
			}
			if filepath.Dir(j.Backup) == filepath.Join(home(), "birdOS backups") {
				err = os.MkdirAll(filepath.Dir(j.Backup), 0o755)
			}
		}
		return
	}
	api("preview", func(d *json.Decoder) (any, error) {
		j, err := job(d)
		if err != nil {
			return nil, err
		}
		s.mu.Lock()
		card, seen, busy := s.card, s.seen, s.busy
		j.Card = s.name
		s.mu.Unlock()
		if card == nil || busy {
			return nil, errors.New("choose the card again")
		}
		return j.previewOn(card, seen)
	})
	api("convert", func(d *json.Decoder) (any, error) {
		j, err := job(d)
		if err != nil {
			return nil, err
		}
		mode := "convert"
		if j.Source != "" {
			if j.Unsaved || j.Image != "" || !filepath.IsAbs(j.Source) {
				return nil, errors.New("choose the original backup to bring files")
			}
			mode = "carry"
		} else if j.Move != "" {
			mode = "on"
			if !slices.ContainsFunc(waiting(), func(w Waiting) bool { return w.Path == j.Move }) {
				return nil, errors.New("the copy of your files is gone. Start again with the old card")
			}
		} else if j.Other {
			mode = "off"
		}
		return true, s.start(mode, "look", func() (any, error) {
			defer awake()()
			card, seen, name, err := s.held()
			if err != nil {
				return nil, err
			}
			s.mu.Lock()
			o := s.offer
			s.target = j.Target
			s.saves, s.unsaved, s.moving = !seen.half && !j.Unsaved && mode != "off", j.Unsaved, j.Move
			s.mu.Unlock()
			if err = apart(name, j.Backup, j.Image, j.Source, j.Move); err != nil {
				return nil, err
			}
			if mode == "on" {
				if err = moveReady(j.Move, card); err != nil {
					return nil, err
				}
			} else if mode == "carry" {
				if !seen.half && dataSystem(detect(seen.c)) != dataSystem(j.Target) {
					return nil, errors.New("choose the initialized card again")
				}
			} else if j.foreign() {
				r, e := published(j.Target)
				if j.Target == "nextui" {
					r, e = nextUI, nil
				}
				if e != nil {
					return nil, e
				}
				if err = r.fits(card.Size()); err != nil {
					return nil, err
				}
				if j.Image == "" {
					if j.Image, err = r.download(filepath.Dir(j.Backup), s.say("get")); err != nil {
						return nil, err
					}
				}
				if err = s.say("image")(0, 0); err != nil {
					return nil, err
				}
			} else if j.Image == "" { // until this is done the card stays open: the page can try again
				if o == nil {
					return nil, errors.New("the birdOS page can't be reached. Check your connection")
				}
				b, err := o.read(j.Build)
				if err != nil {
					return nil, err
				}
				if j.Image, err = getImage(o, b.with(j.Needs), filepath.Dir(j.Backup), s.say("get")); err != nil {
					return nil, err
				}
			}
			defer s.release()
			j.Card = name
			if mode == "off" {
				j.Backup = moveName(j.Backup)
				remember(filepath.Dir(j.Backup))
				if _, _, err := j.moveOff(card, s.say); err != nil {
					return nil, err
				}
				if b, err := openMove(j.Backup); err == nil {
					note("moving", b.ID, j.Backup)
					b.Close()
				}
				if d, real := card.(*deviceCard); real {
					d.out = true
				}
				return map[string]any{"target": "birdos", "move": j.Backup, "copy": copyOfCard(card, name)}, nil
			}
			if j.Unsaved {
				plan, err := j.runOn(card, s.say)
				if err != nil {
					return nil, err
				}
				return map[string]any{"target": j.Target, "next": plan.Next, "warning": plan.Warning, "moved": len(plan.Moves), "report": plan.Report, "copy": copyOfCard(card, name)}, nil
			}
			remember(filepath.Dir(j.Backup))
			plan, err := j.runOn(card, s.say)
			if b, e := openBackup(j.Backup); e == nil {
				note("made", b.ID, j.Backup)
				b.Close()
			}
			if err != nil {
				if _, missing := os.Stat(j.Backup); missing == nil && !seen.half {
					return map[string]any{"backup": j.Backup}, err
				}
				return nil, err
			}
			return map[string]any{"target": j.Target, "source": j.Source, "added": len(plan.Moves), "next": plan.Next, "warning": plan.Warning, "report": plan.Report, "counts": plan.Counts, "kept": len(plan.Kept) + len(plan.Details), "backup": j.Backup, "saved": before(seen), "copy": copyOfCard(card, name)}, nil
		})
	})
	api("back", func(d *json.Decoder) (any, error) {
		var j struct {
			Backup string
			Keep   bool
		}
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		return true, s.start("back", "look", func() (any, error) {
			defer awake()()
			card, seen, name, err := s.held()
			if err != nil {
				return nil, err
			}
			defer s.release()
			s.mu.Lock()
			s.saves = j.Keep && !seen.half
			s.mu.Unlock()
			keep, lose := "", loseBird
			if j.Keep && !seen.half {
				keep, lose = freshName(filepath.Dir(j.Backup), detect(seen.c)), loseNothing
			}
			if err := apart(name, j.Backup); err != nil {
				return nil, err
			}
			remember(filepath.Dir(j.Backup))
			if b, err := openBackup(j.Backup); err == nil && keep != "" {
				note("kept", b.ID, keep)
				then, _ := whose(b, b.Size)
				note("kept", then, keep)
				b.Close()
			}
			err = goBackOn(card, j.Backup, keep, lose, s.say)
			if keep == "" {
				keep = before(seen)
			}
			return map[string]any{"keep": keep, "copy": copyOfCard(card, name)}, err
		})
	})
	api("state", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.told = !s.busy
		return map[string]any{"stage": s.stage, "done": s.done, "all": s.all, "busy": s.busy, "failed": s.failed, "result": s.result,
			"job": s.job, "moving": s.moving, "target": s.target, "saves": s.saves, "unsaved": s.unsaved, "touched": s.touched, "open": s.card != nil, "ejected": s.gone}, nil
	})
	api("stop", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.stop = true
		return true, nil
	})
	api("quit", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		defer s.mu.Unlock()
		if s.busy {
			return nil, errors.New("still busy")
		}
		time.AfterFunc(200*time.Millisecond, s.end)
		return true, nil
	})
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != s.host { // another site's name pointing here
			http.Error(w, "no", http.StatusForbidden)
			return
		}
		w.Header().Set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		mux.ServeHTTP(w, r)
	})
}

func (s *server) end() {
	s.release()
	if b := keptImage; b != nil {
		keptImage = nil
		b.Close()
	}
	os.Remove(notebook("window"))
	os.Exit(0)
}

// watch ends the program some minutes after its page was closed. A result
// that nobody has seen yet, or a person who went to the website, has half a day. A computer that slept doesn't
// count: only the minutes this loop saw.
func (s *server) watch() {
	for quiet := 0; ; {
		time.Sleep(10 * time.Second)
		s.mu.Lock()
		if quiet++; s.busy || time.Since(s.asked) < 15*time.Second {
			quiet = 0
		}
		wait := 30
		if s.away || s.job != "" && !s.told {
			wait = 12 * 360
		}
		s.mu.Unlock()
		if quiet > wait {
			s.end()
		}
	}
}

// already finds a converter that is still running and gives its link.
func already() string {
	b, _ := os.ReadFile(notebook("window"))
	link, secret, ok := strings.Cut(strings.TrimSpace(string(b)), "#")
	if !ok || !strings.HasPrefix(link, "http://127.0.0.1:") {
		return ""
	}
	r, err := http.NewRequest("POST", link+"state", strings.NewReader("{}"))
	if err != nil {
		return ""
	}
	r.Header.Set("X-Secret", secret)
	a, err := (&http.Client{Timeout: 2 * time.Second, Transport: &http.Transport{}}).Do(r)
	if err != nil {
		return ""
	}
	a.Body.Close()
	if a.StatusCode != http.StatusOK {
		return ""
	}
	return link + "#" + secret
}

func serve() error {
	show := func(link string) {
		fmt.Println("The installer is open in your browser. If not, open this link:")
		fmt.Println(link)
		if os.Getenv("BIRD_NO_BROWSER") == "" {
			openLink(link)
		}
	}
	if link := already(); link != "" {
		show(link)
		return nil
	}
	if detach() {
		return nil
	}
	keepImage = true
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return err
	}
	s := &server{secret: newID() + newID(), host: l.Addr().String(), asked: time.Now()}
	link := "http://" + s.host + "/#" + s.secret // behind # a browser never sends it
	os.WriteFile(notebook("window"), []byte(link+"\n"), 0o600)
	show(link)
	go s.watch()
	return http.Serve(l, s.handler())
}
