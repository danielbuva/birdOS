// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"fmt"
	"io"
	"path"
	"slices"
	"strings"
)

// Use birdOS folder IDs as the common language of the existing planner.
// Match games, saves, pictures and lists before spelling paths for the target.
type targetConsole struct {
	folder, core string
	exts         []string
}
type destination struct {
	name     string
	consoles map[string]targetConsole
	paths    map[string]string
	config   map[string]string // choices on this initialized card, never shared between jobs
}

var destinations = map[string]*destination{}

func outputRow(system, what, where string) bool {
	key, isPath := strings.CutPrefix(what, "to-")
	if what != "console" && !isPath {
		return false
	}
	d := destinations[system]
	if d == nil {
		d = &destination{name: system, consoles: map[string]targetConsole{}, paths: map[string]string{}}
		destinations[system] = d
	}
	if isPath {
		d.paths[key] = where
		return true
	}
	f := strings.Fields(where)
	if len(f) < 3 {
		panic("bad console in layouts.tsv: " + where)
	}
	if f[1] == "-" {
		f[1] = f[0]
	}
	if f[2] == "-" {
		f[2] = ""
	}
	d.consoles[f[0]] = targetConsole{f[1], f[2], f[3:]}
	return true
}

func (d *destination) cores() map[string]string {
	out := map[string]string{}
	for system, c := range d.consoles {
		out[system] = c.core
	}
	return out
}

func (d *destination) accepts(system, ext string) bool {
	c, ok := d.consoles[system]
	return ok && (len(c.exts) == 0 && systems[system] != nil && slices.Contains(systems[system].exts, ext) || slices.Contains(c.exts, ext))
}

// rest is the game's original path below its console, including subfolders.
func (d *destination) path(kind, system, rest, ext string) string {
	pattern := d.paths[kind]
	if pattern == "" {
		return ""
	}
	c := d.consoles[system]
	folder := c.folder
	name := path.Base(rest)
	stem := strings.TrimSuffix(name, path.Ext(name))
	if d.name == "baseos" && kind == "saves" {
		if ext == ".srm" {
			ext = ".sav"
		} else if ext != ".rtc" {
			return ""
		}
	}
	if d.name == "baseos" && kind == "art" && ext != ".png" {
		return ""
	}
	if d.name == "paperplane" {
		switch strings.ToLower(path.Ext(rest)) {
		case ".wsc", ".pc2":
			if system == "WS" {
				folder = "wonderswancolor"
			}
		case ".ngc", ".ngpc", ".npc":
			if system == "NGP" {
				folder = "ngpc"
			}
		}
	}
	return path.Clean(strings.NewReplacer("{label}", d.paths["name-"+system], "{folder}", folder, "{core}", c.core, "{system}", system, "{rest}", rest,
		"{dir}", path.Dir(rest), "{name}", name, "{stem}", stem, "{ext}", ext).Replace(pattern))
}

func (p *planner) targetName() string {
	if p.dest != nil {
		return systemNames[p.dest.name]
	}
	return "birdOS"
}

func (p *planner) knownSystem(folder string) string {
	if s := systemFor(folder); s != "" {
		return s
	}
	if d := destinations[dataSystem(p.System)]; d != nil {
		for _, s := range sortedKeys(d.consoles) {
			if strings.EqualFold(d.consoles[s].folder, folder) {
				return s
			}
		}
	}
	return p.answers.Folders[folder]
}

// birdOS progress lives below a whole ROM name, including its extension.
// A shared name, a second player's path or an unrecognised owner isn't a
// license to put that file into the first player's slot on another system.
func (p *planner) fromBird(s source) {
	root, rest, _ := strings.Cut(s.f.Path, "/")
	switch root {
	case "Saves", "States":
		owner, tail, ok := strings.Cut(rest, "/")
		core, _, versioned := strings.Cut(owner, "_p2")
		if versioned {
			rest = tail
		} else if systemFor(owner) != "" {
			core = ""
		} else if ok && len(plays[coreName(owner)]) > 0 {
			rest = tail
		} else {
			ok = false
		}
		sys, tail, _ := strings.Cut(rest, "/")
		game, filename := path.Split(tail)
		game = strings.TrimSuffix(game, "/")
		if !ok || p.knownSystem(sys) == "" || game == "" || strings.Contains(path.Base(game), "@") {
			p.keep(s, "No single game or player can be identified for this file")
			return
		}
		sub := path.Dir(game)
		if root == "States" {
			p.state(s, core, sys, path.Join(sub, filename))
		} else {
			p.save(s, core, sys, path.Join(sub, filename))
		}
	case "Bird":
		if rest == "state/favorites.txt" || strings.HasPrefix(rest, "state/collections/") && strings.HasSuffix(rest, ".txt") {
			p.lists = append(p.lists, listed{s, match{what: "birdlist"}})
			return
		}
		p.keep(s, "Belongs to birdOS")
	default:
		p.keep(s, "No known "+p.targetName()+" folder for this file")
	}
}

// Unlike a plain Game.srm, these birdOS paths also identify the folder
// and extension. Never attach an orphan to a lookalike in another folder.
func (p *planner) boundGames(f found, games []int) []int {
	if p.System != "birdos" || (!strings.HasPrefix(f.f.Path, "Saves/") && !strings.HasPrefix(f.f.Path, "States/")) {
		return games
	}
	title := path.Join("ROMS", f.system, f.sub, path.Base(path.Dir(f.f.Path)))
	return slices.DeleteFunc(slices.Clone(games), func(i int) bool {
		return !strings.EqualFold(p.Moves[i].To, title)
	})
}

func (p *planner) outputGame(s source, system, folder, rest string) bool {
	if strings.EqualFold(rest, "gamelist.xml") {
		p.lists = append(p.lists, listed{s, match{what: "esgames", system: folder}})
		p.keep(s, "Only supported entries in the old game list can move")
		return true
	}
	if _, ok := p.dest.consoles[system]; !ok {
		p.keep(s, "No known "+p.targetName()+" folder for "+system)
		return true
	}
	dir := strings.ToLower(path.Base(path.Dir(rest)))
	ext := strings.ToLower(path.Ext(rest))
	switch dir {
	case ".media", ".res", "imgs", "images", "boxart", "downloaded_images":
		if ext == ".png" || ext == ".jpg" || ext == ".jpeg" {
			p.art[system] = append(p.art[system], s)
		} else {
			p.keep(s, "Unknown picture format")
		}
		return true
	}
	if systems[system] != nil && slices.Contains(systems[system].exts, ext) && !p.dest.accepts(system, ext) {
		p.keep(s, p.targetName()+" does not list "+ext+" for "+system)
		return true
	}
	return false
}

func (p *planner) outputPicture(s source, system, stem string) {
	stem = strings.TrimSuffix(stem, "-image")
	if systems[system] != nil && slices.Contains(systems[system].exts, strings.ToLower(path.Ext(stem))) {
		stem = strings.TrimSuffix(stem, path.Ext(stem))
	}
	hits := p.stems[system][stem]
	if len(hits) != 1 {
		p.keep(s, "No single game matches this picture")
		return
	}
	rest := strings.TrimPrefix(p.Moves[hits[0]].To, "ROMS/"+system+"/")
	ext := strings.ToLower(path.Ext(s.f.Path))
	if p.dest.name == "paperplane" && ext == ".jpeg" {
		ext = ".jpg"
	}
	to := p.dest.path("art", system, rest, ext)
	if to == "" {
		p.keep(s, "No supported "+p.targetName()+" folder or format for this picture")
		return
	}
	p.move("art", s, to)
}

// All names have been resolved. The old paths are no longer needed to
// look up a save or a list entry. Check for collisions after spelling them.
func (p *planner) render() {
	moves := p.Moves
	p.Moves = nil
	p.Counts = map[string]int{"twice": p.Counts["twice"]}
	p.Bytes = 0
	p.taken = map[string]int{}
	for _, m := range moves {
		_, tail, _ := strings.Cut(m.To, "/")
		sys, rest, _ := strings.Cut(tail, "/")
		switch m.Kind {
		case "games":
			m.To = p.dest.path("games", sys, rest, "")
			if !p.dest.accepts(sys, strings.ToLower(path.Ext(rest))) {
				m.Kind = "extras"
			}
		case "bios", "screenshots", "ports":
			m.To = p.dest.path(m.Kind, "", rest, "")
		case "art", "saves", "states", "favorites", "collections", "lists", "checksums":
			// Already rendered with the matched game.
		default:
			m.To = ""
		}
		why := ""
		if m.To == "" {
			why = "No known " + p.targetName() + " location for " + m.Kind
		}
		if _, exists := p.taken[strings.ToLower(m.To)]; exists {
			why = "Another file already goes to " + m.To
		}
		if why != "" {
			p.skipped(m, why)
			continue
		}
		p.add(m)
	}
}

func (p *Plan) remove(m Move, reason string) {
	p.Counts[m.Kind]--
	p.Bytes -= m.size
	p.skipped(m, reason)
}

func (p *Plan) skipped(m Move, reason string) {
	k := Kept{Path: m.From, Why: reason, Size: m.size}
	if m.Kind == "saves" || m.Kind == "states" {
		k.Kind = strings.TrimSuffix(m.Kind, "s")
	}
	p.Kept = append(p.Kept, k)
	for _, title := range m.entries {
		p.Details = append(p.Details, Kept{Path: m.From + " > " + title, Why: reason})
	}
}

// Extra detail for aggregate rows, unreadable partitions and ignored files.
// Keep the compact summary for older callers.
func (p *Plan) account(c *Contents) {
	seen := map[string]bool{}
	for _, m := range p.Moves {
		seen[m.From] = true
	}
	for _, k := range p.Kept {
		seen[k.Path] = true
	}
	for _, k := range p.Details {
		seen[k.Path] = true
	}
	if c.Table != "" && !seen["Whole card"] {
		p.Details = append(p.Details, Kept{Path: "Whole card", Why: c.Table, Size: c.Size})
	}
	for _, v := range c.Volumes {
		prefix := fmt.Sprintf("%d:", v.Number)
		if v.Bad != "" {
			if !seen[prefix+"(the whole volume)"] && !seen[prefix+" whole volume"] {
				p.Details = append(p.Details, Kept{Path: prefix + " whole volume", Why: v.Bad, Size: v.Span.Len})
			}
			continue
		}
		why := "Only supported list entries can move. The backup keeps the original list and its metadata"
		for _, k := range p.Kept {
			if k.N > 0 && strings.HasPrefix(k.Path, prefix) {
				why = k.Why
				break
			}
		}
		for i := range v.Files {
			f := &v.Files[i]
			if f.Dir || f.Path == upcaseName || seen[prefix+f.Path] {
				continue
			}
			reason := why
			if junk(f.Path) {
				reason = "Computer or filesystem housekeeping file"
			}
			p.Details = append(p.Details, Kept{Path: prefix + f.Path, Why: reason, Size: f.Size})
		}
	}
}

func dataSystem(target string) string {
	if target == "rocknix-ddr3" || target == "rocknix-ddr4" {
		return "rocknix"
	}
	if target == "minui" {
		return "baseos"
	}
	return target
}

// Knulli and ROCKNIX allow both console defaults and per-game overrides.
// Read the same configuration rows on both sides of the transfer. Never
// use birdOS's defaults to settle a conflict on the new system.
func (d *destination) configured(r io.ReaderAt, v *Volume) (*destination, error) {
	copyOf := *d
	copyOf.config = map[string]string{}
	for _, row := range rules {
		if row.system != d.name || row.what != "config" {
			continue
		}
		name := strings.Join(row.path, "/")
		for i := range v.Files {
			f := &v.Files[i]
			if f.Dir || f.Odd != "" || !strings.EqualFold(f.Path, name) {
				continue
			}
			text, err := f.read(r, listLimit)
			if err != nil {
				return nil, err
			}
			readCoreChoices(copyOf.config, text)
		}
	}
	return &copyOf, nil
}

func (p *planner) targetCore(system, file string) (string, bool) {
	core, known := p.base.cores[system]
	if !known || p.dest == nil || len(p.dest.config) == 0 {
		return core, known
	}
	prefix := strings.ToLower(p.dest.consoles[system].folder) + "/"
	for _, key := range []string{file, path.Base(file), ""} {
		if selected, ok := p.dest.config[prefix+key]; ok {
			if slices.Contains(plays[coreName(selected)], system) {
				return selected, true
			}
			return "", true // e.g. automatic selection
		}
	}
	return core, known
}

func (d *destination) planFiles(c *Contents, from io.ReaderAt, answers Answers) (*Plan, error) {
	b := &baseImage{dest: d, cores: d.cores()}
	p, err := makePlan(c, from, b, answers)
	if err != nil {
		return nil, err
	}
	p.account(c)
	return p, nil
}
