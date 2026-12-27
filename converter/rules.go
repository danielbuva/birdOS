// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	_ "embed"
	"path"
	"regexp"
	"slices"
	"strings"
)

//go:embed layouts.tsv
var layoutsText string

//go:embed names.tsv
var namesText string

type rule struct {
	system, what string
	path         []string
}

type kind struct { // a system folder or a media folder of birdOS
	name string
	exts []string
}

type option struct{ part, id, name string } // of birdOS, which a card can leave out

var (
	rules   []rule
	order   []string // systems in the order they are tried
	systems = map[string]*kind{}
	media   = map[string]*kind{}
	folders = map[string]string{} // any name, lower case, to a system folder
	shelves = map[string]string{} // the same for media
	cores   = map[string]string{}
	plays   = map[string][]string{} // an emulator to the game folders it can play
	fitting = map[string]fit{}      // game folder to the saves any emulator reads
	onlyOne = map[string]string{}   // game folder to the ending only one emulator writes
	routes  = map[string]string{}   // extensions only one system uses
	needs   = map[string]option{}   // folders that work only with a part of birdOS
	called  = map[string]string{}   // system folder to what people call the console
	starts  = map[string]string{}   // game folder to RetroArch core, when no image says it
	makers  *regexp.Regexp          // "Nintendo - ", in front of a console's name
)

func table(text string, fields int, use func([]string)) {
	for _, line := range strings.Split(strings.ReplaceAll(text, "\r", ""), "\n") {
		if f := strings.Split(line, "\t"); len(f) == fields && line[0] != '#' {
			use(f)
		}
	}
}

func init() {
	table(layoutsText, 3, func(f []string) {
		if outputRow(f[0], f[1], f[2]) {
			return
		}
		rules = append(rules, rule{f[0], f[1], strings.Split(f[2], "/")})
		if f[1] == "is" {
			rules[len(rules)-1].path = strings.Split(f[2], ",")
			if !slices.Contains(order, f[0]) {
				order = append(order, f[0])
			}
		}
	})
	table(namesText, 4, func(f []string) {
		k := &kind{f[1], strings.Fields(f[2])}
		to := folders
		switch f[0] {
		case "core":
			cores[f[3]] = f[1]
			return
		case "route":
			for _, e := range k.exts {
				routes[e] = f[1]
			}
			return
		case "part":
			for _, d := range k.exts {
				id, name, _ := strings.Cut(f[3], "|")
				needs[d] = option{f[1], id, name}
			}
			return
		case "plays":
			plays[f[1]] = k.exts
			return
		case "fits":
			fitting[f[1]] = fit{k.exts, f[3]}
			return
		case "only":
			onlyOne[f[1]] = f[2]
			return
		case "called":
			called[f[1]] = f[3]
			return
		case "starts":
			starts[f[1]] = f[3]
			return
		case "makers":
			makers = regexp.MustCompile(f[3])
			return
		case "media":
			to, media[f[1]] = shelves, k
		default:
			systems[f[1]] = k
		}
		to[strings.ToLower(f[1])] = f[1]
		for _, a := range strings.Split(f[3], "|") {
			if a != "" {
				to[a] = f[1]
			}
		}
	})
}

var tag = regexp.MustCompile(`\(([^()]+)\)$`)

// systemFor finds birdOS's folder for another system's, "" when unsure. It
// answers like system_for in bird-library-index.py; a test compares them.
func systemFor(folder string) string {
	name := strings.ReplaceAll(strings.ToLower(strings.TrimSpace(folder)), "e\u0301", "é") // macOS
	if s := folders[name]; s != "" {
		return s
	}
	if m := tag.FindStringSubmatch(name); m != nil { // MinUI: Game Boy (GB)
		if s := folders[m[1]]; s != "" {
			return s
		}
	}
	return folders[makers.ReplaceAllString(name, "")] // No-Intro: Nintendo - Game Boy
}

type match struct {
	what, system, media, core, set, rest string
}

// place finds the row for a path on a card of this system.
func place(system, name string) (match, bool) {
	parts := strings.Split(name, "/")
next:
	for _, r := range rules {
		if r.what == "is" || r.system != system && r.system != "any" {
			continue
		}
		m := match{what: r.what}
		for i, p := range r.path {
			if p == "{rest}" {
				if i >= len(parts) {
					continue next
				}
				m.rest = strings.Join(parts[i:], "/")
				if m.what == "stray" && !stray(m.rest) {
					continue next
				}
				return m, true
			}
			if i >= len(parts) {
				continue next
			}
			switch p {
			case "{system}":
				m.system = parts[i]
			case "{known}":
				if m.system = parts[i]; systemFor(m.system) == "" {
					continue next
				}
			case "{core}":
				m.core = parts[i]
			case "{set}":
				m.set = parts[i]
			case "{media}":
				if m.media = shelves[strings.ToLower(parts[i])]; m.media == "" {
					continue next
				}
				// Music and Audiobooks both end in LISTEN: keep them apart.
				if m.set = parts[i]; strings.EqualFold(m.set, m.media) {
					m.set = ""
				}
			default:
				if !strings.EqualFold(p, parts[i]) {
					continue next
				}
			}
		}
		if len(parts) == len(r.path) {
			return m, true
		}
	}
	return match{}, false
}

// stray says whether a file at the top of a card is surely a game. README.md
// is no Mega Drive game, a .crt is more often a certificate, and boot.img, setup.exe
// and the like lie on any card.
func stray(name string) bool {
	e := strings.ToLower(path.Ext(name))
	switch e {
	case ".md", ".crt", ".img", ".exe", ".pak", ".hex", ".cmd", ".p":
		return false
	}
	return !strings.Contains(name, "/") && routes[e] != ""
}

var stateName = regexp.MustCompile(`(?i)\.(state([0-9]+|\.auto)?|ss[0-9]+|dss|ppst)(\.png)?$`)

var battery = []string{".srm", ".rtc", ".flash", ".eep", ".eeprom", ".sav"}

func cutBattery(name string) (stem, suffix string) {
	for _, s := range battery {
		if len(name) > len(s) && strings.EqualFold(name[len(name)-len(s):], s) {
			return name[:len(name)-len(s)], s
		}
	}
	return "", ""
}

// fit is the size of the cartridge's memory and how the file begins.
type fit struct {
	sizes []string
	head  string
}

func coreName(name string) string {
	name = strings.Map(func(r rune) rune {
		if r >= 'a' && r <= 'z' || r >= '0' && r <= '9' {
			return r
		}
		return -1
	}, strings.ToLower(name))
	name = strings.TrimSuffix(name, "libretro")
	if c := cores[name]; c != "" {
		return c
	}
	return name
}

// junk is what computers leave behind on cards. Nobody misses it.
func junk(path string) bool {
	for _, p := range strings.Split(path, "/") {
		switch strings.ToLower(p) {
		case ".ds_store", "thumbs.db", "desktop.ini", "system volume information", ".spotlight-v100", ".trashes",
			".fseventsd", "$recycle.bin", "lost+found", ".trash-1000", ".stfolder":
			return true
		}
		if strings.HasPrefix(p, "._") {
			return true
		}
	}
	return false
}
