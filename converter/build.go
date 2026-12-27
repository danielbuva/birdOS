// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

// Build is what a person chose on the release page, read from its link or its
// short code by the same rules as site/build.js and site/code.js.
type Build struct {
	Parts []string `json:"parts"` // optional parts of the image
	Apps  []string `json:"apps"`  // apps and looks
	Look  string   `json:"look"`  // the one it starts with
	Langs []string `json:"langs"`
	Start string   `json:"start"`
	Tiles []string `json:"tiles"`
	Hide  []string `json:"hide"`
	// Words for files of the card, "" for the usual one: what Home shows, the
	// controller whose buttons are drawn, and how.
	Home    string `json:"home"`
	Buttons string `json:"buttons"`
	Letters string `json:"letters"`

	Name string   `json:"name"`
	Gone []string `json:"gone"` // asked for, and not offered any more
}

const codeLetters = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

// Codes is site/codes.json.
type Codes struct {
	Presets, Roots, Items []string
}

var errCode = errors.New("this code has a mistake in it. Look at it again")

// decode turns a code into the link's text.
func (c *Codes) decode(code string) (string, error) {
	var v []int
	for _, r := range strings.NewReplacer("O", "0", "I", "1", "L", "1", "-", "", " ", "").Replace(strings.ToUpper(code)) {
		n := strings.IndexRune(codeLetters, r)
		if n < 0 {
			return "", errCode
		}
		v = append(v, n)
	}
	if len(v) < 3 {
		return "", errCode
	}
	end, v := v[len(v)-2:], v[:len(v)-2]
	sum := 7
	for _, n := range v {
		sum = (sum*33 + n + 1) % 1021
	}
	if sum != end[0]*32+end[1] || v[0] >= len(c.Presets) {
		return "", errCode
	}
	q := map[string][]string{"p": {c.Presets[v[0]]}}
	for i := 1; i < len(v); i += 2 {
		if i+1 == len(v) {
			return "", errCode
		}
		n := v[i]*32 + v[i+1]
		if n == 1023 {
			if i+2 == len(v) || i+3+v[i+2] != len(v) {
				return "", errCode
			}
			for _, r := range v[i+3:] {
				if r >= len(c.Roots) {
					return "", errCode
				}
				q["tiles"] = append(q["tiles"], c.Roots[r])
			}
			break
		}
		if n >= len(c.Items) {
			// A list from before the code: the page has a newer one.
			return "", errors.New("this code is newer than the installer knows. Try again in a few minutes")
		}
		key, id, _ := strings.Cut(c.Items[n], " ")
		q[key] = append(q[key], id)
		if more := map[string]string{"look": "apps", "start": "lang"}[key]; more != "" {
			q[more] = append(q[more], id)
		}
	}
	var out []string
	for _, k := range sortedKeys(q) {
		out = append(out, k+"="+strings.Join(q[k], ","))
	}
	return strings.Join(out, "&"), nil
}

var asCode = regexp.MustCompile(`(?i)^[0-9a-z]{1,4}([- ]?[0-9a-z]{1,4})*$`)

// read takes a link, its part after the #, or a code.
func (o *Offer) read(text string) (*Build, error) {
	text = strings.TrimSpace(text)
	if _, hash, ok := strings.Cut(text, "#"); ok {
		text = hash
	} else if !strings.Contains(text, "=") {
		if !asCode.MatchString(text) {
			return nil, errCode
		}
		raw, err := fetch("codes.json", mib, 2)
		if err != nil {
			return nil, err
		}
		var codes Codes
		if json.Unmarshal(raw, &codes) != nil {
			return nil, errChangedPage
		}
		if text, err = codes.decode(text); err != nil {
			return nil, err
		}
	}
	q, err := url.ParseQuery(text)
	if err != nil {
		return nil, errors.New("this link is not complete. Copy it again")
	}
	list := func(k string) []string {
		return slices.DeleteFunc(strings.Split(q.Get(k), ","), func(s string) bool { return s == "" })
	}
	b := &Build{Tiles: slices.Clone(o.menu.Tiles), Name: cleanName(q.Get("name"))}
	id := q.Get("p")
	if id == "" {
		id = "standard"
	}
	at := slices.IndexFunc(o.presets, func(p preset) bool { return p.ID == id })
	if at < 0 {
		return nil, errors.New("this link has no build in it. Copy it again")
	}

	choice, alias := map[string]int{}, map[string]string{}
	for i, c := range o.Choices {
		if !slices.Contains(o.Hidden, c.ID) {
			choice[c.ID] = i
			for _, x := range c.Covers {
				alias[x] = c.ID
			}
		}
	}
	on := map[string]bool{}
	var add func(string)
	add = func(id string) {
		if _, ok := choice[id]; !ok || on[id] {
			return
		}
		on[id] = true
		for _, r := range o.needs(id) {
			add(r)
		}
	}
	var remove func(string)
	remove = func(id string) {
		if !on[id] {
			return
		}
		delete(on, id)
		for other := range choice {
			if slices.Contains(o.needs(other), id) {
				remove(other)
			}
		}
	}
	for c := range choice {
		// A preset has a choice without what the choice needs, as on the page.
		if slices.ContainsFunc(o.presets[at].Options, func(x string) bool { return alias[x] == c }) {
			on[c] = true
		}
	}
	fixed := map[string]bool{}
	for _, x := range o.everywhere {
		fixed[x] = true
	}
	known := func(k string) (out []string) {
		ids := list(k)
		for _, i := range ids {
			_, own := choice[i]
			part := alias[i]
			switch {
			case slices.Contains(o.Hidden, i):
				if k == "add" {
					b.Gone = append(b.Gone, i)
				}
			case fixed[i] && part == "" && !own:
			case part != "" && part != i && k == "del" && slices.ContainsFunc(o.Choices[choice[part]].Covers, func(c string) bool { return !slices.Contains(ids, c) }):
			case part != "":
				out = append(out, part)
			case own:
				out = append(out, i)
			default:
				b.Gone = append(b.Gone, i)
			}
		}
		return
	}
	for _, i := range known("add") {
		add(i)
	}
	for _, i := range known("del") {
		remove(i)
	}
	for _, c := range o.Choices {
		if on[c.ID] {
			b.Parts = append(append(b.Parts, c.Part), c.Shared...)
		}
	}

	if tiles := list("tiles"); len(tiles) > 0 {
		if len(tiles) < 2 || len(tiles) > 18 || slices.ContainsFunc(o.menu.Fixed, func(t string) bool { return !slices.Contains(tiles, t) }) {
			return nil, errors.New("this link has a Home that can't be read. Copy it again")
		}
		for i, t := range tiles {
			if slices.Contains(tiles[:i], t) || !slices.ContainsFunc(o.menu.Roots, func(r menuRow) bool { return r.ID == t }) {
				return nil, errors.New("this link has a Home that can't be read. Copy it again")
			}
		}
		b.Tiles = tiles
	}
	b.Apps, b.Langs = sorted(list("apps")), sorted(list("lang"))
	if slices.Contains(b.Apps, q.Get("look")) {
		b.Look = q.Get("look")
	}
	if slices.Contains(b.Langs, q.Get("start")) {
		b.Start = q.Get("start")
	}
	if h := q.Get("home"); slices.Contains(o.menu.Homes, h) {
		b.Home = h
	}
	if all := o.menu.Controllers; len(all) > 0 {
		at := max(0, slices.IndexFunc(all, func(c controller) bool { return c.ID == q.Get("buttons") }))
		if at > 0 {
			b.Buttons = all[at].ID
		}
		if b.Letters = q.Get("letters"); !slices.Contains(all[at].Styles, b.Letters) {
			b.Letters = all[at].Styles[0]
		}
		if b.Letters == "plain" {
			b.Letters = ""
		}
	}
	hide := list("hide")
	if slices.ContainsFunc(b.Apps, func(a string) bool { _, look := o.Looks[a]; return look }) {
		hide = slices.DeleteFunc(hide, func(h string) bool { return h == "menu-manage-appearance" })
	}
	for _, r := range o.menu.Rows {
		if slices.Contains(hide, r.ID) && !slices.ContainsFunc(o.menu.Rows, func(x menuRow) bool {
			return slices.Contains(hide, x.ID) && strings.HasPrefix(r.ID, x.ID+"-")
		}) {
			b.Hide = append(b.Hide, r.ID)
		}
	}
	return b, nil
}

func sorted(s []string) []string {
	slices.Sort(s)
	return slices.Compact(s)
}

var unwanted = regexp.MustCompile("[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069]")

func cleanName(n string) string {
	r := []rune(strings.TrimSpace(unwanted.ReplaceAllString(n, "")))
	return string(r[:min(len(r), 24)])
}

// with adds what the files of a card need.
func (b *Build) with(needs []Need) *Build {
	out := *b
	out.Parts = slices.Clone(b.Parts)
	for _, n := range needs {
		if !slices.Contains(out.Parts, n.Part) {
			out.Parts = append(out.Parts, n.Part)
		}
	}
	return &out
}

// told is a build in words for the window.
func (o *Offer) told(b *Build) any {
	var apps map[string]struct {
		Name string `json:"name"`
		Menu string `json:"menu"`
	}
	if raw, err := fetch("apps.json", 4*mib, 2); err == nil {
		json.Unmarshal(raw, &apps)
	}
	out := struct {
		*Build
		Look   string   `json:"look"`
		Apps   []string `json:"apps"`
		Preset string   `json:"preset"`
	}{Build: b, Look: apps[b.Look].Name, Apps: []string{}, Preset: "your own"}
	for _, a := range b.Apps {
		if x := apps[a]; x.Name != "" && a != b.Look {
			out.Apps = append(out.Apps, x.Name)
		}
	}
	for _, p := range o.presets {
		if q, err := o.read("p=" + p.ID); err == nil && slices.Equal(q.Parts, b.Parts) {
			out.Preset = presetNames[p.ID]
			break
		}
	}
	return out
}

var presetNames = map[string]string{"ultra-minimal": "Minimal", "minimal": "Minimal", "standard": "Standard", "full": "Full"} // NAMES in site/build.js

func program() string {
	p, _ := os.Executable()
	return p
}

// named finds the code in the program's own name. The page can offer the
// installer as "birdOS Installer 21BN-3", so nothing has to be typed.
func named(path string) string {
	for ; ; path = filepath.Dir(path) { // on a Mac the name is on the .app around it
		if m := inName.FindStringSubmatch(filepath.Base(path)); m != nil {
			return m[1]
		}
		if path == filepath.Dir(path) {
			return ""
		}
	}
}

// A browser adds " (1)" to a name that is taken, and Safari or Finder " 2".
var inName = regexp.MustCompile(`(?i)^birdOS[ -]Installer[ -]([0-9A-HJKMNP-TV-Z]{1,4}(?:-[0-9A-HJKMNP-TV-Z]{1,4})*)(?: ?\(\d+\)| \d+)?(?:\.exe|\.app)?$`)

// texts are what the build writes into the image, and its pieces.
func (b *Build) texts(p *cardPlan) (chosen []string, texts map[*[2]int64]string, err error) {
	choices := "bird-choices 1\n"
	for _, id := range sortedKeys(p.Packs) {
		if slices.Contains(b.Parts, id) {
			chosen = append(chosen, id)
		} else {
			choices += "-"
		}
		choices += id + "\n"
	}
	for _, r := range b.Hide {
		choices += "-" + r + "\n"
	}
	texts = map[*[2]int64]string{&p.Choices: choices, &p.Tiles: strings.Join(b.Tiles, " ") + "\n", &p.Language: "", &p.Look: "",
		&p.Home: b.Home, &p.Buttons: b.Buttons, &p.Letters: b.Letters}
	if len(p.Languages) > 0 {
		for _, l := range b.Langs {
			if _, ok := p.Languages[l]; ok {
				chosen = append(chosen, "lang:"+l)
				if l == b.Start {
					texts[&p.Language] = l
				}
			}
		}
	}
	lines := []string{}
	rows, apps := 0, 0
	for _, a := range b.Apps {
		x, ok := p.Apps[a]
		if !ok {
			continue
		}
		if a == b.Look {
			texts[&p.Look] = a
		}
		chosen, lines = append(chosen, "app:"+a), append(lines, x.Lines...)
		apps++
	}
	for _, l := range lines {
		if strings.HasPrefix(l, "row") {
			rows++
		}
	}
	full := errors.New("too many apps and looks for one card")
	if max(rows, apps) > 128 {
		return nil, nil, full
	}
	if p.List[1] > 0 {
		list, end := "bird-apps 1\n"+strings.Join(append(lines, "pad\t"), "\n"), fmt.Sprintf("\nend\t%d\n", len(lines)+1)
		if len(list)+len(end) > int(p.List[1]) {
			return nil, nil, full
		}
		texts[&p.List] = list + strings.Repeat(" ", max(0, int(p.List[1])-len(list)-len(end))) + end
	}
	return chosen, texts, nil
}
