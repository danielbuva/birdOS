// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"path"
	"slices"
	"strings"
)

// File names alone say nothing about the serialization format. A matching
// core name is necessary when known, and still needs a build confirmation.
func (p *planner) state(s source, core, system, rest string) {
	if core == "" && system == "" {
		first, tail, _ := strings.Cut(rest, "/")
		if strings.EqualFold(first, "roms") {
			first, tail, _ = strings.Cut(tail, "/")
		}
		if p.System == "muos" {
			core = first
		} else {
			system = first
		}
		rest = tail
	}
	name := path.Base(rest)
	at := stateName.FindStringIndex(name)
	if at == nil || at[0] == 0 || !strings.HasPrefix(strings.ToLower(name[at[0]:]), ".state") || s.f.Size == 0 {
		p.keep(s, whyState)
		return
	}
	p.states = append(p.states, found{s, core, system, path.Dir(rest), name[:at[0]], name[at[0]:]})
}

func (p *planner) stateMoves() {
	ask := map[string]int{}
	for _, f := range p.states {
		system := p.knownSystem(f.system)
		if system == "" && f.core != "" {
			for _, id := range sortedKeys(p.stems) {
				if (slices.Contains(plays[coreName(f.core)], id) || coreName(f.core) == coreName(p.base.cores[id])) && len(p.stems[id][f.stem]) > 0 {
					if system != "" {
						system = ""
						break
					}
					system = id
				}
			}
		}
		games := p.boundGames(f, p.stems[system][safeName(f.stem)])
		if len(games) != 1 {
			p.keep(f.source, "No single game matches this save state")
			continue
		}
		file := strings.TrimPrefix(p.Moves[games[0]].To, "ROMS/"+system+"/")
		core, known := p.base.cores[system]
		old := f.core
		if old == "" {
			old = p.config[strings.ToLower(f.system)+"/"+path.Base(file)]
		}
		if old == "" {
			old = p.config[strings.ToLower(f.system)+"/"]
		}
		if old == "" && p.System == "paperplane" {
			old = destinations["paperplane"].consoles[system].core
		}
		if !known || old != "" && core != "" && coreName(core) != coreName(old) {
			p.keep(f.source, "Save states require the same emulator and build")
			continue
		}
		to := ""
		if p.dest == nil {
			version := "1"
			if core == "mupen64plus_next" {
				version = "2"
			}
			to = path.Join("States", core+"_p2_s"+version, system, file, safeName(f.stem)+f.suffix)
		} else {
			to = p.dest.path("states", system, file, f.suffix)
		}
		if to == "" {
			p.keep(f.source, "No supported save state folder for "+p.targetName())
			continue
		}
		ask[system]++
		if !p.answers.Builds[system] {
			p.keep(f.source, whyState)
			continue
		}
		p.move("states", f.source, to)
	}
	for _, system := range sortedKeys(ask) {
		q := Question{Key: system, Kind: "build", Count: ask[system], Core: p.base.cores[system]}
		if p.answers.Builds[system] {
			q.Given = "yes"
		}
		p.States = append(p.States, q)
	}
}
