// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"time"
)

// Two cards: the old one is only read and stays as it is, and birdOS goes on
// another one with the files. With one reader the files wait on the computer
// in between, in a file that is made like a backup but holds only what the
// plan read and what moves. It can't put a card back, so it has its own
// beginning and end, and reading a place it does not hold is an error.
const moveMagic = "BIRDMOV1"
const moveEnding = ".birdmove"

// Moving is what the second half has to know about the first.
type Moving struct {
	Need    int64    `json:"need"` // the smallest card
	Files   int      `json:"files"`
	Image   string   `json:"image"`
	Sum     string   `json:"sum"`
	Answers Answers  `json:"answers"`
	Names   []string `json:"names,omitempty"`   // of files that moved, to know the old card by
	Volumes []int    `json:"volumes,omitempty"` // that held them
	Plain   []string `json:"plain,omitempty"`   // what the image itself has in those
}

// recorder remembers what was read from a card.
type recorder struct {
	io.ReaderAt
	mu    sync.Mutex
	spans []Span
}

func (r *recorder) ReadAt(p []byte, off int64) (int, error) {
	n, err := r.ReaderAt.ReadAt(p, off)
	r.mu.Lock()
	defer r.mu.Unlock()
	r.spans = add(r.spans, off, int64(n))
	if len(r.spans) > 1<<16 {
		r.spans = merge(r.spans)
	}
	return n, err
}

// wanted is every place the plan and its files need.
func (r *recorder) wanted(p *Plan) []Span {
	all := append([]Span{{0, sector}}, r.spans...)
	for _, m := range p.Moves {
		all = append(all, m.spans...)
	}
	return near(merge(all))
}

var errNothing = errors.New("with these choices there is nothing to move to another card")

// moveOff copies what moves from the old card into the file j.Backup.
func (j Job) moveOff(card Card, say func(string) Progress) (*Plan, *Moving, error) {
	if j.foreign() || j.Source != "" || j.Unsaved || j.Answers.Fresh {
		return nil, nil, errors.New("only files for birdOS can move to another card")
	}
	if j.Backup == "" || sameFile(j.Card, j.Backup) || sameFile(j.Card, j.Image) || sameFile(j.Backup, j.Image) {
		return nil, nil, errors.New("choose separate files for the card, image and copy")
	}
	if err := apart(j.Card, j.Backup, j.Image); err != nil {
		return nil, nil, err
	}
	if id, err := recoveryMark(card); err != nil {
		return nil, nil, err
	} else if id != "" {
		return nil, nil, errors.New("this card is half converted. Finish it or put its backup back first")
	}
	base, err := j.openBase(card.Size())
	if err != nil {
		return nil, nil, err
	}
	defer base.Close()
	rec := &recorder{ReaderAt: card}
	plan, need, err := j.moving(rec, card.Size(), base)
	if err != nil {
		return nil, nil, err
	}
	spans := rec.wanted(plan)
	if err = moveRoom(j.Backup, total(spans)); err != nil {
		return nil, nil, err
	}
	image, err := filepath.Abs(j.Image)
	if err != nil {
		return nil, nil, err
	}
	m := &Moving{Need: need, Files: len(plan.Moves), Image: image, Sum: base.sum, Answers: j.Answers, Names: plan.names(), Volumes: plan.volumes()}
	if m.Plain, err = base.names(m.Volumes); err != nil {
		return nil, nil, err
	}
	if err = makeBackup(card, spans, Header{System: plan.System, Size: card.Size(), Moving: m}, j.Backup, say("copy")); err != nil {
		return nil, nil, err
	}
	if err = j.moveChecked(plan, base, say); err != nil {
		os.Remove(j.Backup)
		return nil, nil, err
	}
	return plan, m, nil
}

// moving plans what moves, and how large a card that needs.
func (j Job) moving(from io.ReaderAt, size int64, base *baseImage) (*Plan, int64, error) {
	c, err := look(from, size)
	if err != nil {
		return nil, 0, err
	}
	plan, err := j.plan(c, from, base)
	if err != nil {
		return nil, 0, err
	}
	v, err := newData(base, plan, Note{When: time.Now()}, size)
	if err != nil && err != errFull {
		return nil, 0, err
	}
	plan.stay()
	if len(plan.Moves) == 0 {
		return nil, 0, errNothing
	}
	return plan, base.start + v.heap + v.used*newCluster, nil
}

// moveChecked reads the copy back and makes the same plan from it alone,
// while the old card is still there to start again from.
func (j Job) moveChecked(plan *Plan, base *baseImage, say func(string) Progress) error {
	b, err := openMove(j.Backup)
	if err != nil {
		return err
	}
	defer b.Close()
	if err = b.verify(nil, say("verify")); err != nil {
		return err
	}
	again, _, err := j.moving(b, b.Size, base)
	if err != nil {
		return err
	}
	bad := len(again.Moves) != len(plan.Moves)
	for i := 0; !bad && i < len(plan.Moves); i++ {
		x, y := plan.Moves[i], again.Moves[i]
		bad = x.From != y.From || x.To != y.To || x.size != y.size
		for _, s := range y.spans {
			bad = bad || !b.holds(s)
		}
	}
	if bad {
		return errors.New("the copy does not hold everything that should move. Start again. The old card was not changed")
	}
	return nil
}

func moveRoom(name string, need int64) error {
	if free := freeSpace(filepath.Dir(name)); free >= 0 && free < need+need/100+64*mib {
		return fmt.Errorf("the copy of your files needs up to %s, and there is room for %s. Nothing was changed", human(need), human(free))
	}
	return nil
}

// holds says whether every byte of a place is in the file.
func (b *Backup) holds(s Span) bool {
	if s.Off < 0 {
		return true
	}
	i := b.from(s.Off)
	for at := s.Off; at < s.end(); i++ {
		if i == len(b.rows) || b.rows[i].off > at {
			return false
		}
		at = b.rows[i].off + int64(b.rows[i].length)
	}
	return true
}

func openMove(path string) (*Backup, error) {
	b, err := openAny(path)
	if err == nil && b.Moving == nil {
		b.Close()
		err = fmt.Errorf("%s holds a whole card, not files on their way to another one", path)
	}
	if err != nil {
		return nil, err
	}
	return b, nil
}

// moveOn puts birdOS and the files from the copy j.Move on another card.
func (j Job) moveOn(card Card, say func(string) Progress) (*Plan, error) {
	if !j.Unsaved {
		return nil, errors.New("everything on the new card is erased. Say first that nothing on it is needed")
	}
	b, err := openMove(j.Move)
	if err != nil {
		return nil, err
	}
	defer b.Close()
	if err = j.from(b); err != nil {
		return nil, err
	}
	if err = apart(j.Card, j.Move, j.Image); err != nil {
		return nil, err
	}
	if err = moveTo(card, nil, b); err != nil {
		return nil, err
	}
	base, err := j.openBase(card.Size())
	if err != nil {
		return nil, err
	}
	defer base.Close()
	if err = b.verify(nil, say("verify")); err != nil {
		return nil, err
	}
	c, err := look(b, b.Size)
	if err != nil {
		return nil, err
	}
	plan, err := j.plan(c, b, base)
	if err != nil {
		return nil, err
	}
	if err = fits(base, plan, card.Size()); err != nil {
		return nil, err
	}
	v, err := newData(base, plan, Note{From: plan.System, When: time.Now().UTC().Truncate(time.Second), Image: base.sum}, card.Size())
	if err != nil {
		return nil, err
	}
	plan.stay()
	if err = writeReport(strings.TrimSuffix(j.Move, moveEnding)+".txt", b, plan); err != nil {
		return nil, err
	}
	if err = writeBird(card, base, v, unsaved, say); err != nil {
		return nil, err
	}
	// The old card has it all, so the copy goes.
	b.Close()
	os.Remove(j.Move)
	return plan, nil
}

// moveReady tells before anything starts, while the card is still open.
func moveReady(path string, card Card) error {
	b, err := openMove(path)
	if err != nil {
		return err
	}
	defer b.Close()
	return moveTo(card, nil, b)
}

// from takes the choices that were made with the old card in.
func (j *Job) from(b *Backup) error {
	j.Answers, j.SHA256, j.Backup = b.Moving.Answers, b.Moving.Sum, j.Move
	if j.Image == "" {
		j.Image = b.Moving.Image
	}
	if _, err := os.Stat(j.Image); err != nil {
		return fmt.Errorf("the birdOS file is not at %s any more. Put it back there", j.Image)
	}
	return nil
}

// moveTo refuses a card that must not be written over. s is what was seen on
// it, nil to look now.
func moveTo(card Card, s *studied, b *Backup) error {
	id, err := recoveryMark(card)
	if err != nil {
		return err
	} else if id != "" && id != unsaved {
		return errors.New("this card is half converted. Finish it or put its backup back first")
	}
	if id == "" { // else it was given up before, and that write was cut off
		if s == nil {
			if s, err = study(card); err != nil {
				return err
			}
		}
		if same, err := sameCard(card, s.c, b); err != nil {
			return err
		} else if same {
			return errOldCard
		}
	}
	if card.Size() < b.Moving.Need {
		return fmt.Errorf("birdOS and your files need %s, and this card holds %s. Nothing was changed", human(b.Moving.Need), human(card.Size()))
	}
	return nil
}

var errOldCard = errors.New("this is still the old card, or one just like it. Nothing was changed. Put the new card in. If this is another card, format it on this computer first")

// sameCard says whether this is, or may be, the card the copy was made from.
// A computer or handheld that had it open since may have changed almost
// anything: the mark for an unclean pull, the label, the disk signature, the
// partition sizes, and another reader may give another size. So it goes by
// the numbers a file system got when it was made, and by the files that moved.
// c is what was found on the card. When in doubt the answer is yes: a wrong
// yes asks for another card, a wrong no erases the only place with the rest.
func sameCard(card Card, c *Contents, b *Backup) (bool, error) {
	named, err := sameNumbers(card, b)
	if err != nil {
		return false, err
	}
	want := map[string]bool{}
	for _, n := range b.Moving.Names {
		want[n] = true
	}
	found, unread := 0, c.Table != ""
	for _, v := range c.Volumes {
		unread = unread || v.Bad != ""
		for i := range v.Files {
			if f := &v.Files[i]; !f.Dir && want[nameOf(source{v, f}.String(), f.Size)] {
				found++
			}
		}
	}
	if !named {
		return len(want) > 0 && found*2 >= len(want), nil
	}
	// The same numbers: another card with the same image on it, or the old one
	// after its folders were renamed or deleted. It is another card only if it
	// could be read in full and has nothing of anyone's where the files were.
	if unread || len(want) == 0 || len(b.Moving.Volumes) == 0 || found > 0 {
		return true, nil
	}
	plain := map[string]bool{}
	for _, n := range b.Moving.Plain {
		plain[n] = true
	}
	for _, v := range c.Volumes {
		if !slices.Contains(b.Moving.Volumes, v.Number) {
			continue
		}
		for i := range v.Files {
			if f := &v.Files[i]; !f.Dir && f.Path != upcaseName && !junk(f.Path) && !plain[nameOf(source{v, f}.String(), f.Size)] {
				return true, nil
			}
		}
	}
	return false, nil
}

func nameOf(from string, size int64) string { return fmt.Sprintf("%s\t%d", from, size) }

// names lists files that moved, enough of them to know the card by.
func (p *Plan) names() (out []string) {
	step := len(p.Moves)/2000 + 1
	for i, m := range p.Moves {
		if len(m.spans) > 0 && (i%step == 0 || len(out) == 0) {
			out = append(out, nameOf(m.From, m.size))
		}
	}
	return
}

// volumes lists the file systems the files came from.
func (p *Plan) volumes() (out []int) {
	for _, m := range p.Moves {
		n := 0
		if _, err := fmt.Sscanf(m.From, "%d:", &n); err == nil && !slices.Contains(out, n) {
			out = append(out, n)
		}
	}
	return
}

// names lists what the image has in these file systems.
func (b *baseImage) names(volumes []int) (out []string, err error) {
	c, err := look(b.f, b.size)
	if err != nil {
		return nil, err
	}
	for _, v := range c.Volumes {
		for i := range v.Files {
			if f := &v.Files[i]; !f.Dir && slices.Contains(volumes, v.Number) {
				out = append(out, nameOf(source{v, f}.String(), f.Size))
			}
		}
	}
	return out, nil
}

// sameNumbers looks where the old card had its table and file systems.
func sameNumbers(card Card, b *Backup) (bool, error) {
	parts, err := partitions(b, b.Size)
	if err != nil {
		return false, err
	}
	equal := func(s Span) (bool, error) {
		if !b.holds(s) || s.end() > card.Size() {
			return false, nil
		}
		x, err := readAt(b, s.Off, s.Len)
		if err != nil || zero(x) || zero(inverse(x)) {
			return false, err
		}
		y, err := readAt(card, s.Off, s.Len)
		return bytes.Equal(x, y), err
	}
	places := []Span{{440, 4}} // the MBR's signature
	if head, err := readAt(b, sector, 8); b.holds(Span{sector, sector}) && err == nil && string(head) == "EFI PART" {
		places = append(places, Span{sector + 56, 16}) // the GPT's own number
	}
	for _, p := range parts {
		if !b.holds(Span{p.span.Off, 2048}) {
			continue
		}
		head, err := readAt(b, p.span.Off, 2048)
		if err != nil {
			return false, err
		}
		switch {
		case string(head[3:11]) == "EXFAT   ":
			places = append(places, Span{p.span.Off + 100, 4})
		case le.Uint16(head[1024+56:]) == 0xef53:
			places = append(places, Span{p.span.Off + 1024 + 104, 16}) // ext4
		case head[510] == 0x55 && head[511] == 0xaa && le.Uint16(head[22:]) == 0:
			places = append(places, Span{p.span.Off + 67, 4}) // FAT32
		case head[510] == 0x55 && head[511] == 0xaa:
			places = append(places, Span{p.span.Off + 39, 4}) // FAT12 and FAT16
		}
	}
	for _, s := range places {
		if same, err := equal(s); same || err != nil {
			return same, err
		}
	}
	return false, nil
}

func inverse(b []byte) []byte {
	out := make([]byte, len(b))
	for i, x := range b {
		out[i] = ^x
	}
	return out
}

// previewMove says what comes from the copy, and what the new card loses.
func (j Job) previewMove(card Card, s *studied) (*Preview, error) {
	b, err := openMove(j.Move)
	if err != nil {
		return nil, err
	}
	defer b.Close()
	if err = j.from(b); err != nil {
		return nil, err
	}
	if err = moveTo(card, s, b); err != nil {
		return nil, err
	}
	base, err := j.openBase(card.Size())
	if err != nil {
		return nil, err
	}
	defer base.Close()
	plan, _, err := j.moving(b, b.Size, base)
	if err != nil {
		return nil, err
	}
	plan.Kept, plan.Details, plan.Questions, plan.States = nil, nil, nil, nil
	if !s.cut {
		plan.Kept = inventory(s.c, "birdos", "").Kept
	}
	return &Preview{Plan: plan, Free: -1, CardSize: card.Size(), NeedCard: b.Moving.Need}, nil
}

// stay says where the rest is: no backup was made of the old card.
func (p *Plan) stay() {
	p.Stays = true
	for _, list := range [][]Kept{p.Kept, p.Details} {
		for i := range list {
			list[i].Why = strings.ReplaceAll(list[i].Why, "The backup", "The old card")
		}
	}
}
