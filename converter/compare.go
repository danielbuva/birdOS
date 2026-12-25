// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"crypto/sha256"
	"errors"
	"fmt"
	"io"
	"os"
	"slices"
	"strings"
)

// compareCard holds a card against its backup, file by file, and writes the
// result beside the backup. It returns how many files are not the same.
func compareCard(card Card, b *Backup, report string, say func(string) Progress) (int, error) {
	was, err := look(b, b.Size)
	if err != nil {
		return 0, err
	}
	now, err := look(card, card.Size())
	if err != nil {
		return 0, err
	}
	type pair struct {
		name     string
		old, new *File
	}
	var pairs []pair
	var lines []string
	bad, all, done := 0, int64(0), int64(0)
	differs := func(what, name string) {
		bad++
		lines = append(lines, what+"\t"+name)
	}
	if was.Table != now.Table {
		differs("differs", "the partition table: "+now.Table)
	}
	for _, v := range was.Volumes {
		at := slices.IndexFunc(now.Volumes, func(n *Volume) bool { return n.Number == v.Number })
		if at < 0 {
			differs("missing", fmt.Sprintf("%d: the whole volume", v.Number))
			continue
		}
		n := now.Volumes[at]
		if n.Span != v.Span || n.Kind != v.Kind || n.Bad != v.Bad {
			differs("differs", fmt.Sprintf("%d: the volume, %s %s", v.Number, n.Kind, n.Bad))
		}
		if v.Bad != "" { // no files to compare, so all of it counts as one
			whole := func(s Span) *File { return &File{Size: s.Len, Spans: []Span{s}} }
			pairs = append(pairs, pair{fmt.Sprintf("%d: the whole volume", v.Number), whole(v.Span), whole(n.Span)})
			continue
		}
		files := map[string]*File{}
		for i := range n.Files {
			files[n.Files[i].Path] = &n.Files[i]
		}
		for i := range v.Files {
			f := &v.Files[i]
			pairs = append(pairs, pair{source{v, f}.String(), f, files[f.Path]})
			delete(files, f.Path)
		}
		for _, path := range sortedKeys(files) {
			why := ""
			if junk(path) {
				why = " (left by a computer)"
			}
			differs("new", source{n, files[path]}.String()+why)
		}
	}
	start := func(p pair) int64 {
		if p.new == nil || len(p.new.Spans) == 0 {
			return 0
		}
		return p.new.Spans[0].Off
	}
	slices.SortStableFunc(pairs, func(a, b pair) int { // in the order of the card, for speed
		return int(min(1, max(-1, start(a)-start(b))))
	})
	for _, p := range pairs {
		all += p.old.Size
	}
	hash := func(f *File, r io.ReaderAt) (string, error) {
		h := sha256.New()
		n, err := io.CopyBuffer(struct{ io.Writer }{h}, struct{ io.Reader }{f.open(r)}, make([]byte, piece))
		if err == nil && n != f.Size {
			err = io.ErrUnexpectedEOF
		}
		return fmt.Sprintf("%x", h.Sum(nil)), err
	}
	progress, same := say("compare files"), 0
	for _, p := range pairs {
		done += p.old.Size
		if err := progress(done, all); err != nil {
			return 0, err
		}
		if p.new == nil {
			differs("missing", p.name)
			continue
		}
		if p.old.Dir != p.new.Dir || p.old.Size != p.new.Size || p.old.Odd != p.new.Odd {
			differs("differs", fmt.Sprintf("%s\t%d bytes, now %d", p.name, p.old.Size, p.new.Size))
			continue
		}
		if p.old.Dir {
			continue
		}
		if p.old.Odd != "" && p.old.Spans == nil && p.old.Data == nil {
			same++
			lines = append(lines, "same\t"+p.name+"\t"+p.old.Odd)
			continue
		}
		a, err := hash(p.old, b)
		if err != nil {
			return 0, fmt.Errorf("%s in the backup: %w", p.name, err)
		}
		c, err := hash(p.new, card)
		switch {
		case err != nil:
			differs("differs", p.name+"\tcan't be read: "+err.Error())
		case a != c:
			differs("differs", p.name+"\t"+a+", now "+c)
		case !p.old.Time.Equal(p.new.Time):
			differs("differs", p.name+"\tonly its time")
		default:
			same++
			lines = append(lines, fmt.Sprintf("same\t%s\t%d\t%s", p.name, p.old.Size, a))
		}
	}
	// Differences first.
	slices.SortStableFunc(lines, func(a, b string) int {
		rank := func(s string) int {
			if strings.HasPrefix(s, "same") {
				return 1
			}
			return 0
		}
		return rank(a) - rank(b)
	})
	// And what no file shows: loaders, partition tables, folders.
	bytes := "Every byte that was backed up is the same.\r\n"
	if err := b.verify(card, say("compare")); errors.Is(err, errChanged) {
		bytes = "Some bytes outside or inside these files are not the same.\r\n"
		bad = max(bad, 1)
	} else if err != nil {
		return 0, err
	}
	text := fmt.Sprintf("Backup %s, %s.\r\n%d files are the same, %d things are not.\r\n%s\r\n%s\r\n",
		b.ID, b.System, same, bad, bytes, strings.Join(lines, "\r\n"))
	return bad, os.WriteFile(report, []byte(text), 0o600)
}

func compareWith(card Card, backup, report string, say func(string) Progress) error {
	b, err := openBackup(backup)
	if err != nil {
		return err
	}
	defer b.Close()
	bad, err := compareCard(card, b, report, say)
	if err == nil && bad > 0 {
		err = fmt.Errorf("%d things on the card are not as in the backup. See %s", bad, report)
	}
	return err
}
