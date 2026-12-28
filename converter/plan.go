// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"archive/zip"
	"encoding/json"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"maps"
	"path"
	"regexp"
	"slices"
	"sort"
	"strings"
	"time"
)

const listLimit = 32 * mib

// Answers are the few things only the person can know.
type Answers struct {
	Builds  map[string]bool   `json:"builds"`  // exact same emulator build and state format
	Folders map[string]string `json:"folders"` // unknown game folder to birdOS folder, "-" to leave it
	Cores   map[string]bool   `json:"cores"`   // game folder: did the old system use birdOS's emulator?
	Fresh   bool              `json:"fresh"`   // bring nothing
}

type Question struct {
	Key   string `json:"key"`
	Kind  string `json:"kind"` // "folder" or "core"
	Core  string `json:"core,omitempty"`
	Count int    `json:"count"`
	Bytes int64  `json:"bytes,omitempty"`
	Given string `json:"given,omitempty"` // the answer so far
}

type Move struct {
	Kind    string `json:"kind"`
	From    string `json:"from"`
	To      string `json:"to"`
	size    int64
	time    time.Time
	open    func() io.Reader
	spans   []Span   // where the file lies on the old card
	combine bool     // extend this generated list in the initialized volume
	entries []string // individual entries to report if a generated list cannot be placed
}

type Kept struct {
	Path string `json:"path"`
	Why  string `json:"why"`
	Size int64  `json:"size"`
	Kind string `json:"kind,omitempty"` // "save" or "state": what a person would miss first
	N    int    `json:"n,omitempty"`    // files, when it stands for many
}

type Plan struct {
	Combined  []string       `json:"combined,omitempty"`
	Original  string         `json:"original,omitempty"`
	Details   []Kept         `json:"details,omitempty"`
	States    []Question     `json:"states,omitempty"`
	Warning   string         `json:"warning,omitempty"`
	Target    string         `json:"target,omitempty"`
	Next      string         `json:"next,omitempty"`
	Report    string         `json:"report,omitempty"`
	Stays     bool           `json:"stays,omitempty"` // the rest is on the old card, not in a backup
	System    string         `json:"system"`
	Moves     []Move         `json:"moves"`
	Kept      []Kept         `json:"kept"`
	Questions []Question     `json:"questions"`
	Counts    map[string]int `json:"counts"`
	Bytes     int64          `json:"bytes"` // to copy
	Junk      int            `json:"junk"`
	Needs     []Need         `json:"needs"`
}

// Need is a part of birdOS that some of the files are for.
type Need struct {
	Part    string `json:"part"`
	ID      string `json:"id"` // on the release page
	Name    string `json:"name"`
	Count   int    `json:"count"`
	Missing bool   `json:"missing"` // this birdOS was made without it
}

type source struct {
	v *Volume
	f *File
}

func (s source) String() string { return fmt.Sprintf("%d:%s", s.v.Number, s.f.Path) }

type planner struct {
	dest   *destination
	states []found
	Plan
	card    io.ReaderAt
	base    *baseImage
	answers Answers
	taken   map[string]int // destination, folded, to its move
	games   map[string]int // "system/rest" as the old card spells it, folded
	stems   map[string]map[string][]int
	unknown map[string][]source
	lists   []listed
	saves   []found
	art     map[string][]source
	paths   map[string]int // full old path, folded, to its move
	config  map[string]string
}

type listed struct {
	source
	match
}

type found struct {
	source
	core, system, sub, stem, suffix string
}

func detect(c *Contents) string {
	have := func(want string) bool {
		for _, v := range c.Volumes {
			all := true
			for _, p := range strings.Split(want, ",") {
				all = all && slices.ContainsFunc(v.Files, func(f File) bool {
					return strings.EqualFold(f.Path, strings.TrimSuffix(p, "/")) && f.Dir == strings.HasSuffix(p, "/")
				})
			}
			if all {
				return true
			}
		}
		return false
	}
	for _, r := range rules {
		if r.what == "is" && have(strings.Join(r.path, ",")) {
			return r.system
		}
	}
	return "unknown"
}

// foreign says why a volume is kept as one, "" when it holds a person's files.
// Listing every file of an old system would bury what matters.
func (p *planner) foreign(v *Volume) string {
	top := map[string]bool{}
	known := false
	for i := range v.Files {
		f := &v.Files[i]
		if f.Dir && !strings.Contains(f.Path, "/") {
			top[f.Path] = true
		}
		if !f.Dir && !known {
			_, known = place(p.System, f.Path)
		}
	}
	if top["etc"] && (top["usr"] || top["bin"] || top["sbin"]) {
		return "The old system itself"
	}
	if !known {
		return "A part of the card without games or media"
	}
	return ""
}

func makePlan(c *Contents, card io.ReaderAt, base *baseImage, answers Answers) (*Plan, error) {
	p := &planner{dest: base.dest, card: card, base: base, answers: answers, taken: map[string]int{}, games: map[string]int{},
		stems: map[string]map[string][]int{}, unknown: map[string][]source{}, art: map[string][]source{},
		paths: map[string]int{}, config: map[string]string{}}
	p.System, p.Counts = detect(c), map[string]int{}
	if p.dest != nil {
		p.Target = p.dest.name
	}
	readable := false
	if answers.Fresh {
		for _, v := range c.Volumes {
			n, size := 0, int64(0)
			for i := range v.Files {
				if f := &v.Files[i]; !f.Dir && f.Path != upcaseName {
					n, size = n+1, size+f.Size
				}
			}
			if n > 0 {
				p.Kept = append(p.Kept, Kept{Path: fmt.Sprintf("%d: %s", v.Number, allFiles(n)), Why: "You chose to start fresh", Size: size, N: n})
			}
		}
		return &p.Plan, nil
	}
	for _, v := range c.Volumes {
		if v.Bad != "" {
			if v.Kind != "unknown" {
				p.keep(source{v, &File{Path: "(the whole volume)", Size: v.Span.Len}}, "Its files can't be read: "+v.Bad)
			}
			continue
		}
		readable = true
		if why := p.foreign(v); why != "" {
			var n int
			var size int64
			for i := range v.Files {
				if f := &v.Files[i]; !f.Dir && f.Path != upcaseName {
					n, size = n+1, size+f.Size
				}
			}
			if n > 0 {
				p.Kept = append(p.Kept, Kept{Path: fmt.Sprintf("%d: %s", v.Number, allFiles(n)), Why: why, Size: size, N: n})
			}
			continue
		}
		for i := range v.Files {
			if f := &v.Files[i]; !f.Dir && f.Path != upcaseName {
				if err := p.file(source{v, f}); err != nil {
					return nil, err
				}
			}
		}
	}
	if !readable {
		if c.Table != "" {
			return nil, errors.New("this card has " + c.Table)
		}
		return nil, errors.New("nothing on this card can be read")
	}
	p.folders()
	p.pictures()
	if err := p.progress(); err != nil {
		return nil, err
	}
	p.stateMoves()
	if err := p.readLists(); err != nil {
		return nil, err
	}
	sort.Slice(p.Questions, func(i, j int) bool {
		a, b := p.Questions[i], p.Questions[j]
		return a.Kind > b.Kind || a.Kind == b.Kind && a.Key < b.Key
	})
	if p.dest == nil {
		p.needs()
	} else {
		p.render()
	}
	return &p.Plan, nil
}

func allFiles(n int) string {
	if n == 1 {
		return "1 file"
	}
	return fmt.Sprintf("all %d files", n)
}

// needs lists the optional parts the files on this card are for.
func (p *planner) needs() {
	count := map[option]int{}
	for i := range p.Moves {
		parts := strings.Split(p.Moves[i].To, "/")
		if len(parts) < 3 || parts[0] == "ROMS" && parts[1] != "Ports" && !p.isGame(i) ||
			parts[1] == "Ports" && !strings.EqualFold(path.Ext(p.Moves[i].To), ".sh") {
			continue
		}
		if o, ok := needs[parts[1]]; ok {
			count[o]++
		}
	}
	for o, n := range count {
		p.Needs = append(p.Needs, Need{o.part, o.id, o.name, n, p.base.without[o.part]})
	}
	sort.Slice(p.Needs, func(i, j int) bool { return p.Needs[i].Part < p.Needs[j].Part })
}

func (p *planner) keep(s source, why string) {
	k := Kept{Path: s.String(), Why: why, Size: s.f.Size}
	if stem, _ := cutBattery(s.f.Path); stem != "" && s.f.Size > 0 {
		k.Kind = "save"
	} else if (why == whyState || stateName.MatchString(s.f.Path)) && !strings.HasSuffix(s.f.Path, ".png") {
		k.Kind = "state"
	}
	p.Kept = append(p.Kept, k)
}

// move plans one copy and returns its number, or -1.
func (p *planner) move(kind string, s source, to string) int {
	parts := strings.Split(to, "/")
	for i := range parts {
		parts[i] = safeName(parts[i])
	}
	to = strings.Join(parts, "/")
	key := strings.ToLower(to)
	if i, ok := p.taken[key]; ok {
		if same(p.Moves[i].open(), s.f.open(p.card), p.Moves[i].size == s.f.Size) {
			p.Counts["twice"]++
			p.Details = append(p.Details, Kept{Path: s.String(), Size: s.f.Size, Why: "Identical to " + p.Moves[i].From + ". Only one copy is needed"})
			p.paths[strings.ToLower(s.f.Path)] = i
			return i
		}
		if sameZip(p.Moves[i], Move{size: s.f.Size, open: func() io.Reader { return s.f.open(p.card) }}) {
			p.Counts["twice"]++
			p.Details = append(p.Details, Kept{Path: s.String(), Size: s.f.Size, Why: "Holds the same game as " + p.Moves[i].From + ". Only one copy is needed"})
			p.paths[strings.ToLower(s.f.Path)] = i
			return i
		}
		p.keep(s, "Another file already goes to "+to)
		return -1
	}
	p.add(Move{Kind: kind, From: s.String(), To: to, size: s.f.Size, time: s.f.Time, spans: s.f.Spans,
		open: func() io.Reader { return s.f.open(p.card) }})
	p.paths[strings.ToLower(s.f.Path)] = p.taken[key]
	return p.taken[key]
}

func (p *planner) add(m Move) {
	p.taken[strings.ToLower(m.To)] = len(p.Moves)
	p.Moves = append(p.Moves, m)
	p.Counts[m.Kind]++
	p.Bytes += m.size
}

func same(a, b io.Reader, size bool) bool {
	if !size {
		return false
	}
	x, y := make([]byte, 64<<10), make([]byte, 64<<10)
	for {
		n, e1 := io.ReadFull(a, x)
		m, e2 := io.ReadFull(b, y)
		if n != m || string(x[:n]) != string(y[:m]) {
			return false
		}
		if e1 != nil || e2 != nil {
			ended := func(e error) bool { return e == io.EOF || e == io.ErrUnexpectedEOF }
			return ended(e1) && ended(e2)
		}
	}
}

// sameZip says whether two archives hold the same files, however they were packed.
// Anbernic's cards have many arcade games twice.
func sameZip(a, b Move) bool {
	list := func(m Move) map[string]zip.FileHeader {
		if !strings.EqualFold(path.Ext(m.To), ".zip") && m.To != "" {
			return nil
		}
		at, ok := m.open().(io.ReaderAt)
		if !ok {
			return nil
		}
		z, err := zip.NewReader(at, m.size)
		if err != nil {
			return nil
		}
		out := map[string]zip.FileHeader{}
		for _, f := range z.File {
			out[strings.ToLower(f.Name)] = f.FileHeader
		}
		return out
	}
	x, y := list(a), list(b)
	return len(x) > 0 && maps.EqualFunc(x, y, func(f, g zip.FileHeader) bool {
		return f.CRC32 == g.CRC32 && f.UncompressedSize64 == g.UncompressedSize64
	})
}

func (p *planner) file(s source) error {
	if junk(s.f.Path) {
		p.Junk++
		return nil
	}
	if s.f.Odd != "" {
		p.keep(s, "It "+s.f.Odd)
		return nil
	}
	if strings.EqualFold(path.Base(s.f.Path), "content_favorites.lpl") {
		p.lists = append(p.lists, listed{s, match{what: "lpl"}})
		return nil
	}
	m, ok := place(p.System, s.f.Path)
	if !ok {
		p.keep(s, "Not recognized")
		return nil
	}
	switch m.what {
	case "games":
		if to := p.knownSystem(m.system); systems[to] != nil && (systemFor(m.system) != "" || p.answers.Folders[m.system] == "") {
			p.game(s, to, m.system, m.rest)
		} else {
			p.unknown[m.system] = append(p.unknown[m.system], s)
		}
		return nil
	case "loose", "stray":
		if to := routes[strings.ToLower(path.Ext(m.rest))]; to != "" {
			p.game(s, to, "", m.rest)
			return nil
		}
	case "bios":
		p.move("bios", s, "ROMS/bios/"+m.rest)
		return nil
	case "ports":
		p.move("ports", s, "ROMS/Ports/"+m.rest)
		return nil
	case "screenshots":
		p.move("screenshots", s, "ROMS/screenshots/"+m.rest)
		return nil
	case "photos":
		p.move("photos", s, "MEDIA/Photos/"+m.rest)
		return nil
	case "media":
		p.move(strings.ToLower(m.media), s, path.Join("MEDIA", m.media, m.set, m.rest))
		if e := strings.ToLower(path.Ext(m.rest)); e == ".m3u" || e == ".m3u8" {
			p.lists = append(p.lists, listed{s, match{what: "playlist"}})
		}
		return nil
	case "same":
		if p.dest != nil {
			p.fromBird(s)
		} else {
			p.move("birdos", s, s.f.Path)
		}
		return nil
	case "pickles":
		p.pickle(s, m)
		return nil
	case "saves", "coresaves":
		p.save(s, m.core, m.system, m.rest)
		return nil
	case "states":
		if stateName.MatchString(m.rest) {
			p.state(s, m.core, m.system, m.rest)
			return nil
		}
		p.keep(s, "Belongs to the old system")
		return nil
	case "boxart":
		p.art[m.set] = append(p.art[m.set], s)
		return nil
	case "esgames", "escollection", "mucollection", "txtcollection":
		p.lists = append(p.lists, listed{s, m})
		return nil
	case "config":
		return p.readConfig(s)
	case "own":
		p.keep(s, "Belongs to the old system")
		return nil
	}
	p.keep(s, "Not recognized")
	return nil
}

const whyState = "Save states only work with the exact same emulator"

func (p *planner) game(s source, system, folder, rest string) {
	if p.dest != nil && p.outputGame(s, system, folder, rest) {
		return
	}
	parts := strings.Split(rest, "/")
	name := parts[len(parts)-1]
	if len(parts) > 1 {
		switch strings.ToLower(parts[0]) {
		case "savestates", "states":
			p.keep(s, whyState)
			return
		case ".media", ".res": // MinUI's pictures: Game.png, or Game.gb.png
			stem := strings.TrimSuffix(name, path.Ext(name))
			if slices.Contains(systems[system].exts, strings.ToLower(path.Ext(stem))) {
				stem = strings.TrimSuffix(stem, path.Ext(stem))
			}
			rest = "images/" + stem + path.Ext(name)
		}
	}
	if stateName.MatchString(name) {
		p.state(s, "", folder, rest)
		return
	}
	if stem, _ := cutBattery(name); stem != "" {
		p.save(s, "", folder, rest)
		return
	}
	before := len(p.Moves)
	i := p.move("games", s, "ROMS/"+system+"/"+rest)
	if i < 0 {
		return
	}
	p.games[strings.ToLower(folder+"/"+rest)] = i
	if i < before { // two paths to one identical game still name just one game
		return
	}
	if !p.isGame(i) {
		p.Counts["games"]--
		p.Counts["extras"]++
		if p.dest == nil {
			p.Moves[i].Kind = "extras"
		}
	} else {
		if p.stems[system] == nil {
			p.stems[system] = map[string][]int{}
		}
		stem := strings.TrimSuffix(path.Base(p.Moves[i].To), path.Ext(p.Moves[i].To))
		p.stems[system][stem] = append(p.stems[system][stem], i)
	}
	if strings.EqualFold(rest, "gamelist.xml") {
		p.lists = append(p.lists, listed{s, match{what: "esgames", system: folder}})
	}
}

// isGame says whether the menu will show it: the right ending, in a system
// folder, and not a picture beside the games.
func (p *planner) isGame(i int) bool {
	parts := strings.Split(p.Moves[i].To, "/")
	if len(parts) < 3 || parts[0] != "ROMS" || systems[parts[1]] == nil {
		return false
	}
	ext := strings.ToLower(path.Ext(p.Moves[i].To))
	if p.dest != nil {
		if !p.dest.accepts(parts[1], ext) {
			return false
		}
	} else if !slices.Contains(systems[parts[1]].exts, ext) {
		return false
	}
	return !slices.ContainsFunc(parts[2:len(parts)-1], func(d string) bool {
		d = strings.ToLower(d)
		return d == "images" || d == "imgs" || d == "media" || d == "boxart" || d == "downloaded_images" || d[0] == '.'
	})
}

// folders decides what to do with game folders nobody has a name for.
func (p *planner) folders() {
	names := make([]string, 0, len(p.unknown))
	for n := range p.unknown {
		names = append(names, n)
	}
	sort.Strings(names)
	for _, n := range names {
		files, to := p.unknown[n], p.answers.Folders[n]
		q := Question{Key: n, Kind: "folder", Count: len(files), Given: to}
		for _, s := range files {
			q.Bytes += s.f.Size
		}
		if to == "" { // what is in it may settle it
			only := map[string]bool{}
			for _, s := range files {
				if r := routes[strings.ToLower(path.Ext(s.f.Path))]; r != "" {
					only[r] = true
				}
			}
			if len(only) == 1 {
				for to = range only {
				}
			}
		}
		if systems[to] == nil {
			why := "No idea which console the folder " + n + " is for"
			p.Questions = append(p.Questions, q)
			for _, s := range files {
				p.keep(s, why)
			}
			continue
		}
		if q.Given != "" {
			p.Questions = append(p.Questions, q)
		}
		for _, s := range files {
			m, _ := place(p.System, s.f.Path)
			p.game(s, to, n, m.rest)
		}
	}
}

// pictures puts box art of a system with its own names beside the games. The
// folder goes where most of its pictures have a game of the same name.
func (p *planner) pictures() {
	for _, set := range sortedKeys(p.art) {
		hits := map[string]int{}
		stemOf := func(s source) string {
			b := path.Base(s.f.Path)
			return safeName(strings.TrimSuffix(b, path.Ext(b)))
		}
		for _, s := range p.art[set] {
			for system, stems := range p.stems {
				if len(stems[stemOf(s)]) > 0 {
					hits[system]++
				}
			}
		}
		best := systemFor(set)
		if best == "" || hits[best] == 0 {
			best = ""
			for _, system := range sortedKeys(hits) {
				if best == "" || hits[system] > hits[best] {
					best = system
				}
			}
		}
		for _, s := range p.art[set] {
			if p.dest != nil {
				if named := systemFor(set); named != "" {
					best = named
				}
				p.outputPicture(s, best, stemOf(s))
				continue
			}
			if best == "" || len(p.stems[best][stemOf(s)]) == 0 {
				p.keep(s, "A picture without a game")
				continue
			}
			p.move("art", s, "ROMS/"+best+"/images/"+path.Base(s.f.Path))
		}
	}
}

func sortedKeys[V any](m map[string]V) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

func (p *planner) save(s source, core, folder, rest string) {
	if stateName.MatchString(rest) {
		p.state(s, core, folder, rest)
		return
	}
	stem, suffix := cutBattery(path.Base(rest))
	if stem == "" || s.f.Size == 0 {
		p.keep(s, "Not a save this app knows")
		return
	}
	sub := path.Dir(rest)
	if sub == "." {
		sub = ""
	}
	p.saves = append(p.saves, found{s, core, folder, sub, stem, suffix})
}

var coreLine = regexp.MustCompile(`^\s*([A-Za-z0-9_-]+)(?:\["(.+)"\])?\.core=(\S+)`)

func (p *planner) readConfig(s source) error {
	b, err := s.f.read(p.card, listLimit)
	if err != nil {
		return err
	}
	readCoreChoices(p.config, b)
	p.keep(s, "Belongs to the old system")
	return nil
}

func readCoreChoices(config map[string]string, b []byte) {
	for _, line := range strings.Split(string(b), "\n") {
		if m := coreLine.FindStringSubmatch(line); m != nil {
			config[strings.ToLower(m[1])+"/"+m[2]] = m[3]
		}
	}
}

// A single question covers a console. If its games use different cores,
// do not display one name as if it applied to all of them.
func askAbout(ask map[string]Question, kind, system, core string) {
	q := ask[system]
	if q.Count == 0 {
		q = Question{Key: system, Kind: kind, Core: core}
	} else if coreName(q.Core) != coreName(core) {
		q.Core = ""
	}
	q.Count++
	ask[system] = q
}

// readable is the rule of the same name in import_os_saves.py: a file that birdOS's emulator
// reads as it is, whichever wrote it.
func (p *planner) readable(system, suffix string, s source, game Move) bool {
	if onlyOne[system] == suffix {
		return true
	}
	if suffix != ".srm" {
		return false
	}
	if system == "MD" {
		return s.f.Size <= 65536 && megaDriveMemory(game)
	}
	want := fitting[system]
	if !slices.Contains(want.sizes, fmt.Sprint(s.f.Size)) {
		return false
	}
	head := make([]byte, len(want.head))
	_, err := io.ReadFull(s.f.open(p.card), head)
	return err == nil && string(head) == want.head
}

// megaDriveMemory: does the cartridge say that it has plain battery memory, not a memory chip?
func megaDriveMemory(game Move) bool {
	rom := game.open()
	cartridge := func(name string) bool {
		return slices.Contains([]string{".md", ".gen", ".bin"}, strings.ToLower(path.Ext(name)))
	}
	if strings.EqualFold(path.Ext(game.To), ".zip") {
		at, ok := rom.(io.ReaderAt)
		if !ok {
			return false
		}
		archive, err := zip.NewReader(at, game.size) // its list and one header, not the game
		if err != nil {
			return false
		}
		rom = nil
		for _, f := range archive.File {
			if !cartridge(f.Name) {
				continue
			}
			in, err := f.Open()
			if err != nil || rom != nil {
				return false
			}
			defer in.Close()
			rom = in
		}
		if rom == nil {
			return false
		}
	} else if !cartridge(game.To) {
		return false
	}
	head := make([]byte, 0x200)
	_, err := io.ReadFull(rom, head)
	return err == nil && string(head[0x100:0x104]) == "SEGA" && string(head[0x1B0:0x1B2]) == "RA" && head[0x1B2] != 0xE8
}

// progress places battery saves by the rules of import_os_saves.py: exactly
// one game of that name, and written by the destination emulator or readable by it.
func (p *planner) progress() error {
	type one struct {
		source
		ours bool // written by the destination emulator
	}
	ask, wanted := map[string]Question{}, map[string][]one{}
	for _, f := range p.saves {
		var in []string
		if f.core != "" && f.system == "" {
			for _, system := range sortedKeys(p.base.cores) {
				if coreName(p.base.cores[system]) == coreName(f.core) || slices.Contains(plays[coreName(f.core)], system) {
					in = append(in, system)
				}
			}
			if in == nil {
				p.keep(f.source, "Saved with "+f.core+", which "+p.targetName()+" doesn't use")
				continue
			}
		} else {
			system := p.knownSystem(f.system)
			if _, ok := p.base.cores[system]; !ok {
				p.keep(f.source, p.targetName()+" can't take over saves of this console yet")
				continue
			}
			in = []string{system}
		}
		// MinUI names a save after the whole file: Game.gba.sav
		var games []int
		stem := safeName(f.stem)
		for _, system := range in {
			games = append(games, p.stems[system][stem]...)
			for _, i := range p.stems[system][strings.TrimSuffix(stem, path.Ext(stem))] {
				if path.Base(p.Moves[i].To) == stem {
					games = append(games, i)
				}
			}
		}
		games = p.boundGames(f, games)
		if strings.HasPrefix(strings.ToLower(f.f.Path), "muos/pickles/sram/") {
			games = slices.DeleteFunc(games, func(i int) bool {
				_, source, _ := strings.Cut(p.Moves[i].From, ":")
				return !strings.EqualFold(path.Dir(source), path.Join("ROMS", f.system, f.sub))
			})
		}
		if len(games) > 1 {
			games = slices.DeleteFunc(games, func(i int) bool {
				folder := strings.SplitN(p.Moves[i].To, "/", 3)[2]
				return !strings.EqualFold(strings.TrimSuffix(path.Dir(folder), "."), f.sub)
			})
		}
		if len(games) != 1 {
			p.keep(f.source, map[bool]string{true: "No game of this name", false: "More than one game has this name"}[len(games) == 0])
			continue
		}
		title := strings.TrimPrefix(p.Moves[games[0]].To, "ROMS/")
		system, file, _ := strings.Cut(title, "/")
		core, _ := p.targetCore(system, file)
		suffix := f.suffix
		if suffix == ".sav" {
			suffix = ".srm"
		}
		said := f.core
		if said == "" {
			said = p.config[strings.ToLower(f.system)+"/"+path.Base(file)]
		}
		if said == "" {
			said = p.config[strings.ToLower(f.system)+"/"]
		}
		if said == "" && p.System == "paperplane" && system == "GBA" {
			said = "gpSP"
		}
		if !p.readable(system, suffix, f.source, p.Moves[games[0]]) {
			if core == "" {
				p.keep(f.source, "The destination emulator is unknown and this save is not portable")
				continue
			}
			if said != "" && coreName(said) != coreName(core) {
				p.keep(f.source, "Saved with "+said+", "+p.targetName()+" uses "+core)
				continue
			}
			if said == "" {
				askAbout(ask, "core", system, core)
				if !p.answers.Cores[system] {
					p.keep(f.source, "Only safe if the old system used "+core+" too")
					continue
				}
			}
		}
		name := path.Base(title)
		to := "Saves/" + core + "_p2/" + title + "/" + strings.TrimSuffix(name, path.Ext(name)) + suffix
		if p.dest != nil {
			to = p.dest.path("saves", system, file, suffix)
			if to == "" {
				p.keep(f.source, "No known "+p.targetName()+" save path")
				continue
			}
		}
		ours := core != "" && (said == "" && p.answers.Cores[system] || said != "" && coreName(said) == coreName(core))
		wanted[to] = append(wanted[to], one{f.source, ours})
	}
	for _, to := range sortedKeys(wanted) {
		alike := func(all []one) bool {
			return len(all) < 2 || !slices.ContainsFunc(all[1:], func(o one) bool {
				return !same(all[0].f.open(p.card), o.f.open(p.card), all[0].f.Size == o.f.Size)
			})
		}
		all := wanted[to]
		if !alike(all) {
			// Our own emulator's goes on, as if the others weren't there. Else nobody can say which.
			ours := slices.DeleteFunc(slices.Clone(all), func(o one) bool { return !o.ours })
			if !alike(ours) {
				ours = nil
			}
			for _, o := range all {
				if !slices.Contains(ours, o) {
					p.keep(o.source, "Two different saves for this game")
				}
			}
			all = ours
		}
		for _, o := range all {
			if i := p.move("saves", o.source, to); i >= 0 && p.dest != nil && p.dest.name == "muos" {
				if err := p.pickleSum(i); err != nil {
					return err
				}
			}
		}
	}
	for _, system := range sortedKeys(ask) {
		q := ask[system]
		if p.answers.Cores[system] {
			q.Given = "yes"
		}
		p.Questions = append(p.Questions, q)
	}
	return nil
}

// resolve finds the game a list means. Lists use the path the old system saw,
// such as /mnt/union/ROMS/gb/Game.gb or ./Game.gb beside gamelist.xml.
func (p *planner) resolve(name, folder string) (string, bool) {
	name = strings.ToLower(strings.TrimSpace(strings.ReplaceAll(name, `\`, "/")))
	if rest, ok := strings.CutPrefix(name, "./"); ok && folder != "" {
		name = strings.ToLower(folder) + "/" + rest
	} else if i := strings.LastIndex(name, "/roms/"); i >= 0 {
		name = name[i+6:]
	} else {
		return "", false
	}
	i, ok := p.games[name]
	if !ok || !p.isGame(i) {
		return "", false
	}
	return "/storage/roms/" + strings.TrimPrefix(p.Moves[i].To, "ROMS/"), true
}

func (p *planner) readLists() error {
	collections := map[string][]string{"": nil} // "" is Favorites
	put := func(list, name, folder string, s source) {
		if p.dest != nil && !p.supportsList(list) {
			kind := "favorites"
			if list != "" {
				kind = "collections"
			}
			p.keep(source{s.v, &File{Path: s.f.Path + " > " + strings.TrimSpace(name)}}, p.targetName()+" has no supported "+kind)
			return
		}
		game, ok := p.resolve(name, folder)
		if !ok {
			p.keep(source{s.v, &File{Path: s.f.Path + " > " + strings.TrimSpace(name)}}, "In a list, but the game was not found")
			return
		}
		if !slices.Contains(collections[list], game) {
			collections[list] = append(collections[list], game)
		}
	}
	for _, l := range p.lists {
		b, err := l.f.read(p.card, listLimit)
		if err != nil {
			p.keep(l.source, "This list can't be read")
			continue
		}
		base := path.Base(l.f.Path)
		title := strings.TrimSuffix(base, path.Ext(base))
		switch l.what {
		case "birdlist":
			name := ""
			if l.f.Path != "Bird/state/favorites.txt" {
				name = title
			}
			for _, line := range lines(b) {
				put(name, line, "", l.source)
			}
		case "esgames":
			var list struct {
				Games []struct {
					Path     string `xml:"path"`
					Favorite string `xml:"favorite"`
				} `xml:"game"`
			}
			if err := xml.Unmarshal(b, &list); err != nil {
				p.keep(l.source, "This list can't be read")
				continue
			}
			for _, g := range list.Games {
				switch strings.ToLower(strings.TrimSpace(g.Favorite)) {
				case "true", "1":
					put("", g.Path, l.system, l.source)
				case "", "false", "0":
					continue
				default:
					entry := source{l.v, &File{Path: l.f.Path + " > " + strings.TrimSpace(g.Path)}}
					p.keep(entry, "Unrecognized favorite value in the game list")
				}
			}
		case "escollection":
			if !strings.HasPrefix(base, "custom-") {
				p.keep(l.source, "Belongs to the old system")
				continue
			}
			for _, line := range lines(b) {
				put(strings.TrimPrefix(title, "custom-"), line, "", l.source)
			}
		case "txtcollection":
			for _, line := range lines(b) {
				if strings.EqualFold(title, "Favorites") || strings.EqualFold(title, "Favourites") {
					title = ""
				}
				put(title, "/roms/"+strings.TrimPrefix(strings.TrimPrefix(line, "/"), "Roms/"), "", l.source)
			}
		case "mucollection": // one small file for each game, its path is a line of its own
			list := ""
			if d := path.Dir(l.rest); d != "." {
				list = strings.ReplaceAll(d, "/", " - ")
			}
			at := slices.IndexFunc(lines(b), func(x string) bool { return strings.Contains(strings.ToLower(x), "/roms/") })
			if at < 0 {
				p.keep(l.source, "This list can't be read")
				continue
			}
			put(list, lines(b)[at], "", l.source)
		case "lpl":
			var list struct {
				Items []struct {
					Path string `json:"path"`
				} `json:"items"`
			}
			if json.Unmarshal(b, &list) != nil {
				p.keep(l.source, "This list can't be read")
				continue
			}
			for _, g := range list.Items {
				put("", g.Path, "", l.source)
			}
		case "playlist":
			p.playlist(l.source, b)
		}
	}
	if p.dest != nil {
		return p.writeLists(collections)
	}
	for _, name := range sortedKeys(collections) {
		games := collections[name]
		if len(games) == 0 {
			continue
		}
		to, kind := "Bird/state/favorites.txt", "favorites"
		if name != "" {
			to, kind = "Bird/state/collections/"+safeName(name)+".txt", "collections"
		}
		p.textMove(kind, "lists on the old card", to, strings.Join(games, "\n")+"\n", games...)
	}
	return nil
}

func lines(b []byte) (out []string) {
	for _, l := range strings.Split(strings.TrimPrefix(string(b), "\ufeff"), "\n") {
		if l = strings.TrimSpace(l); l != "" {
			out = append(out, l)
		}
	}
	return
}

// playlist keeps a music list working when its songs moved apart from it.
func (p *planner) playlist(s source, b []byte) {
	me, ok := p.paths[strings.ToLower(s.f.Path)]
	if !ok {
		return
	}
	here := path.Dir(p.Moves[me].To)
	changed := false
	all := strings.Split(string(b), "\n")
	for n, line := range all {
		song := strings.TrimSpace(strings.TrimPrefix(line, "\ufeff"))
		if song == "" || song[0] == '#' || strings.Contains(song, "://") {
			continue
		}
		written := song
		song = strings.ReplaceAll(song, `\`, "/")
		at, found := -1, false
		if song[0] != '/' {
			at, found = lookup(p.paths, path.Join(path.Dir(s.f.Path), song))
		} else {
			// Drop the old mount point a folder at a time until it fits.
			for rest := song[1:]; !found && rest != ""; {
				at, found = lookup(p.paths, rest)
				_, rest, _ = strings.Cut(rest, "/")
			}
		}
		if !found {
			p.keep(source{s.v, &File{Path: s.f.Path + " > " + song}}, "In a playlist, but the song was not found")
			continue
		}
		if to := relative(here, p.Moves[at].To); to != written {
			all[n], changed = to, true
		}
	}
	if changed {
		text := strings.Join(all, "\n")
		m := &p.Moves[me]
		p.Bytes += int64(len(text)) - m.size
		m.size, m.open = int64(len(text)), func() io.Reader { return strings.NewReader(text) }
	}
}

func lookup(m map[string]int, key string) (int, bool) {
	i, ok := m[strings.ToLower(key)]
	return i, ok
}

func relative(from, to string) string {
	a, b := strings.Split(from, "/"), strings.Split(to, "/")
	for len(a) > 0 && len(b) > 1 && a[0] == b[0] {
		a, b = a[1:], b[1:]
	}
	return strings.Repeat("../", len(a)) + strings.Join(b, "/")
}
