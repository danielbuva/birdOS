// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"compress/flate"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"sync"
	"time"
)

// A backup is one file: every byte of the card that matters, in checked and
// packed pieces, then the list of pieces, then a fixed end. It can be read as
// if it were the card, so everything after the backup uses only the backup.
//
//	"BIRDBAK1", pieces, header (JSON), list (64 bytes each), end (64 bytes)
//
// The end is written last and the file gets its name last. A backup without
// them is not a backup.
const backupMagic = "BIRDBAK1"
const piece = 1 << 20

// Zero pieces are very common on a new image. Keep them in the index and
// compare their bytes too, without repeatedly hashing the same megabyte.
var emptyPiece [piece]byte
var emptyDigest = sha256.Sum256(emptyPiece[:])

// Recycle read buffers only after all users of that piece have finished.
// Unknown space behind the last partition can be most of the card.
var buffers = sync.Pool{New: func() any { return new([piece]byte) }}

func digest(data []byte) [32]byte {
	if len(data) == piece && bytes.Equal(data, emptyPiece[:]) {
		return emptyDigest
	}
	return sha256.Sum256(data)
}

const rowSize = 64

type row struct { // as stored: seven numbers would be fewer, but this is plain
	off    int64
	length uint32
	packed uint32 // 0: all zeros, nothing stored. Equal to length: stored as it is
	at     int64
	sum    [32]byte
}

func (r row) encode(b []byte) {
	le.PutUint64(b, uint64(r.off))
	le.PutUint32(b[8:], r.length)
	le.PutUint32(b[12:], r.packed)
	le.PutUint64(b[16:], uint64(r.at))
	copy(b[24:], r.sum[:])
}

func decodeRow(b []byte) (r row) {
	r = row{off: int64(le.Uint64(b)), length: le.Uint32(b[8:]), packed: le.Uint32(b[12:]), at: int64(le.Uint64(b[16:]))}
	copy(r.sum[:], b[24:])
	return
}

// Header says what the backup is of. ID names the backup on the new card.
type Header struct {
	ID     string    `json:"id"`
	Made   time.Time `json:"made"`
	System string    `json:"system"`
	Size   int64     `json:"size"`
	Moving *Moving   `json:"moving,omitempty"` // not a backup, see move.go
}

type Backup struct {
	Header
	f    *os.File
	rows []row

	mu    sync.Mutex
	cache map[int][]byte
	order []int
}

// Progress is called with the bytes done and expected. An error stops the work.
type Progress func(done, all int64) error

func pieces(spans []Span) (out []row) {
	for _, s := range spans {
		for off := s.Off; off < s.end(); {
			n := min(piece-off%piece, s.end()-off) // line up with the card
			out = append(out, row{off: off, length: uint32(n)})
			off += n
		}
	}
	return
}

func newID() string {
	b := make([]byte, 8)
	rand.Read(b)
	return hex.EncodeToString(b)
}

// each runs work on every piece with all cores and hands results on in order.
func each(n int, work func(int) (any, error), done func(int, any) error) error {
	type result struct {
		v   any
		err error
	}
	workers := min(16, max(runtime.GOMAXPROCS(0), 2))
	slots := make(chan chan result, workers)
	stop := make(chan struct{})
	var active sync.WaitGroup
	active.Add(1)
	defer func() { close(stop); active.Wait() }()
	go func() {
		defer active.Done()
		defer close(slots)
		for i := range n {
			c := make(chan result, 1)
			select {
			case slots <- c:
			case <-stop:
				return
			}
			active.Add(1)
			go func() {
				defer active.Done()
				v, err := work(i)
				c <- result{v, err}
			}()
		}
	}()
	i := 0
	for c := range slots {
		r := <-c
		if r.err == nil {
			r.err = done(i, r.v)
		}
		if r.err != nil {
			return r.err
		}
		i++
	}
	return nil
}

func makeBackup(card io.ReaderAt, used []Span, h Header, path string, progress Progress) (err error) {
	if _, err := os.Lstat(path); err == nil {
		return fmt.Errorf("%s is already there", path)
	}
	h.ID, h.Made = newID(), time.Now().UTC().Truncate(time.Second)
	f, err := os.CreateTemp(filepath.Dir(path), ".bird-backup-")
	if err != nil {
		return err
	}
	defer func() {
		f.Close()
		os.Remove(f.Name())
	}()
	magic := backupMagic
	if h.Moving != nil {
		magic = moveMagic
	}
	rows, all := pieces(used), total(used)
	if _, err := f.Write([]byte(magic)); err != nil {
		return err
	}
	at, done := int64(len(backupMagic)), int64(0)
	type packed struct {
		raw  *[piece]byte
		body []byte
		sum  [32]byte
	}
	// One reader at a time: cards and hard disks are fastest in order.
	var turn sync.Mutex
	next := make([]*[piece]byte, len(rows))
	taken := 0
	var readErr error
	take := func(i int) (*[piece]byte, error) {
		turn.Lock()
		defer turn.Unlock()
		for taken <= i {
			if readErr != nil {
				return nil, readErr
			}
			r := rows[taken]
			buf := buffers.Get().(*[piece]byte)
			if n, e := card.ReadAt(buf[:r.length], r.off); n != int(r.length) {
				if e == nil {
					e = io.ErrUnexpectedEOF
				}
				readErr = cardError{"read", r.off, e}
				return nil, readErr
			}
			next[taken] = buf
			taken++
		}
		buf := next[i]
		next[i] = nil
		return buf, nil
	}
	err = each(len(rows), func(i int) (any, error) {
		buf, err := take(i)
		if err != nil {
			return nil, err
		}
		b := buf[:rows[i].length]
		p := packed{raw: buf, sum: digest(b)}
		if p.sum != emptyDigest && !zero(b) {
			var out bytes.Buffer
			w, _ := flate.NewWriter(&out, flate.BestSpeed)
			w.Write(b)
			w.Close()
			if p.body = out.Bytes(); len(p.body) >= len(b)*31/32 {
				p.body = b
			}
		}
		return p, nil
	}, func(i int, v any) error {
		p := v.(packed)
		defer buffers.Put(p.raw)
		rows[i].sum, rows[i].packed, rows[i].at = p.sum, uint32(len(p.body)), at
		if _, err := f.Write(p.body); err != nil {
			return err
		}
		at += int64(len(p.body))
		done += int64(rows[i].length)
		return progress(done, all)
	})
	if err != nil {
		return err
	}
	head, err := json.Marshal(h)
	if err != nil {
		return err
	}
	list := make([]byte, len(head)+rowSize*len(rows))
	copy(list, head)
	for i, r := range rows {
		r.encode(list[len(head)+rowSize*i:])
	}
	end := make([]byte, 64)
	le.PutUint64(end, uint64(at))
	le.PutUint32(end[8:], uint32(len(head)))
	le.PutUint32(end[12:], uint32(len(rows)))
	sum := sha256.Sum256(append(append([]byte{}, end[:16]...), list...))
	copy(end[16:], sum[:])
	copy(end[56:], magic)
	if _, err := f.Write(append(list, end...)); err != nil {
		return err
	}
	if err := f.Sync(); err != nil {
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	forget(f.Name()) // the check has to read the drive, not this computer's memory
	// Link instead of rename, so a file that appeared meanwhile stays. FAT
	// and exFAT drives have no links.
	if os.Link(f.Name(), path) != nil {
		if _, err := os.Lstat(path); err == nil {
			return fmt.Errorf("%s is already there", path)
		}
		if err := os.Rename(f.Name(), path); err != nil {
			return err
		}
	}
	syncFolder(filepath.Dir(path))
	return nil
}

func syncFolder(path string) {
	if d, err := os.Open(path); err == nil {
		d.Sync() // Windows and some drives refuse. The file itself is synced
		d.Close()
	}
}

func zero(b []byte) bool {
	for len(b) >= 8 {
		if le.Uint64(b) != 0 {
			return false
		}
		b = b[8:]
	}
	for _, x := range b {
		if x != 0 {
			return false
		}
	}
	return true
}

func openBackup(path string) (*Backup, error) {
	b, err := openAny(path)
	if err == nil && b.Moving != nil {
		b.Close()
		return nil, fmt.Errorf("%s: not a complete backup", path)
	}
	return b, err
}

func openAny(path string) (*Backup, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	b, err := readBackup(f)
	if err != nil {
		f.Close()
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return b, nil
}

func readBackup(f *os.File) (*Backup, error) {
	bad := errors.New("not a complete backup")
	info, err := f.Stat()
	if err != nil {
		return nil, err
	}
	if info.Size() < 72 {
		return nil, bad
	}
	magic, err := readAt(f, 0, 8)
	if err != nil || string(magic) != backupMagic && string(magic) != moveMagic {
		return nil, bad
	}
	end, err := readAt(f, info.Size()-64, 64)
	if err != nil {
		return nil, err
	}
	at, headSize, count := int64(le.Uint64(end)), int64(le.Uint32(end[8:])), int64(le.Uint32(end[12:]))
	if string(end[56:]) != string(magic) || !zero(end[48:56]) || at < 8 || at+headSize+count*rowSize+64 != info.Size() {
		return nil, bad
	}
	list, err := readAt(f, at, headSize+count*rowSize)
	if err != nil {
		return nil, err
	}
	if sum := sha256.Sum256(append(append([]byte{}, end[:16]...), list...)); !bytes.Equal(sum[:], end[16:48]) {
		return nil, errDamaged
	}
	b := &Backup{f: f, cache: map[int][]byte{}}
	if err := json.Unmarshal(list[:headSize], &b.Header); err != nil || (b.Moving != nil) != (string(magic) == moveMagic) {
		return nil, bad
	}
	last, from := int64(0), int64(8)
	for i := range count {
		r := decodeRow(list[headSize+i*rowSize:])
		if r.off < last || r.off > b.Size-int64(r.length) || r.length == 0 || r.length > piece || r.packed > r.length || r.at != from {
			return nil, errDamaged
		}
		last, from = r.off+int64(r.length), from+int64(r.packed)
		b.rows = append(b.rows, r)
	}
	if !backupID.MatchString(b.ID) || b.Size < sector || b.Size > largest || len(b.rows) == 0 || b.rows[0].off != 0 || b.rows[0].length < sector || last > b.Size || from != at {
		return nil, errDamaged
	}
	return b, nil
}

func (b *Backup) Close() error { return b.f.Close() }

func (b *Backup) unpack(i int) ([]byte, error) {
	r := b.rows[i]
	if r.packed == 0 && r.length == piece && r.sum == emptyDigest {
		return emptyPiece[:], nil
	}
	out := make([]byte, r.length)
	if r.packed != 0 {
		body, err := readAt(b.f, r.at, int64(r.packed))
		if err != nil {
			return nil, err
		}
		if r.packed == r.length {
			out = body
		} else if _, err := io.ReadFull(flate.NewReader(bytes.NewReader(body)), out); err != nil {
			return nil, errDamaged
		}
	}
	if sha256.Sum256(out) != r.sum {
		return nil, errDamaged
	}
	return out, nil
}

// verify reads the whole backup from the disk again. With a card it also
// compares: does this card still hold what was backed up?
func (b *Backup) verify(card io.ReaderAt, progress Progress) error {
	var all, done int64
	for _, r := range b.rows {
		all += int64(r.length)
	}
	return each(len(b.rows), func(i int) (any, error) {
		if card != nil {
			buf := buffers.Get().(*[piece]byte)
			defer buffers.Put(buf)
			was := buf[:b.rows[i].length]
			if n, err := card.ReadAt(was, b.rows[i].off); n < len(was) {
				if err == nil {
					err = io.ErrUnexpectedEOF
				}
				return nil, err
			}
			if digest(was) != b.rows[i].sum {
				return nil, errChanged
			}
			return nil, nil
		}
		_, err := b.unpack(i)
		return nil, err
	}, func(i int, _ any) error {
		done += int64(b.rows[i].length)
		return progress(done, all)
	})
}

var errDamaged = errors.New("this backup file is damaged and can't be used. If you have another copy of it, choose that one")

var errChanged = errors.New("the card changed since this backup was made")

// ReadAt reads the backup as if it were the card. Space that was free on the
// card reads as zeros. Files on their way to another card have no such space.
func (b *Backup) ReadAt(p []byte, off int64) (int, error) {
	if off < 0 || off >= b.Size {
		return 0, io.EOF
	}
	want := p[:min(int64(len(p)), b.Size-off)]
	if b.Moving != nil && !b.holds(Span{off, int64(len(want))}) {
		return 0, fmt.Errorf("the copy of your files does not hold the place %d", off)
	}
	clear(want)
	for i := b.from(off); i < len(b.rows) && b.rows[i].off < off+int64(len(want)); i++ {
		data, err := b.cached(i)
		if err != nil {
			return 0, err
		}
		if d := b.rows[i].off - off; d >= 0 {
			copy(want[d:], data)
		} else {
			copy(want, data[-d:])
		}
	}
	if len(want) < len(p) {
		return len(want), io.EOF
	}
	return len(p), nil
}

// from is the first piece that ends behind a place.
func (b *Backup) from(off int64) int {
	return sort.Search(len(b.rows), func(i int) bool { return b.rows[i].off+int64(b.rows[i].length) > off })
}

func (b *Backup) cached(i int) ([]byte, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if d, ok := b.cache[i]; ok {
		return d, nil
	}
	d, err := b.unpack(i)
	if err != nil {
		return nil, err
	}
	if len(b.order) == 32 {
		delete(b.cache, b.order[0])
		b.order = b.order[1:]
	}
	b.cache[i], b.order = d, append(b.order, i)
	return d, nil
}
