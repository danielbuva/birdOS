// SPDX-License-Identifier: GPL-2.0-or-later
package main

// tools/converter-model/replay.py reads these histories. The test itself
// runs without Blood. No hooks in production code and no host disk access
// through the device enumerator. Every SD is a small ordinary file.
import (
	"bytes"
	"fmt"
	"io"
	"math/rand"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
)

const (
	installOp = iota
	restoreOp
	startOp
	eraseOp
	declineOp
	wrongOp
)

const (
	uninterrupted = iota
	saveOld
	verifyOld
	keepNew
	verifyNew
	beforeMark
	duringWrite
	duringCheck
	duringPublish
	beforeStart
	duringStart
	afterPublish
)

type interruption struct {
	Card
	t            *testing.T
	op, at       int
	pull         bool
	hit          atomic.Bool
	verified     int
	checked      bool
	backup, keep string
	wasHalf      bool
}

func (g *interruption) stop(at int) error {
	if g.at != at {
		return nil
	}
	g.hit.Store(true)
	if g.pull {
		return io.ErrClosedPipe
	}
	return errCut
}

func (g *interruption) ReadAt(b []byte, off int64) (int, error) {
	if g.hit.Load() && g.pull {
		return 0, io.ErrClosedPipe
	}
	return g.Card.ReadAt(b, off)
}

func (g *interruption) Sync() error {
	if g.hit.Load() && g.pull {
		return io.ErrClosedPipe
	}
	return g.Card.Sync()
}

func (g *interruption) WriteAt(data []byte, off int64) (int, error) {
	if g.hit.Load() && g.pull {
		return 0, io.ErrClosedPipe
	}
	switch {
	case off != 0:
		if err := g.stop(duringWrite); err != nil {
			n, _ := g.Card.WriteAt(data[:len(data)/2], off)
			return n, err
		}
	case bytes.HasPrefix(data, []byte(unfinished)):
		id := cString(data[len(unfinished):])
		if g.op == eraseOp {
			if id != unsaved {
				g.t.Fatal("unexpected backup when erasing")
			}
		} else {
			rec := recorded(id)
			want := 1
			if g.op == restoreOp && !g.wasHalf {
				want = 2
			}
			if g.verified != want || rec.Path != g.backup || rec.Returning != (g.op == restoreOp) || rec.about(true) == nil {
				g.t.Fatalf("mark before verified, findable backup: %d/%d %#v", g.verified, want, rec)
			}
			if want == 2 {
				b, err := openBackup(g.keep)
				must(g.t, err)
				defer b.Close()
				if recorded(b.ID).Path != g.keep {
					g.t.Fatal("initialized card backup missing")
				}
			}
		}
	default:
		if !g.checked {
			g.t.Fatal("published without card read-back")
		}
		if err := g.stop(duringPublish); err != nil {
			n, _ := g.Card.WriteAt(data[:len(data)/2], off)
			return n, err
		}
		if g.at == afterPublish {
			n, _ := g.Card.WriteAt(data, off)
			return n, g.stop(afterPublish)
		}
	}
	return g.Card.WriteAt(data, off)
}

func (g *interruption) say(stage string) Progress {
	return func(done, all int64) error {
		switch stage {
		case "backup":
			if g.op == restoreOp {
				return g.stop(keepNew)
			}
			return g.stop(saveOld)
		case "verify":
			where := verifyOld
			if g.verified != 0 {
				where = verifyNew
			}
			if err := g.stop(where); err != nil {
				return err
			}
			if done == all {
				g.verified++
			}
		case "write":
			if done == 0 {
				return g.stop(beforeMark)
			}
		case "check":
			g.checked = true
			return g.stop(duringCheck)
		}
		return nil
	}
}

type historyRun struct {
	t                             *testing.T
	j                             Job
	keep, other                   string
	before, image, first, started []byte
	log                           strings.Builder
	card, mark                    int
	dice                          *rand.Rand
}

// Inspect the bytes and files after reopening. No phase or return value
// from the writer determines whether this card looks whole.
func (h *historyRun) observe(op, result, point int) {
	t := h.t
	card, err := openCardImage(h.j.Card, false)
	must(t, err)
	defer card.Close()
	data, err := readAt(card, 0, card.Size())
	must(t, err)
	id, half := whose(card, card.Size())
	h.mark = 0
	switch {
	case half:
		h.card, h.mark = 1, 1
	case cutShort(card):
		h.card, h.mark = 1, 2
	case bytes.Equal(data, h.before):
		h.card = 0
	case bytes.Equal(data, h.image):
		h.card = 2
	case bytes.Equal(data, h.started):
		h.card = 3
	case bytes.Equal(data, h.first):
		h.card = 4
	default:
		t.Fatal("mixed card with no unfinished mark", op, result, point)
	}
	saved, receipt, kept := 0, 0, 0
	for i, file := range []string{h.j.Backup, h.keep} {
		if _, err = os.Stat(file); os.IsNotExist(err) {
			continue
		}
		b, err := openBackup(file)
		must(t, err)
		defer b.Close()
		must(t, b.verify(nil, quiet("audit")))
		r := recorded(b.ID)
		if i == 0 {
			must(t, b.verify(bytesAt(h.before), quiet("audit")))
			saved = 1
			if half && id != b.ID {
				t.Fatal("wrong recovery ID")
			}
			if r.Path == file {
				receipt = 1
				if r.Returning {
					receipt = 2
				}
				if r.about(false) == nil {
					t.Fatal("lost the original backup")
				}
			}
		} else {
			kept = 1
			if r.Path == file {
				kept = 2
			}
		}
	}
	if half && (saved == 0 || receipt == 0) {
		t.Fatal("could not find marked backup")
	}
	if h.card == 4 || h.card == 3 {
		if receipt != 0 {
			matches := suggestions(card)
			found := false
			for _, a := range append(matches, otherRecords(matches)...) {
				if a.Path == h.j.Backup {
					found = true
				}
			}
			if !found {
				t.Fatal("first start hid the original backup")
			}
		}
	}
	for _, v := range []int{op, result, point, h.card, h.mark, saved, receipt, kept} {
		h.log.WriteByte('a' + byte(v))
	}
}

func (h *historyRun) run(op, at int) {
	t := h.t
	c, err := openCardImage(h.j.Card, true)
	must(t, err)
	g := &interruption{Card: c, t: t, op: op, at: at, pull: h.dice.Intn(2) == 0, backup: h.j.Backup, keep: h.keep, wasHalf: h.card == 1}
	j := h.j
	switch op {
	case startOp:
		// A stand-in, not an emulator. The handheld can change the loader
		// before finishing setup, including across a power loss.
		if err = g.stop(beforeStart); err == nil {
			_, err = c.WriteAt(h.first[16*sector:17*sector], 16*sector)
			must(t, err)
			if err = g.stop(duringStart); err == nil {
				_, err = c.WriteAt(h.started[17*sector:18*sector], 17*sector)
			}
		}
	case restoreOp:
		err = goBackOn(g, j.Backup, h.keep, loseNothing, g.say)
	case wrongOp:
		if h.dice.Intn(2) == 0 {
			err = goBackOn(g, h.other, "", loseBird, g.say)
		} else {
			j.Backup = h.other
			_, err = j.runOn(g, g.say)
		}
	default:
		j.Unsaved = op == eraseOp || op == declineOp
		j.Answers.Fresh = op != declineOp
		_, err = j.runOn(g, g.say)
	}
	must(t, c.Close())
	result := 0
	if g.hit.Load() {
		result = 1
		if g.pull {
			result = 2
		}
		if err == nil {
			t.Fatal("reported success after interruption", op, at)
		}
	} else {
		at = 0
		if op == declineOp || op == wrongOp || op == installOp && h.mark == 1 && h.returning() {
			if err == nil {
				t.Fatalf("should have refused op %d", op)
			}
			result = 3
		} else if err != nil {
			t.Fatal(op, err)
		}
	}
	h.observe(op, result, at)
}

func (h *historyRun) returning() bool {
	b, err := openBackup(h.j.Backup)
	if err != nil {
		return false
	}
	defer b.Close()
	return recorded(b.ID).Returning
}

func recordHistory(t *testing.T, seed int64, img string, raw []byte) string {
	t.Helper()
	useTempRecords(t)
	dir := t.TempDir()
	h := &historyRun{t: t, dice: rand.New(rand.NewSource(seed)), image: raw,
		j:     Job{Card: filepath.Join(dir, "card.img"), Backup: filepath.Join(dir, "old.birdbackup"), Target: "knulli", Image: img},
		other: filepath.Join(dir, "other.birdbackup"), keep: filepath.Join(dir, "current.birdbackup")}
	h.before = bytes.Repeat([]byte{0x48}, len(raw))
	h.first = bytes.Clone(raw)
	copy(h.first[16*sector:], "boot changes loader")
	h.started = bytes.Clone(h.first)
	copy(h.started[17*sector:], "finished setup")
	must(t, os.WriteFile(h.j.Card, h.before, 0600))
	wrong := bytesAt(bytes.Repeat([]byte{0x39}, len(raw)))
	must(t, makeBackup(wrong, []Span{{0, int64(len(raw))}}, Header{Size: int64(len(raw)), System: "other"}, h.other, quiet("backup")))
	h.run(declineOp, 0)
	h.run(wrongOp, 0)
	choose := func(points ...int) int { return points[h.dice.Intn(len(points))] }
	op := installOp
	if h.dice.Intn(5) == 0 {
		op = eraseOp
	}
	for i := 0; i < 5 && h.card != 2; i++ {
		at := choose(saveOld, verifyOld, beforeMark, duringWrite, duringCheck, duringPublish, afterPublish)
		if i == 4 {
			at = 0
		}
		h.run(op, at)
		if h.mark == 1 {
			h.run(wrongOp, 0)
			if h.dice.Intn(4) == 0 {
				break
			}
		}
	}
	if h.card == 2 && h.dice.Intn(4) != 0 {
		h.run(startOp, choose(0, beforeStart, duringStart))
		if h.card != 3 && h.dice.Intn(4) != 0 {
			h.run(startOp, 0)
		}
	}
	if op == installOp {
		h.run(wrongOp, 0)
		for i := 0; i < 5 && h.card != 0; i++ {
			at := choose(verifyOld, keepNew, verifyNew, beforeMark, duringWrite, duringCheck, duringPublish, afterPublish)
			if i == 4 {
				at = 0
			}
			h.run(restoreOp, at)
			if h.mark == 1 {
				h.run(wrongOp, 0)
				if h.returning() {
					h.run(installOp, 0)
				}
			}
		}
		if h.card != 0 {
			t.Fatal("could not get back")
		}
	}
	return h.log.String()
}

func TestInstallerReplay(t *testing.T) {
	runs, seed := 8, int64(1)
	var err error
	if s := os.Getenv("BIRD_REPLAY_RUNS"); s != "" {
		runs, err = strconv.Atoi(s)
		must(t, err)
	}
	if s := os.Getenv("BIRD_REPLAY_SEED"); s != "" {
		seed, err = strconv.ParseInt(s, 10, 64)
		must(t, err)
	}
	raw := make([]byte, 128*1024)
	mbrEntry(raw, 1, 0xc, 16, 128)
	copy(raw[16*sector:], "made-up loader")
	r, _ := published("knulli")
	img, _ := standIn(t, r, raw)
	for i := range runs {
		n := seed + int64(i)
		if !t.Run(fmt.Sprintf("seed-%d", n), func(t *testing.T) { fmt.Println("REPLAY", recordHistory(t, n, img, raw)) }) {
			return
		}
	}
}
