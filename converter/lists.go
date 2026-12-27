// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"encoding/json"
	"encoding/xml"
	"fmt"
	"hash/fnv"
	"io"
	"path"
	"strings"
	"time"
)

func (p *planner) supportsList(name string) bool {
	if name == "" {
		return p.dest.paths["favorites"] != ""
	}
	return p.dest.paths["collections"] != ""
}

func (p *planner) textMove(kind, from, to, text string, entries ...string) {
	m := Move{Kind: kind, From: from, To: to, size: int64(len(text)), time: time.Now(), open: func() io.Reader { return strings.NewReader(text) }, entries: entries}
	if _, ok := p.taken[strings.ToLower(to)]; ok {
		p.skipped(m, "Another file already goes to "+to)
		return
	}
	p.add(m)
}

func (p *planner) targetGame(title string) (system, rest, to string) {
	system, rest, _ = strings.Cut(strings.TrimPrefix(title, "/storage/roms/"), "/")
	to = p.dest.path("games", system, rest, "")
	return
}

// Knulli and ROCKNIX store the favorite on a game in the system's
// gamelist.xml. Use relative paths, also for pictures next to the game.
type esGame struct {
	XMLName  xml.Name `xml:"game"`
	Path     string   `xml:"path"`
	Name     string   `xml:"name"`
	Favorite bool     `xml:"favorite,omitempty"`
	Image    string   `xml:"image,omitempty"`
}
type esList struct {
	XMLName xml.Name `xml:"gameList"`
	Games   []esGame `xml:"game"`
}

func (p *planner) esLists(favorites []string) error {
	fav := map[string]bool{}
	for _, title := range favorites {
		fav[title] = true
	}
	lists := map[string]*esList{}
	for i, m := range p.Moves {
		if m.Kind != "games" || !p.isGame(i) {
			continue
		}
		title := "/storage/roms/" + strings.TrimPrefix(m.To, "ROMS/")
		system, rest, to := p.targetGame(title)
		list := p.dest.path("favorites", system, rest, "")
		if lists[list] == nil {
			lists[list] = &esList{}
		}
		name := path.Base(rest)
		game := esGame{Path: "./" + strings.TrimPrefix(to, path.Dir(list)+"/"), Name: strings.TrimSuffix(name, path.Ext(name)), Favorite: fav[title]}
		for _, ext := range []string{".png", ".jpg", ".jpeg"} {
			pic := p.dest.path("art", system, rest, ext)
			if _, ok := p.taken[strings.ToLower(pic)]; ok {
				game.Image = "./" + strings.TrimPrefix(pic, path.Dir(list)+"/")
				break
			}
		}
		lists[list].Games = append(lists[list].Games, game)
	}
	for _, to := range sortedKeys(lists) {
		list := lists[to]
		var entries []string
		for _, game := range list.Games {
			if game.Favorite {
				entries = append(entries, "Favorite "+game.Path)
			}
			if game.Image != "" {
				entries = append(entries, "Picture for "+game.Path)
			}
		}
		if len(entries) == 0 {
			continue
		}
		text, err := xml.MarshalIndent(list, "", "  ")
		if err != nil {
			return err
		}
		p.textMove("lists", "Game list for "+path.Dir(to), to, xml.Header+string(text)+"\n", entries...)
	}
	return nil
}

func (p *planner) writeLists(collections map[string][]string) error {
	d := p.dest
	if d.name == "knulli" || d.name == "rocknix" {
		if err := p.esLists(collections[""]); err != nil {
			return err
		}
	}
	for _, list := range sortedKeys(collections) {
		games := collections[list]
		if len(games) == 0 {
			continue
		}
		kind, from := "favorites", "Favorites"
		if list != "" {
			kind, from = "collections", "Collection "+list
		}
		var lines []string
		for _, title := range games {
			_, _, to := p.targetGame(title)
			switch d.name {
			case "knulli":
				lines = append(lines, "/userdata/"+to)
			case "rocknix":
				lines = append(lines, "/storage/"+to)
			case "baseos":
				lines = append(lines, "/"+to)
			case "stock":
				lines = append(lines, "/mnt/mmc/"+to)
			case "muos":
				full := "/mnt/union/" + to
				stem := strings.TrimSuffix(path.Base(to), path.Ext(to))
				h := fnv.New32a()
				io.WriteString(h, full)
				name := fmt.Sprintf("%s-%08X.cfg", stem, h.Sum32())
				dir := strings.TrimPrefix(path.Dir(to), "ROMS/")
				p.textMove(kind, from+" > "+title, path.Join(d.paths[kind], safeName(list), name), full+"\n"+dir+"\n"+stem)
			default:
				return fmt.Errorf("unsupported list destination %s", d.name)
			}
		}
		switch d.name {
		case "knulli", "rocknix":
			if list != "" {
				p.textMove(kind, from, path.Join(d.paths[kind], "custom-"+safeName(list)+".cfg"), strings.Join(lines, "\n")+"\n", lines...)
			}
		case "baseos":
			name := d.paths[kind]
			if list != "" {
				name = path.Join(name, safeName(list)+".txt")
			}
			p.textMove(kind, from, name, strings.Join(lines, "\n")+"\n", lines...)
		case "stock":
			items := make([]map[string]string, 0, len(lines))
			for _, line := range lines {
				items = append(items, map[string]string{"path": line, "label": strings.TrimSuffix(path.Base(line), path.Ext(line)), "core_path": "DETECT", "core_name": "DETECT", "crc32": "00000000|crc", "db_name": ""})
			}
			text, err := json.MarshalIndent(map[string]any{"version": "1.5", "items": items}, "", "  ")
			if err != nil {
				return err
			}
			p.textMove(kind, from, d.paths[kind], string(text)+"\n", lines...)
		}
	}
	return nil
}
