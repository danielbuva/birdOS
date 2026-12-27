// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"encoding/json"
	"encoding/xml"
	"io"
	"path"
	"strings"
	"unicode/utf8"
)

// Only generated lists can be combined. Keep the destination's spelling,
// ordering and unknown metadata. If we cannot account for the old list or
// every new entry, leave it alone and report the incoming entries instead.
func combineList(name string, old, incoming []byte) []byte {
	if len(old)+len(incoming) > listLimit || !utf8.Valid(old) || bytes.IndexByte(old, 0) >= 0 {
		return nil
	}
	if len(old) == 0 {
		return incoming
	}
	switch path.Ext(name) {
	case ".xml":
		return combineES(old, incoming)
	case ".lpl":
		return combinePlaylist(old, incoming)
	case ".txt", ".cfg":
		out := bytes.Clone(old)
		have := map[string]bool{}
		for _, s := range lines(old) {
			if !strings.HasPrefix(s, "/") {
				return nil
			}
			have[s] = true
		}
		for _, s := range lines(incoming) {
			if !have[s] {
				if !bytes.HasSuffix(out, []byte("\n")) {
					out = append(out, '\n')
				}
				out = append(out, s...)
				out = append(out, '\n')
				have[s] = true
			}
		}
		return out
	}
	return nil
}

// RetroArch's playlist can also contain core choices, labels and a custom
// history. Append raw JSON items just inside the existing items array.
func combinePlaylist(old, incoming []byte) []byte {
	var list, extra struct {
		Items []json.RawMessage `json:"items"`
	}
	if json.Unmarshal(old, &list) != nil || list.Items == nil || json.Unmarshal(incoming, &extra) != nil {
		return nil
	}
	have := map[string]bool{}
	key := func(b []byte) string {
		var item struct {
			Path string `json:"path"`
		}
		if json.Unmarshal(b, &item) != nil {
			return ""
		}
		return item.Path
	}
	for _, item := range list.Items {
		have[key(item)] = true
	}
	if have[""] {
		return nil
	}
	var add []byte
	for _, item := range extra.Items {
		s := key(item)
		if s == "" {
			return nil
		}
		if !have[s] {
			if len(list.Items) > 0 || len(add) > 0 {
				add = append(add, ',')
			}
			add = append(add, '\n')
			add = append(add, item...)
			have[s] = true
		}
	}
	if len(add) == 0 {
		return old
	}
	// Decode the outer object to find its array, even when other keys
	// contain arrays or text that looks like a closing bracket.
	d := json.NewDecoder(bytes.NewReader(old))
	if tok, err := d.Token(); err != nil || tok != json.Delim('{') {
		return nil
	}
	var at int64
	for d.More() {
		k, err := d.Token()
		if err != nil {
			return nil
		}
		var raw json.RawMessage
		if d.Decode(&raw) != nil {
			return nil
		}
		if k == "items" {
			if at != 0 || len(raw) == 0 || raw[0] != '[' {
				return nil
			}
			at = d.InputOffset() - 1
		}
	}
	if at == 0 {
		return nil
	}
	out := append(bytes.Clone(old[:at]), add...)
	out = append(out, old[at:]...)
	if !json.Valid(out) {
		return nil
	}
	return out
}

// Keep every original game element intact except for adding a missing
// picture, adding a favorite or turning an explicit false into true.
func combineES(old, incoming []byte) []byte {
	var extra esList
	if xml.Unmarshal(incoming, &extra) != nil {
		return nil
	}
	want := map[string]esGame{}
	key := func(s string) string { return strings.TrimPrefix(strings.TrimSpace(s), "./") }
	for _, g := range extra.Games {
		k := key(g.Path)
		if k == "" || want[k].Path != "" {
			return nil
		}
		want[k] = g
	}
	var out bytes.Buffer
	var start int64
	d := xml.NewDecoder(bytes.NewReader(old))
	seen := map[string]bool{}
	root, closed := false, false
	for {
		at := d.InputOffset()
		tok, err := d.Token()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil
		}
		switch t := tok.(type) {
		case xml.StartElement:
			if !root {
				if t.Name.Space != "" || t.Name.Local != "gameList" {
					return nil
				}
				root = true
				continue
			}
			if closed {
				return nil
			}
			if t.Name.Local != "game" {
				if d.Skip() != nil {
					return nil
				}
				continue
			}
			var g esGame
			if d.DecodeElement(&g, &t) != nil {
				return nil
			}
			k := key(g.Path)
			if k == "" || seen[k] {
				return nil
			}
			seen[k] = true
			add, ok := want[k]
			if !ok {
				continue
			}
			delete(want, k)
			pic := add.Image != "" && g.Image == ""
			fav := add.Favorite && !g.Favorite
			if !pic && !fav {
				continue
			}
			end := d.InputOffset()
			game := old[at:end]
			i := bytes.LastIndex(game, []byte("</game>"))
			if i < 0 {
				return nil
			}
			out.Write(old[start:at])
			content := game[:i]
			if fav && bytes.Contains(content, []byte("<favorite")) {
				// Only change an ordinary false value. Do not edit through
				// comments, CDATA or fields belonging to other elements.
				var ok bool
				content, ok = markFavorite(content)
				if !ok {
					return nil
				}
				fav = false
			}
			out.Write(content)
			if fav {
				out.WriteString("<favorite>true</favorite>")
			}
			if pic {
				out.WriteString("<image>")
				if xml.EscapeText(&out, []byte(add.Image)) != nil {
					return nil
				}
				out.WriteString("</image>")
			}
			start = at + int64(i)
		case xml.EndElement:
			if !root || closed || t.Name.Local != "gameList" {
				return nil
			}
			closed = true
			empty := at == d.InputOffset()
			if empty {
				if at < 2 || string(old[at-2:at]) != "/>" {
					return nil
				}
				out.Write(old[start : at-2])
				out.WriteByte('>')
			} else {
				out.Write(old[start:at])
			}
			for _, g := range extra.Games {
				if _, ok := want[key(g.Path)]; !ok {
					continue
				}
				b, err := xml.Marshal(g)
				if err != nil {
					return nil
				}
				out.Write(b)
				out.WriteByte('\n')
			}
			if empty {
				out.WriteString("</gameList>")
			}
			start = at
		case xml.CharData:
			if len(bytes.TrimSpace(t)) != 0 {
				return nil
			}
		}
	}
	if !closed {
		return nil
	}
	out.Write(old[start:])
	// Reparse independently. Every requested game must be present and
	// every requested favorite marked, even with unusual source XML.
	var got esList
	if xml.Unmarshal(out.Bytes(), &got) != nil {
		return nil
	}
	all := map[string]esGame{}
	for _, g := range got.Games {
		all[key(g.Path)] = g
	}
	for _, g := range extra.Games {
		now, ok := all[key(g.Path)]
		if !ok || g.Favorite && !now.Favorite || g.Image != "" && now.Image == "" {
			return nil
		}
	}
	return out.Bytes()
}

func markFavorite(content []byte) ([]byte, bool) {
	d := xml.NewDecoder(bytes.NewReader(content))
	if _, err := d.Token(); err != nil {
		return nil, false
	}
	for {
		tok, err := d.Token()
		if err != nil {
			return nil, false
		}
		if t, ok := tok.(xml.StartElement); ok {
			at := d.InputOffset()
			if d.Skip() != nil {
				return nil, false
			}
			if t.Name.Local != "favorite" {
				continue
			}
			end := d.InputOffset() - int64(len("</favorite>"))
			if end < at {
				return nil, false
			}
			switch string(bytes.TrimSpace(content[at:end])) {
			case "0", "false":
				out := append(bytes.Clone(content[:at]), "true"...)
				out = append(out, content[end:]...)
				// Growing a list never releases clusters.
				for len(out) < len(content) {
					out = append(out, ' ')
				}
				return out, true
			}
			return nil, false
		}
	}
}

// Avoid treating a ROM, a save or a muOS configuration file as a list
// just because its name ends in .txt, .cfg or .xml.
func (p *Plan) combine(m *Move, r io.ReaderAt, f *File) (bool, error) {
	if len(m.entries) == 0 || f.Dir || f.Odd != "" || f.Path != m.To || m.size > listLimit || f.Size > listLimit-m.size {
		return false, nil
	}
	old, err := f.read(r, listLimit)
	if err != nil {
		return false, err
	}
	incoming, err := io.ReadAll(m.open())
	if err != nil {
		return false, err
	}
	b := combineList(m.To, old, incoming)
	if b == nil || len(b) < len(old) || len(b) > listLimit {
		return false, nil
	}
	if !bytes.Equal(b, old) {
		m.combine = true
		p.Combined = append(p.Combined, m.To)
		p.Bytes += int64(len(b)) - m.size
		m.open = func() io.Reader { return bytes.NewReader(b) }
		m.size = int64(len(b))
	}
	return true, nil
}
