// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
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
	Need    int64   `json:"need"` // the smallest card
	Files   int     `json:"files"`
	Image   string  `json:"image"`
	Sum     string  `json:"sum"`
	Answers Answers `json:"answers"`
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
	m := &Moving{need, len(plan.Moves), image, base.sum, j.Answers}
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
	if err = moveTo(card, b); err != nil {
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
	return moveTo(card, b)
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

// moveTo refuses a card that must not be written over.
func moveTo(card Card, b *Backup) error {
	if id, err := recoveryMark(card); err != nil {
		return err
	} else if id != "" && id != unsaved {
		return errors.New("this card is half converted. Finish it or put its backup back first")
	}
	if same, err := sameCard(card, b); err != nil {
		return err
	} else if same {
		return errors.New("this is still the old card. Take it out and put the new one in")
	}
	if card.Size() < b.Moving.Need {
		return fmt.Errorf("birdOS and your files need %s, and this card holds %s. Nothing was changed", human(b.Moving.Need), human(card.Size()))
	}
	return nil
}

// sameCard compares what names a card and its file systems. A computer that
// had it open may have changed other bytes since.
func sameCard(card Card, b *Backup) (bool, error) {
	if card.Size() != b.Size {
		return false, nil
	}
	parts, err := partitions(b, b.Size)
	if err != nil {
		return false, err
	}
	places := []Span{{440, 72}}
	if head, err := readAt(b, 0, sector); err == nil && head[446+4] == 0xee {
		places = append(places, Span{sector + 56, 16}) // the GPT's own number
	}
	for _, p := range parts {
		places = append(places, Span{p.span.Off, 104}, Span{p.span.Off + 1024 + 104, 16}) // FAT and exFAT, ext4
	}
	for _, s := range places {
		if !b.holds(s) {
			continue
		}
		x, err := readAt(card, s.Off, s.Len)
		if err != nil {
			return false, err
		}
		y, err := readAt(b, s.Off, s.Len)
		if err != nil {
			return false, err
		}
		if !bytes.Equal(x, y) {
			return false, nil
		}
	}
	return true, nil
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
	if err = moveTo(card, b); err != nil {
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
