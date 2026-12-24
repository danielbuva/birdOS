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
		ID       string   `json:"id"`
	} `json:"choices"`
	standard []string
	tiles    string
}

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
		Offer   Offer `json:"offer"`
		Presets []struct {
			ID      string   `json:"id"`
			Options []string `json:"options"`
		} `json:"presets"`
		Menu struct {
			Tiles []string `json:"tiles"`
		} `json:"menu"`
	}
	if err := json.Unmarshal(b, &c); err != nil {
		return nil, errors.New("the birdOS page has changed. Get the newest converter")
	}
	c.Offer.tiles = strings.Join(c.Menu.Tiles, " ")
	for _, p := range c.Presets {
		if p.ID == "standard" {
			c.Offer.standard = p.Options
		}
	}
	return &c.Offer, nil
}

// parts are what the page's own Standard card has, and what the files need.
func (o *Offer) parts(needs []Need) []string {
	var ids, out []string
	for _, c := range o.Choices {
		if slices.ContainsFunc(needs, func(n Need) bool { return n.Part == c.Part }) ||
			slices.ContainsFunc(c.Covers, func(x string) bool { return slices.Contains(o.standard, x) }) {
			ids = append(append(ids, c.ID), c.Requires...)
		}
	}
	for _, c := range o.Choices {
		if slices.Contains(ids, c.ID) {
			out = append(out, c.Part)
		}
	}
	return out
}

type spot struct { // of one pack in the image
	Entries []int64  `json:"entries"`
	Bits    [3]int64 `json:"bits"`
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
func compose(p *cardPlan, parts []string, tiles string, read func(string, int64) ([]byte, error), out io.Writer, progress Progress) error {
	packs := map[string]spot{}
	for prefix, all := range map[string]map[string]spot{"": p.Packs, "app:": p.Apps, "lang:": p.Languages} {
		for id, x := range all {
			packs[prefix+id] = x
		}
	}
	for _, id := range parts {
		if _, ok := p.Packs[id]; !ok {
			return fmt.Errorf("%s isn't in this version", id)
		}
	}
	choices := "bird-choices 1\n"
	for _, id := range sortedKeys(p.Packs) {
		if !slices.Contains(parts, id) {
			choices += "-"
		}
		choices += id + "\n"
	}
	texts := []struct {
		at   [2]int64
		text string
	}{{p.Choices, choices}, {p.Tiles, tiles + "\n"}, {p.Language, ""}, {p.Look, ""}}
	if p.List[1] > 0 {
		end := "\nend\t2\n"
		list := "bird-apps 1\npad\t"
		texts = append(texts, struct {
			at   [2]int64
			text string
		}{p.List, list + strings.Repeat(" ", max(0, int(p.List[1])-len(list)-len(end))) + end})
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
			for _, t := range texts {
				if t.at[1] == 0 || !in(t.at[0]) {
					continue
				}
				if int64(len(t.text)) > t.at[1] || t.at[0]+t.at[1] > end {
					return errors.New("the card plan is damaged")
				}
				room := b[t.at[0]-at:][:t.at[1]]
				copy(room, bytes.Repeat([]byte(" "), len(room)))
				copy(room, t.text)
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

// getImage puts birdOS with these parts into a folder and returns the file.
// One that is already there from before is taken again.
func getImage(o *Offer, parts []string, folder string, progress Progress) (string, error) {
	if o.Download == nil {
		return "", errors.New("birdOS can't be downloaded yet")
	}
	b, err := fetch("card/card.json", 16*mib, 3)
	if err != nil {
		return "", err
	}
	if sum := sha256.Sum256(b); !strings.EqualFold(hex.EncodeToString(sum[:]), o.Download.SHA256) {
		return "", errors.New("the birdOS page is just being changed. Try again in a few minutes")
	}
	var p cardPlan
	if err := json.Unmarshal(b, &p); err != nil || p.Schema != 1 || p.Name != o.Download.Release {
		return "", errors.New("the birdOS page has changed. Get the newest converter")
	}
	parts = slices.DeleteFunc(slices.Clone(parts), func(id string) bool { _, ok := p.Packs[id]; return !ok })
	sum := sha256.Sum256(append(b, strings.Join(parts, " ")...))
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
	if err := compose(&p, parts, o.tiles, func(n string, size int64) ([]byte, error) { return fetch("card/"+n, size, 3) }, f, progress); err != nil {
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
