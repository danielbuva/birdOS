// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	_ "embed"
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

var (
	rules   []rule
	order   []string // systems in the order they are tried
	systems = map[string]*kind{}
	media   = map[string]*kind{}
	folders = map[string]string{} // any name, lower case, to a system folder
	shelves = map[string]string{} // the same for media
	cores   = map[string]string{}
	routes  = map[string]string{} // extensions only one system uses
)

func table(text string, fields int, use func([]string)) {
	for _, line := range strings.Split(text, "\n") {
		if f := strings.Split(line, "\t"); len(f) == fields && line[0] != '#' {
			use(f)
		}
	}
}

func init() {
	table(layoutsText, 3, func(f []string) {
		rules = append(rules, rule{f[0], f[1], strings.Split(f[2], "/")})
		if f[1] == "is" {
			rules[len(rules)-1].path = strings.Split(f[2], ",")
			if !slices.Contains(order, f[0]) {
				order = append(order, f[0])
			}
		}
	})
	owners := map[string][]string{}
	table(namesText, 4, func(f []string) {
		k := &kind{f[1], strings.Fields(f[2])}
		to := folders
		switch f[0] {
		case "core":
			cores[f[3]] = f[1]
			return
		case "media":
			to, media[f[1]] = shelves, k
		default:
			systems[f[1]] = k
			for _, e := range k.exts {
				if f[1] != "SGB" && e != ".png" && e != ".sh" {
					owners[e] = append(owners[e], f[1])
				}
			}
		}
		to[strings.ToLower(f[1])] = f[1]
		for _, a := range strings.Split(f[3], "|") {
			if a != "" {
				to[a] = f[1]
			}
		}
	})
	for e, o := range owners {
		if len(o) == 1 {
			routes[e] = o[0]
		}
	}
}

var tag = regexp.MustCompile(`^(.*?)\s*\(([^()]+)\)$`)

// systemFor finds birdOS's folder for another system's, "" when unsure.
func systemFor(folder string) string {
	name := strings.ToLower(strings.TrimSpace(folder))
	if s := folders[name]; s != "" {
		return s
	}
	if m := tag.FindStringSubmatch(name); m != nil { // MinUI: Game Boy (GB)
		if s := folders[m[2]]; s != "" {
			return s
		}
		return folders[m[1]]
	}
	if _, after, ok := strings.Cut(name, " - "); ok { // No-Intro: Nintendo - Game Boy
		return folders[after]
	}
	return ""
}

type match struct {
	what, system, media, core, set, rest string
}

// place finds the row for a path on a card of this system.
func place(system, path string) (match, bool) {
	parts := strings.Split(path, "/")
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
				return m, true
			}
			if i >= len(parts) {
				continue next
			}
			switch p {
			case "{system}":
				m.system = parts[i]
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
