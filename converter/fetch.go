// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"time"
)

// The release page. The program asks it for birdOS when the person wants
// that, and tells it nothing.
var pageAddress = "https://danielbuva.github.io/birdOS/"

// Offer is what the page has: site/catalog.json.
type Offer struct {
	Version  string `json:"version"`
	Download *struct {
		Release string `json:"release"`
		SHA256  string `json:"sha256"`
	} `json:"download"`
	Choices []struct {
		Part     string   `json:"part"`
		Covers   []string `json:"covers"`
		Requires []string `json:"requires"`
		Shared   []string `json:"shared"`
		ID       string   `json:"id"`
	} `json:"choices"`
	Hidden    []string `json:"hidden"`
	Emulators []struct {
		ID string `json:"id"`
	} `json:"emulators"`
	Looks map[string]struct {
		Name string `json:"name"`
	} `json:"looks"`

	menu struct {
		Roots, Rows  []menuRow
		Tiles, Fixed []string
		Homes        []string
		Controllers  []controller
	}
	presets    []preset
	everywhere []string // on every card, so a link that names one says nothing
}

type menuRow struct {
	ID string `json:"id"`
}

type preset struct {
	ID      string   `json:"id"`
	Options []string `json:"options"`
}

// needs of a choice. The last ones are UNDER in site/build.js.
func (o *Offer) needs(id string) []string {
	var out []string
	for _, c := range o.Choices {
		if c.ID == id {
			out = c.Requires
		}
	}
	if under := map[string]string{"port-compat": "portmaster", "scummvm-cjk": "scummvm", "scummvm-ultima": "scummvm"}[id]; under != "" {
		out = append(slices.Clone(out), under)
	}
	return out
}

var errChangedPage = errors.New("the birdOS page has changed. Get the newest installer")

func init() {
	if a := os.Getenv("BIRD_PAGE"); a != "" {
		pageAddress = a
	}
}

var client = &http.Client{Timeout: 20 * time.Minute}

func fetch(name string, limit int64, tries int) ([]byte, error) {
	var err error
	for try := range tries {
		time.Sleep(time.Duration(try) * 2 * time.Second)
		var r *http.Response
		if r, err = client.Get(pageAddress + name); err != nil {
			err = errors.New("the birdOS page can't be reached. Check your connection")
			continue
		}
		var b []byte
		b, err = io.ReadAll(io.LimitReader(r.Body, limit+1))
		r.Body.Close()
		switch {
		case r.StatusCode != 200:
			err = fmt.Errorf("the birdOS page has no %s (%d)", name, r.StatusCode)
			if r.StatusCode < 500 && r.StatusCode != 429 {
				return nil, err
			}
		case err == nil && int64(len(b)) > limit:
			return nil, fmt.Errorf("%s is too large", name)
		case err == nil:
			return b, nil
		}
	}
	return nil, err
}

func offered() (*Offer, error) {
	b, err := fetch("catalog.json", 8*mib, 1)
	if err != nil {
		return nil, err
	}
	var c struct {
		Offer   Offer    `json:"offer"`
		Presets []preset `json:"presets"`
		Options []struct {
			ID     string `json:"id"`
			Status string `json:"status"`
		} `json:"options"`
		Menu struct {
			Roots       []menuRow    `json:"roots"`
			Rows        []menuRow    `json:"rows"`
			Tiles       []string     `json:"tiles"`
			Fixed       []string     `json:"fixed"`
			Homes       []string     `json:"homes"`
			Controllers []controller `json:"controllers"`
		} `json:"menu"`
	}
	if err := json.Unmarshal(b, &c); err != nil {
		return nil, errChangedPage
	}
	o := &c.Offer
	o.presets = c.Presets
	o.menu.Roots, o.menu.Rows, o.menu.Tiles, o.menu.Fixed = c.Menu.Roots, c.Menu.Rows, c.Menu.Tiles, c.Menu.Fixed
	o.menu.Homes, o.menu.Controllers = c.Menu.Homes, c.Menu.Controllers
	for _, x := range c.Menu.Controllers {
		if len(x.Styles) == 0 {
			return nil, errChangedPage
		}
	}
	for _, x := range c.Options {
		if x.Status == "supported" || x.Status == "untested" {
			o.everywhere = append(o.everywhere, x.ID)
		}
	}
	for _, x := range o.Emulators {
		o.everywhere = append(o.everywhere, x.ID)
	}
	return o, nil
}

type controller struct { // the first style is its usual one
	ID     string   `json:"id"`
	Styles []string `json:"styles"`
}

type spot struct { // of one pack in the image
	Entries []int64  `json:"entries"`
	Bits    [3]int64 `json:"bits"`
	Lines   []string `json:"lines"` // of an app in the card's list
}

// cardPlan is card.json: a finished image in pieces. site/compose.js puts
// them together in a browser, compose does the same here.
type cardPlan struct {
	Schema    int    `json:"schema"`
	Name      string `json:"name"`
	Raw       int64  `json:"raw"`
	Choices   [2]int64
	Tiles     [2]int64
	Language  [2]int64
	List      [2]int64
	Look      [2]int64
	Home      [2]int64
	Buttons   [2]int64
	Letters   [2]int64
	Packs     map[string]spot
	Apps      map[string]spot
	Languages map[string]spot
	Parts     []struct {
		File   string `json:"file"`
		Bytes  int64  `json:"bytes"`
		SHA256 string `json:"sha256"`
		Raw    int64  `json:"raw"`
		At     *int64 `json:"at"`
		Pack   string `json:"pack"`
	}
}

// compose fetches the wanted parts and writes one .img.gz.
func compose(p *cardPlan, b *Build, read func(string, int64) ([]byte, error), out io.Writer, progress Progress) error {
	packs := map[string]spot{}
	for prefix, all := range map[string]map[string]spot{"": p.Packs, "app:": p.Apps, "lang:": p.Languages} {
		for id, x := range all {
			packs[prefix+id] = x
		}
	}
	parts, texts, err := b.texts(p)
	if err != nil {
		return err
	}
	var all, done, raw int64
	for _, x := range p.Parts {
		if x.Pack == "" || slices.Contains(parts, x.Pack) {
			all += x.Bytes
		}
		raw += x.Raw
	}
	if raw != p.Raw {
		return errors.New("the card plan is damaged")
	}
	pack := func(r io.Reader) error {
		z := gzip.NewWriter(out)
		if _, err := io.Copy(z, r); err != nil {
			return err
		}
		return z.Close()
	}
	for _, x := range p.Parts {
		if x.Pack != "" && !slices.Contains(parts, x.Pack) {
			if err := pack(io.LimitReader(zeros{}, x.Raw)); err != nil {
				return err
			}
			continue
		}
		if !partName.MatchString(x.File) {
			return errors.New("the card plan is damaged")
		}
		b, err := read(x.File, x.Bytes)
		if err != nil {
			return err
		}
		if sum := sha256.Sum256(b); hex.EncodeToString(sum[:]) != x.SHA256 {
			return fmt.Errorf("%s arrived damaged. Try again", x.File)
		}
		if x.At == nil {
			if _, err := out.Write(b); err != nil {
				return err
			}
		} else {
			at, end := *x.At, *x.At+int64(len(b))
			in := func(o int64) bool { return o >= at && o < end }
			for id, y := range packs {
				if slices.Contains(parts, id) {
					continue
				}
				for _, o := range y.Entries {
					if in(o) {
						b[o-at] &= 0x7f // exFAT's mark for a removed file
					}
				}
				for bit := y.Bits[1]; bit < y.Bits[1]+y.Bits[2]; bit++ {
					if o := y.Bits[0] + bit>>3; in(o) {
						b[o-at] &^= 1 << (bit & 7)
					}
				}
			}
			for place, text := range texts {
				if place[1] == 0 || !in(place[0]) {
					continue
				}
				if place[0]+place[1] > end {
					return errors.New("the card plan is damaged")
				}
				if int64(len(text)) > place[1] {
					return errors.New("too many choices for the card")
				}
				room := b[place[0]-at:][:place[1]]
				copy(room, bytes.Repeat([]byte(" "), len(room)))
				copy(room, text)
				room[len(room)-1] = '\n'
			}
			if err := pack(bytes.NewReader(b)); err != nil {
				return err
			}
		}
		if done += x.Bytes; progress != nil {
			if err := progress(done, all); err != nil {
				return err
			}
		}
	}
	return nil
}

var partName = regexp.MustCompile(`^[0-9]{1,5}\.(gz|bin)$`)

type zeros struct{}

func (zeros) Read(p []byte) (int, error) { clear(p); return len(p), nil }

// getImage puts this birdOS into a folder and returns the file.
// One that is already there from before is taken again.
func getImage(o *Offer, b *Build, folder string, progress Progress) (string, error) {
	if o.Download == nil {
		return "", errors.New("birdOS can't be downloaded yet")
	}
	raw, err := fetch("card/card.json", 16*mib, 3)
	if err != nil {
		return "", err
	}
	if sum := sha256.Sum256(raw); !strings.EqualFold(hex.EncodeToString(sum[:]), o.Download.SHA256) {
		return "", errors.New("the birdOS page is just being changed. Try again in a few minutes")
	}
	var p cardPlan
	if err := json.Unmarshal(raw, &p); err != nil || p.Schema != 1 || p.Name != o.Download.Release {
		return "", errChangedPage
	}
	chosen, texts, err := b.texts(&p)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(fmt.Appendf(raw, "%q %q %q %q %q %q %q %q", chosen, texts[&p.Choices], texts[&p.Tiles], texts[&p.Language], texts[&p.Look],
		texts[&p.Home], texts[&p.Buttons], texts[&p.Letters]))
	name := filepath.Join(folder, fmt.Sprintf("birdOS-%s-%x.img.gz", safeName(o.Version), sum[:4]))
	if _, err := os.Stat(name); err == nil {
		return name, nil
	}
	var need int64 = 64 * mib
	for _, x := range p.Parts {
		need += x.Bytes
	}
	if free := freeSpace(folder); free >= 0 && free < need {
		return "", fmt.Errorf("birdOS needs up to %s, and there is room for %s", human(need), human(free))
	}
	f, err := os.CreateTemp(folder, ".bird-get-")
	if err != nil {
		return "", err
	}
	defer func() { f.Close(); os.Remove(f.Name()) }()
	if err := compose(&p, b, func(n string, size int64) ([]byte, error) { return fetch("card/"+n, size, 3) }, f, progress); err != nil {
		return "", err
	}
	if err := f.Sync(); err != nil {
		return "", err
	}
	if err := f.Close(); err != nil {
		return "", err
	}
	return name, os.Rename(f.Name(), name)
}
