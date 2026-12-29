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
	"maps"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"
)

// baseImage is a birdOS card image: a loader, BIRD, and BIRD-DATA.
type baseImage struct {
	release *release
	dest    *destination
	paper   *dataLayout
	f       *os.File
	scratch string // unpacked copy to remove
	size    int64
	sum     string
	start   int64 // of BIRD-DATA
	data    *Volume
	upcase  []byte
	serial  uint32
	cores   map[string]string // game folder to RetroArch core
	without map[string]bool   // optional parts it was made without
}

func (b *baseImage) Close() {
	if b == keptImage {
		return
	}
	b.f.Close()
	if b.scratch != "" {
		os.Remove(b.scratch)
	}
}

// The window looks at the same image many times. It stays open and unpacked.
var (
	keepImage bool
	keptImage *baseImage
	keptKey   string
	keptLock  sync.Mutex
)

func openImage(name, scratch, want string) (*baseImage, error) {
	info, err := os.Stat(name)
	if err != nil {
		return nil, err
	}
	if !keepImage {
		return readImage(name, scratch, want)
	}
	keptLock.Lock()
	defer keptLock.Unlock()
	key := fmt.Sprint(name, info.Size(), info.ModTime(), want)
	if keptImage == nil || key != keptKey {
		b, err := readImage(name, scratch, want)
		if err != nil {
			return nil, err
		}
		keptImage, keptKey = b, key // one before it may still be in use: leave it
	}
	return keptImage, nil
}

// readImage takes a birdOS image, packed or not. want is its SHA-256 when known.
func readImage(name, scratch, want string) (b *baseImage, err error) {
	f, err := os.Open(name)
	if err != nil {
		return nil, err
	}
	b = &baseImage{f: f}
	defer func() {
		if err != nil {
			b.Close()
			b = nil
		}
	}()
	h := sha256.New()
	head := make([]byte, 2)
	io.ReadFull(f, head)
	f.Seek(0, 0)
	if head[0] == 0x1f && head[1] == 0x8b {
		out, err := os.CreateTemp(scratch, ".birdos-image-")
		if err != nil {
			return b, err
		}
		b.f, b.scratch = out, out.Name()
		if os.Remove(b.scratch) == nil { // gone from the folder, open for us. Not on Windows
			b.scratch = ""
		}
		defer f.Close()
		z, err := gzip.NewReader(io.TeeReader(f, h))
		if err != nil {
			return b, err
		}
		if _, err := io.Copy(&holes{f: out}, z); err != nil {
			return b, fmt.Errorf("the birdOS image is damaged: %w", err)
		}
		if err := (&holes{f: out}).finish(); err != nil {
			return b, err
		}
		io.Copy(io.Discard, io.TeeReader(f, h))
	} else if _, err := io.Copy(h, f); err != nil {
		return b, err
	}
	b.sum = hex.EncodeToString(h.Sum(nil))
	if want != "" && !strings.EqualFold(want, b.sum) {
		return b, errors.New("the birdOS image is not the expected one. Download it again")
	}
	info, err := b.f.Stat()
	if err != nil {
		return b, err
	}
	b.size = info.Size()
	c, err := look(b.f, b.size)
	if err != nil {
		return b, err
	}
	bad := errors.New("this is not a birdOS image")
	if len(c.Volumes) != 2 || c.Volumes[0].Kind != "FAT32" || c.Volumes[1].Kind != "exFAT" || detect(c) != "birdos" {
		return b, bad
	}
	b.data, b.start = c.Volumes[1], c.Volumes[1].Span.Off
	boot, err := readAt(b.f, b.start, sector)
	if err != nil {
		return b, err
	}
	b.serial = le.Uint32(boot[100:])
	for i := range b.data.Files {
		if f := &b.data.Files[i]; f.Path == upcaseName {
			if b.upcase, err = f.read(b.f, 1*mib); err != nil {
				return b, err
			}
		} else if f.Odd != "" {
			return b, bad
		} else if f.Path == "Bird/choices.txt" {
			text, err := f.read(b.f, 4096)
			if err != nil {
				return b, err
			}
			b.without = leftOut(string(text))
		}
	}
	// The table of emulators is one of the release's small files. Since build 19
	// they are one packed file, and before that a folder.
	routes := func(name string, text []byte) {
		if r := readCores(string(text)); len(r) > 0 && (b.cores == nil || name == "core-routes.tsv") {
			b.cores = r
		}
	}
	for i := range c.Volumes[0].Files {
		f := &c.Volumes[0].Files[i]
		for _, name := range []string{"core-routes.tsv", "run-content.sh"} {
			if m, _ := path.Match("bird-releases/*/bird/"+name, f.Path); m {
				text, err := f.read(b.f, 4*mib)
				if err != nil {
					return b, err
				}
				routes(name, text)
			}
		}
		if m, _ := path.Match("bird-releases/*/bird.sqfs", f.Path); m {
			pack, err := f.read(b.f, 16*mib)
			if err != nil {
				return b, err
			}
			for _, name := range []string{"core-routes.tsv", "run-content.sh"} {
				text, err := packed(pack, name)
				if err != nil {
					return b, err
				}
				routes(name, text)
			}
		}
	}
	if b.cores == nil || b.upcase == nil {
		return b, bad
	}
	return b, nil
}

// leftOut reads Bird/choices.txt: a line "-name" is a part the card is without.
func leftOut(text string) map[string]bool {
	out := map[string]bool{}
	if all := lines([]byte(text)); len(all) > 0 && all[0] == "bird-choices 1" {
		for _, l := range all[1:] {
			if name, ok := strings.CutPrefix(l, "-"); ok {
				out[name] = true
			}
		}
	}
	return out
}

// cardError is a card that failed. The place is for a developer.
type cardError struct {
	what string
	at   int64
	err  error
}

func (e cardError) Error() string { return "the card stopped answering. Was it taken out?" }
func (e cardError) Unwrap() error { return e.err }
func (e cardError) detail() string {
	return fmt.Sprintf("the card can't be %s at %d: %v", e.what, e.at, e.err)
}

// holes writes a file without storing its zeros, where the drive allows it.
type holes struct{ f *os.File }

func (h *holes) Write(p []byte) (int, error) {
	if zero(p) {
		_, err := h.f.Seek(int64(len(p)), io.SeekCurrent)
		return len(p), err
	}
	return h.f.Write(p)
}

func (h *holes) finish() error {
	at, err := h.f.Seek(0, io.SeekCurrent)
	if err != nil {
		return err
	}
	return h.f.Truncate(at)
}

var launchRow = regexp.MustCompile(`(?m)^\s*/storage/roms/([A-Za-z0-9_-]+)/\*\)\s+printf '%s %s %s\\n' \S+ retroarch ([a-zA-Z0-9_]+) ;;$`)

// readCores finds which emulator birdOS starts for each folder, from the table
// the handheld itself uses. The same two forms as import_os_saves.py.
func readCores(text string) map[string]string {
	out := map[string]string{}
	if strings.HasPrefix(text, "bird-core-routes\t1\t") {
		for _, l := range strings.Split(text, "\n")[1:] {
			if f := strings.Split(l, "\t"); len(f) == 6 {
				out[f[0]] = f[1]
			}
		}
		return out
	}
	_, body, _ := strings.Cut(text, "\nrocknix_tuple() {\n")
	body, _, _ = strings.Cut(body, "\n}\n")
	for _, m := range launchRow.FindAllStringSubmatch(body, -1) {
		out[m[1]] = m[2]
	}
	return out
}

// Note is what a converted card says about itself, so going back can tell
// that this backup belongs to this card.
type Note struct {
	Backup string    `json:"backup"`
	From   string    `json:"from"`
	When   time.Time `json:"when"`
	Image  string    `json:"image"`
}

const notePath = "Bird/library/converted.json"

// newData plans BIRD-DATA: what the image brings, then what the person had.
func newData(base *baseImage, plan *Plan, note Note, size int64) (*volume, error) {
	t, err := newTree(base.upcase)
	if err != nil {
		return nil, err
	}
	for i := range base.data.Files {
		f := &base.data.Files[i]
		if f.Path == upcaseName {
			continue
		}
		open := func() io.Reader { return f.open(base.f) }
		if f.Dir {
			open = nil
		}
		if err := t.put(f.Path, f.Time, f.Size, open); err != nil {
			return nil, err
		}
	}
	kept := plan.Moves[:0:0]
	for _, m := range plan.Moves {
		// birdOS keeps its own files. Everything else has room.
		if n := t.find(m.To); n != nil && !n.dir() {
			plan.remove(m, "birdOS brings its own "+m.To)
			continue
		}
		if err := t.put(m.To, m.time, m.size, m.open); err != nil {
			plan.remove(m, err.Error())
			continue
		}
		kept = append(kept, m)
	}
	plan.Moves = kept
	text, _ := json.Marshal(note)
	if err := t.put(notePath, note.When, int64(len(text)), func() io.Reader { return bytes.NewReader(text) }); err != nil {
		return nil, err
	}
	return t.layout(base.start/sector, (size-base.start)/sector, "BIRD-DATA", base.serial)
}

// writer puts bytes on the card from front to back and remembers their sums.
type writer struct {
	card     Card
	at       int64 // of buf
	buf      []byte
	sums     []row
	done     int64
	all      int64
	progress Progress
}

func (w *writer) Write(p []byte) (int, error) {
	n := len(p)
	for len(p) > 0 {
		k := min(piece-len(w.buf), len(p))
		w.buf, p = append(w.buf, p[:k]...), p[k:]
		if len(w.buf) == piece {
			if err := w.flush(); err != nil {
				return 0, err
			}
		}
	}
	return n, nil
}

func (w *writer) flush() error {
	if len(w.buf) == 0 {
		return nil
	}
	if n, err := w.card.WriteAt(w.buf, w.at); err != nil || n != len(w.buf) {
		if err == nil {
			err = io.ErrShortWrite
		}
		return cardError{"written", w.at, err}
	}
	w.sums = append(w.sums, row{off: w.at, length: uint32(len(w.buf)), sum: digest(w.buf)})
	w.at += int64(len(w.buf))
	w.done += int64(len(w.buf))
	w.buf = w.buf[:0]
	return w.progress(w.done, w.all)
}

func (w *writer) seek(at int64) error {
	// Between two files is less than a cluster of nothing. Writing it keeps
	// the stream whole, which cards like far better than small pieces.
	if gap := at - w.at - int64(len(w.buf)); gap >= 0 && gap < newCluster && w.at+int64(len(w.buf)) > 0 {
		w.all += gap
		_, err := w.Write(make([]byte, gap))
		return err
	}
	err := w.flush()
	w.at = at
	return err
}

// check reads everything back from the card.
func (w *writer) check(progress Progress) error {
	if err := w.card.Sync(); err != nil {
		return err
	}
	b := make([]byte, piece)
	var done int64
	for _, r := range w.sums {
		if n, err := w.card.ReadAt(b[:r.length], r.off); n < int(r.length) {
			return cardError{"read back", r.off, err}
		}
		if digest(b[:r.length]) != r.sum {
			return errors.New("the card did not keep what was written. It may be worn out")
		}
		done += int64(r.length)
		if err := progress(done, w.all); err != nil {
			return err
		}
	}
	return nil
}

const unfinished = "birdOS converter: unfinished, backup "

// unsaved stands where a backup's ID would, on a card that was not saved first.
const unsaved = "none"

// Read both copies before treating the card as whole. A transient read
// error must never allow a different backup, target or erase operation.
func recoveryMark(card io.ReaderAt) (string, error) {
	b, err := readAt(card, 0, sector)
	if err != nil {
		return "", cardError{"read", 0, err}
	}
	var id string
	for _, part := range [][]byte{b[:sector/2], b[sector/2:]} {
		if !bytes.HasPrefix(part, []byte(unfinished)) {
			continue
		}
		found := cString(part[len(unfinished):])
		if found != unsaved && !backupID.MatchString(found) || id != "" && found != id {
			return "", errors.New("the recovery mark is damaged. Cannot tell which backup this card needs")
		}
		id = found
	}
	return id, nil
}

// cutShort tells a half written card that has no backup: only a new start helps.
func cutShort(card io.ReaderAt) bool {
	id, err := recoveryMark(card)
	return err == nil && id == unsaved
}

// mark replaces the partition table while the card is half written. So no
// computer or handheld mistakes it for a whole one, and we know it again.
func mark(card Card, id string) error {
	b := make([]byte, sector)
	copy(b, unfinished+id)
	copy(b[sector/2:], unfinished+id) // if only the front half of the last sector reaches a file
	if n, err := card.WriteAt(b, 0); err != nil || n != len(b) {
		if err == nil {
			err = io.ErrShortWrite
		}
		return err
	}
	if err := card.Sync(); err != nil {
		return err
	}
	back, err := readAt(card, 0, sector)
	if err != nil {
		return err
	}
	if !bytes.Equal(back, b) {
		return errors.New("the card did not keep its recovery mark")
	}
	return nil
}

// Read-only hints for history and device labels may be unavailable.
// Decisions to write must use study or recoveryMark and handle errors.
func whose(card io.ReaderAt, size int64) (id string, half bool) {
	s, err := inspect(card, size)
	if err != nil {
		return "", false
	}
	return s.id, s.half
}

// finish writes the first sector, which makes the card whole.
func finish(card Card, first []byte) error {
	if err := card.Sync(); err != nil {
		return err
	}
	if n, err := card.WriteAt(first, 0); err != nil || n != len(first) {
		if err == nil {
			err = io.ErrShortWrite
		}
		return err
	}
	if err := card.Sync(); err != nil {
		return err
	}
	back, err := readAt(card, 0, sector)
	if err == nil && !bytes.Equal(back, first) {
		err = errors.New("the card did not keep its partition table")
	}
	return err
}

// dataLayout streams either FAT32 or exFAT without filling unused space.
type dataLayout struct {
	*volume
	start, cluster int64
}

func (d dataLayout) written() int64 {
	n := int64(len(d.head))
	for _, p := range d.parts {
		n += p.size
	}
	return n
}

func (d dataLayout) write(w *writer) error {
	v := d.volume
	if w.at+int64(len(w.buf)) != d.start {
		if err := w.seek(d.start); err != nil {
			return err
		}
	}
	if _, err := w.Write(v.head); err != nil {
		return err
	}
	at := d.start + v.heap
	for _, p := range v.parts {
		if p.size == 0 {
			continue
		}
		if err := w.seek(at); err != nil {
			return err
		}
		n, err := io.Copy(w, p.open())
		if err == nil && n != p.size {
			err = io.ErrUnexpectedEOF
		}
		if err != nil {
			return fmt.Errorf("%s: %w", p.name, err)
		}
		at += (p.size + d.cluster - 1) / d.cluster * d.cluster
	}
	return nil
}

// writeBird puts birdOS and the person's files on the card.
func writeBird(card Card, base *baseImage, v *volume, id string, say func(string) Progress) error {
	first, err := readAt(base.f, 0, sector)
	if err != nil {
		return err
	}
	le.PutUint32(first[446+16+12:], uint32(v.bytes/sector))
	// The new data volume fills the card. Keep its allocated clusters
	// and remove only conflicting partition tables in the free part.
	end := base.start + v.heap + v.used*newCluster
	var stale []Span
	for _, s := range alternateTables(card, card.Size()) {
		if at := max(end, s.Off); at < s.end() {
			stale = append(stale, Span{at, s.end() - at})
		}
	}
	if err := say("write")(0, 1); err != nil { // the last moment to stop with nothing changed
		return err
	}
	if err := mark(card, id); err != nil {
		return err
	}
	w := &writer{card: card, progress: say("write"), at: sector, buf: make([]byte, 0, piece)}
	data := dataLayout{v, base.start, newCluster}
	w.all = base.start - sector + data.written() + total(stale)
	if err := w.clearHeaders(stale); err != nil {
		return err
	}
	if err := w.seek(sector); err != nil {
		return err
	}
	if _, err := io.Copy(w, io.NewSectionReader(base.f, sector, base.start-sector)); err != nil {
		return err
	}
	if err := data.write(w); err != nil {
		return err
	}
	if err := w.flush(); err != nil {
		return err
	}
	if err := w.check(say("check")); err != nil {
		return err
	}
	return finish(card, first)
}

// putBack writes a backup onto a card.
func putBack(card Card, b *Backup, say func(string) Progress) error {
	if card.Size() < b.Size {
		return fmt.Errorf("this card is smaller than the old one (%s)", human(b.Size))
	}
	if len(b.rows) == 0 || b.rows[0].off != 0 {
		return errors.New("the backup has no start")
	}
	stale := b.staleTables(card)
	if err := say("write")(0, 1); err != nil {
		return err
	}
	if err := mark(card, b.ID); err != nil {
		return err
	}
	w := &writer{card: card, progress: say("write"), buf: make([]byte, 0, piece)}
	for _, r := range b.rows {
		w.all += int64(r.length)
	}
	w.all += total(stale) - sector
	if err := w.clearHeaders(stale); err != nil {
		return err
	}
	var first []byte
	err := each(len(b.rows), func(i int) (any, error) { return b.unpack(i) }, func(i int, x any) error {
		data, off := x.([]byte), b.rows[i].off
		if i == 0 {
			first, data, off = bytes.Clone(data[:sector]), data[sector:], sector
		}
		if off != w.at+int64(len(w.buf)) {
			if err := w.seek(off); err != nil {
				return err
			}
		}
		_, err := w.Write(data)
		return err
	})
	if err == nil {
		err = w.flush()
	}
	if err == nil {
		err = w.check(say("check"))
	}
	if err != nil {
		return err
	}
	return finish(card, first)
}

func human(n int64) string {
	switch {
	case n >= 1e10:
		return fmt.Sprintf("%.0f GB", float64(n)/1e9)
	case n >= 1e9:
		return fmt.Sprintf("%.1f GB", float64(n)/1e9)
	case n >= 1e6:
		return fmt.Sprintf("%.0f MB", float64(n)/1e6)
	}
	return fmt.Sprintf("%d kB", (n+999)/1000)
}

// Job is one whole conversion.
type Job struct {
	Source     string  `json:"source,omitempty"`
	Target     string  `json:"target"`
	NoChecksum bool    `json:"noChecksum"`
	Card       string  `json:"card"`
	Image      string  `json:"image"`
	SHA256     string  `json:"sha256"`
	Backup     string  `json:"backup"`
	Answers    Answers `json:"answers"`
	Other      bool    `json:"other,omitempty"` // birdOS goes on another card, this one is only read
	Move       string  `json:"move,omitempty"`  // the files from the old card, for the new one
	Unsaved    bool    `json:"unsaved"`         // start fresh without a backup: the person said that nothing is needed
}

// Preview says what would happen. It changes nothing.
type Preview struct {
	*Plan
	Used     int64 `json:"used"` // the most the backup can need
	Free     int64 `json:"free"` // in the backup's folder, -1 unknown
	CardSize int64 `json:"cardSize"`
	NeedCard int64 `json:"needCard"` // what the new card has to hold
	Resume   bool  `json:"resume"`   // a run was cut off, the backup has it all
}

func (j Job) preview() (*Preview, error) {
	card, err := openCard(j.Card, false)
	if err != nil {
		return nil, err
	}
	defer card.Close()
	s, err := study(card)
	if err != nil {
		return nil, err
	}
	return j.previewOn(card, s)
}

// studied is what looking at a card once tells.
type studied struct {
	c    *Contents
	read *recorder // what looking took
	id   string    // the backup it belongs to
	half bool
	cut  bool // interrupted after explicitly skipping the backup
}

func study(card Card) (*studied, error) {
	return inspect(card, card.Size())
}

func inspect(card io.ReaderAt, size int64) (*studied, error) {
	mark, err := recoveryMark(card)
	if err != nil {
		return nil, err
	}
	if mark != "" && mark != unsaved {
		return &studied{id: mark, half: true}, nil
	}
	read := &recorder{ReaderAt: card}
	c, err := look(read, size)
	if err != nil {
		return nil, err
	}
	s := &studied{c: c, read: read, cut: mark == unsaved}
	if s.cut {
		return s, nil
	}
	for _, v := range c.Volumes {
		for i := range v.Files {
			if f := &v.Files[i]; f.Path == notePath {
				var n Note
				if b, err := f.read(card, mib); err == nil && json.Unmarshal(b, &n) == nil {
					s.id = n.Backup
					return s, nil
				}
			}
		}
	}
	return s, nil
}

// previewOn works without a birdOS image too: then nothing is known about room
// on the new card and about parts that are missing.
func (j Job) previewOn(card Card, s *studied) (*Preview, error) {
	if j.Move != "" {
		return j.previewMove(card, s)
	}
	if j.Source != "" || j.Target == "nextui" {
		return j.previewCarry(card, s)
	}
	base := &baseImage{cores: starts}
	if j.Image != "" {
		var err error
		if base, err = j.openBase(card.Size()); err != nil {
			return nil, err
		}
		defer base.Close()
	}
	p := &Preview{Free: freeSpace(filepath.Dir(j.Backup)), CardSize: card.Size(), Resume: s.half}
	var from io.ReaderAt = card
	c := s.c
	if s.half {
		b, err := openBackup(j.Backup)
		if err != nil {
			return nil, fmt.Errorf("this card is half converted. Choose the backup that was made of it: %w", err)
		}
		defer b.Close()
		if b.ID != s.id {
			return nil, errOtherBackup
		}
		if c, err = look(b, b.Size); err != nil {
			return nil, err
		}
		from = b
	}
	p.Used = total(c.Used)
	var also *recorder
	if j.Other {
		if s.half || s.cut || j.foreign() || j.Answers.Fresh {
			return nil, errors.New("only files for birdOS can move to another card")
		}
		also = &recorder{ReaderAt: card, spans: append([]Span(nil), s.read.spans...)}
		from = also
	}
	var err error
	if p.Plan, err = j.plan(c, from, base); err != nil {
		return p, err
	}
	if also != nil {
		p.Used = total(also.wanted(p.Plan))
		p.stay()
	}
	if j.Image == "" {
		return p, nil
	}
	if j.foreign() {
		p.NeedCard = max(base.size, base.release.Minimum)
		if d := base.paper; d != nil {
			p.NeedCard = max(p.NeedCard, d.start+d.heap+d.used*d.cluster)
		}
		return p, nil
	}
	v, err := newData(base, p.Plan, Note{When: time.Now()}, card.Size())
	if err != nil && err != errFull {
		return nil, err
	}
	p.NeedCard = base.start + v.heap + v.used*newCluster
	return p, nil
}

var errOtherBackup = errors.New("this card is half converted, but with another backup")

// run does everything: backup, check, plan from the backup, write, check.
// Until the backup is whole and read back, the card is only read. After that
// nothing on the card is needed any more, so a second run can always finish.
func (j Job) run(say func(string) Progress) (*Plan, error) {
	card, err := openCard(j.Card, true)
	if err != nil {
		return nil, err
	}
	defer closeCard(card)
	return j.runOn(card, say)
}

func (j Job) runOn(card Card, say func(string) Progress) (*Plan, error) {
	if j.Move != "" {
		return j.moveOn(card, say)
	}
	if j.Other {
		plan, _, err := j.moveOff(card, say)
		return plan, err
	}
	if j.Source != "" || j.Target == "nextui" {
		return j.carryOn(card, say)
	}
	if j.Unsaved {
		return j.runUnsaved(card, say)
	}
	if j.Backup == "" || sameFile(j.Card, j.Backup) || sameFile(j.Card, j.Image) || sameFile(j.Backup, j.Image) {
		return nil, errors.New("choose separate files for the card, image and backup")
	}
	if err := apart(j.Card, j.Backup, j.Image); err != nil {
		return nil, err
	}
	base, err := j.openBase(card.Size())
	if err != nil {
		return nil, err
	}
	defer base.Close()
	if !j.foreign() || j.Target == "paperplane" && !j.Answers.Fresh {
		if id, err := recoveryMark(card); err != nil {
			return nil, err
		} else if id == "" || id == unsaved {
			c, err := look(card, card.Size())
			if err != nil {
				return nil, err
			}
			plan, err := j.plan(c, card, base)
			if err != nil {
				return nil, err
			}
			if !j.foreign() {
				if err = fits(base, plan, card.Size()); err != nil {
					return nil, err
				}
			}
		}
	}
	b, err := snapshot(card, j.Backup, say)
	if err != nil {
		return nil, err
	}
	defer b.Close()
	c, err := look(b, b.Size)
	if err != nil {
		return nil, err
	}
	plan, err := j.plan(c, b, base)
	if err != nil {
		return nil, err
	}
	var v *volume
	if !j.foreign() {
		v, err = newData(base, plan, Note{b.ID, plan.System, time.Now().UTC().Truncate(time.Second), base.sum}, card.Size())
		if err != nil {
			return nil, err
		}
	}
	loader := ""
	if j.foreign() {
		if loader, err = loaderKey(base.f, base.size); err != nil {
			return nil, err
		}
	}
	target := j.Target
	if target == "" {
		target = "birdos"
	}
	if id, err := recoveryMark(card); err != nil {
		return nil, err
	} else if id != "" && id != unsaved {
		if id != b.ID {
			return nil, errOtherBackup
		}
		r := recorded(b.ID)
		if r.Returning || r.SourceID != "" || r.Target != "" && r.Target != target {
			return nil, errors.New("finish the interrupted operation or put its backup back first")
		}
	}
	if err = rememberBackup(b, target, loader); err != nil {
		return nil, err
	}
	if err = writeReport(j.Backup+".txt", b, plan); err != nil {
		return nil, err
	}
	if j.foreign() {
		err = writeImage(card, base, b, b.ID, say)
	} else {
		err = writeBird(card, base, v, b.ID, say)
	}
	return plan, err
}

// runUnsaved puts a system alone on a card and saves nothing first. A run that is
// cut off can only be started again, and needs nothing from the card for that.
func (j Job) runUnsaved(card Card, say func(string) Progress) (*Plan, error) {
	if !j.Answers.Fresh {
		return nil, errors.New("only a card that starts fresh can go without a backup")
	}
	if sameFile(j.Card, j.Image) {
		return nil, errors.New("choose separate files for the card and the image")
	}
	if err := apart(j.Card, j.Backup, j.Image); err != nil {
		return nil, err
	}
	id, err := recoveryMark(card)
	if err != nil {
		return nil, err
	} else if id != "" && id != unsaved {
		return nil, errors.New("this card is half converted. Choose the backup that was made of it")
	}
	base, err := j.openBase(card.Size())
	if err != nil {
		return nil, err
	}
	defer base.Close()
	plan, err := j.plan(&Contents{}, card, base)
	if err != nil {
		return nil, err
	}
	// The window has already shown the inventory. The command line also
	// needs an itemized result, even though there will be no backup report.
	// A retry has no intact old directory to list.
	if id == "" {
		c, err := look(card, card.Size())
		if err != nil {
			return nil, err
		}
		lost := inventory(c, j.Target, "You chose to erase the card without a backup")
		plan.System, plan.Kept = lost.System, lost.Kept
	}
	if j.foreign() {
		return plan, writeImage(card, base, card, unsaved, say)
	}
	if err := fits(base, plan, card.Size()); err != nil {
		return nil, err
	}
	v, err := newData(base, plan, Note{From: plan.System, When: time.Now().UTC().Truncate(time.Second), Image: base.sum}, card.Size())
	if err != nil {
		return nil, err
	}
	return plan, writeBird(card, base, v, unsaved, say)
}

func fits(base *baseImage, plan *Plan, size int64) error {
	copyOf := *plan
	copyOf.Counts = maps.Clone(plan.Counts)
	v, err := newData(base, &copyOf, Note{When: time.Now()}, size)
	if err == errFull {
		return fmt.Errorf("birdOS and your files need %s, and this card holds %s. Nothing was changed",
			human(base.start+v.heap+v.used*newCluster), human(size))
	}
	return err
}

// writeReport lists where everything went and, first, what did not move.
func writeReport(name string, b *Backup, p *Plan) error {
	var s strings.Builder
	rest := "Only in the backup"
	if p.Stays {
		rest = "Only on the old card"
		fmt.Fprintf(&s, "Files moved from the card from %s to another card. The old card was only read and still holds everything.\r\n\r\n", p.System)
	} else if p.Original != "" {
		fmt.Fprintf(&s, "Plan for files from %s. Original backup %s holds the source files. Backup %s holds the initialized card before this transfer.\r\n\r\n", p.System, p.Original, b.ID)
	} else {
		fmt.Fprintf(&s, "Plan for the card from %s. Backup %s holds everything that was on the card.\r\n\r\n", p.System, b.ID)
	}
	if p.Warning != "" {
		fmt.Fprintln(&s, p.Warning)
	}
	fmt.Fprintf(&s, "%s (%d entries):\r\n", rest, len(p.Kept)+len(p.Details))
	for _, k := range append(p.Kept[:len(p.Kept):len(p.Kept)], p.Details...) {
		fmt.Fprintf(&s, "  %s\t%s\r\n", k.Path, k.Why)
	}
	fmt.Fprintf(&s, "\r\nOn the new card (%d):\r\n", len(p.Moves))
	for _, m := range p.Moves {
		if m.combine {
			fmt.Fprintf(&s, "  %s\t%s (combined with existing entries)\r\n", m.From, m.To)
		} else {
			fmt.Fprintf(&s, "  %s\t%s\r\n", m.From, m.To)
		}
	}
	if p.Next != "" {
		fmt.Fprintf(&s, "\r\nAfter installing %s, %s\r\n", p.Target, p.Next)
	}
	p.Report = name
	f, err := os.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if os.IsExist(err) {
		f, err = os.CreateTemp(filepath.Dir(name), filepath.Base(name)+".*.txt")
	}
	if err != nil {
		return err
	}
	p.Report = f.Name()
	defer f.Close()
	if _, err = f.WriteString(s.String()); err != nil {
		return err
	}
	return f.Sync()
}

// loss is what of the card as it is now may be gone for good.
type loss int

const (
	loseNothing loss = iota // it has to be saved first
	loseBird                // what was played since this backup was made
	loseAny                 // the card may even be another one
)

// goBack puts the old card back. keep, when given, first saves the card as it
// is now, so what was played on birdOS isn't lost either.
// With report the old files are then compared one by one.
func goBack(cardPath, backup, keep, report string, lose loss, say func(string) Progress) error {
	if err := apart(cardPath, backup, keep, report); err != nil {
		return err
	}
	for _, f := range []string{cardPath, backup, keep} {
		if report != "" && f != "" && sameFile(f, report) {
			return errors.New("the list needs a file of its own, not that of a backup")
		}
	}
	card, err := openCard(cardPath, true)
	if err != nil {
		return err
	}
	defer closeCard(card)
	if err := goBackOn(card, backup, keep, lose, say); err != nil || report == "" {
		return err
	}
	return compareWith(card, backup, report, say)
}

func sameFile(a, b string) bool {
	x, e1 := os.Stat(a)
	y, e2 := os.Stat(b)
	return filepath.Clean(a) == filepath.Clean(b) || e1 == nil && e2 == nil && os.SameFile(x, y)
}

func goBackOn(card Card, backup, keep string, lose loss, say func(string) Progress) error {
	b, err := openBackup(backup)
	if err != nil {
		return err
	}
	defer b.Close()
	s, err := study(card)
	if err != nil {
		return err
	}
	id, half := s.id, s.half
	switch {
	case half && id != b.ID:
		return errOtherBackup
	case !half && keep == "" && lose == loseNothing:
		return errors.New("what was played on this card since would be lost. Save the card first, or say that it may go")
	case !half && keep == "" && lose == loseBird && id != b.ID:
		return errors.New("this card was not made from this backup. Everything on it would be lost")
	case card.Size() < b.Size:
		return fmt.Errorf("this card is smaller than the old one (%s)", human(b.Size))
	}
	if err := b.verify(nil, say("verify")); err != nil {
		return err
	}
	// A snapshot taken after an interrupted, unsaved install can hold
	// useful bytes, but publishing its mark would never finish a restore.
	if id, err := recoveryMark(b); err != nil {
		return err
	} else if id != "" {
		return errors.New("this backup holds an unfinished card. Choose a whole backup or start the installation again")
	}
	if keep != "" && !half {
		if err := saveNow(card, keep, say); err != nil {
			return err
		}
	}
	// Update the recorded path even if the person moved the file.
	rec := recorded(b.ID)
	rec.Returning = true
	if err = recordBackup(b, rec); err != nil {
		return err
	}
	return putBack(card, b, say)
}

// saveNow backs the card up as it is. A file that is already there is from a
// run that was cut off, and has to hold exactly this card.
func saveNow(card Card, keep string, say func(string) Progress) error {
	k, err := snapshot(card, keep, say)
	if errors.Is(err, errChanged) || errors.Is(err, errOtherBackup) {
		return errOtherSave
	}
	if err != nil {
		return err
	}
	defer k.Close()
	return rememberBackup(k, "", "")
}

var errOtherSave = errors.New("there is already a file of that name, and it is not of this card as it is now. Choose another name")
