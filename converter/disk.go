// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"os"
	"slices"
	"sort"
	"time"
	"unicode/utf16"
)

const sector = 512
const mib = 1 << 20

var le = binary.LittleEndian

// Card is the whole card, or a file that stands for one.
type Card interface {
	io.ReaderAt
	io.WriterAt
	Sync() error
	Close() error
	Size() int64
}

type imageCard struct {
	*os.File
	size int64
}

func (c imageCard) Size() int64 { return c.size }

// Avoid turning a sparse file into gigabytes of allocated zeros. Check the
// existing bytes first. This optimization never applies to a physical drive.
func (c imageCard) WriteAt(p []byte, off int64) (int, error) {
	if len(p) == piece && bytes.Equal(p, emptyPiece[:]) {
		buf := buffers.Get().(*[piece]byte)
		defer buffers.Put(buf)
		if n, err := c.ReadAt(buf[:], off); err == nil && n == len(p) && bytes.Equal(p, buf[:]) {
			return n, nil
		}
	}
	return c.File.WriteAt(p, off)
}

func openCardImage(path string, write bool) (imageCard, error) {
	info, err := os.Stat(path)
	if err != nil {
		return imageCard{}, err
	}
	if !info.Mode().IsRegular() {
		return imageCard{}, fmt.Errorf("%s is not a card image, and not the name of a card such as disk6", path)
	}
	flags := os.O_RDONLY
	if write {
		flags = os.O_RDWR
	}
	f, err := os.OpenFile(path, flags, 0)
	return imageCard{f, info.Size()}, err
}

// Span is a run of bytes on the card. Off -1 is a hole that reads as zeros.
type Span struct{ Off, Len int64 }

func (s Span) end() int64 { return s.Off + s.Len }

// merge sorts spans and joins those that touch.
func merge(spans []Span) []Span {
	sort.Slice(spans, func(i, j int) bool { return spans[i].Off < spans[j].Off })
	var out []Span
	for _, s := range spans {
		if s.Len <= 0 || s.Off < 0 {
			continue
		}
		if n := len(out); n > 0 && s.Off <= out[n-1].end() {
			out[n-1].Len = max(out[n-1].end(), s.end()) - out[n-1].Off
		} else {
			out = append(out, s)
		}
	}
	return out
}

// near also joins spans with little between them. Reading on is faster than
// starting again, on every card.
func near(spans []Span) []Span {
	out := spans[:0]
	for _, s := range spans {
		if n := len(out); n > 0 && s.Off-out[n-1].end() <= 64<<10 {
			out[n-1].Len = s.end() - out[n-1].Off
		} else {
			out = append(out, s)
		}
	}
	return out
}

func total(spans []Span) (n int64) {
	for _, s := range spans {
		n += s.Len
	}
	return
}

// add appends a run, joining it to the one before when they touch.
func add(spans []Span, off, n int64) []Span {
	if k := len(spans); k > 0 && n > 0 {
		last := &spans[k-1]
		if off >= 0 && last.Off >= 0 && last.end() == off || off < 0 && last.Off < 0 {
			last.Len += n
			return spans
		}
	}
	return append(spans, Span{off, n})
}

// File is one file or folder found on a card.
type File struct {
	record int // FAT32 short entry or exFAT set, in bytes from the start of its folder
	Path   string
	Dir    bool
	Size   int64
	Time   time.Time
	Spans  []Span
	Data   []byte // small files some file systems keep inside their records
	Odd    string // why it can't be carried over: a link, a damaged file
}

type spanReader struct {
	r     io.ReaderAt
	spans []Span
	at    int64
	left  int64
}

func (s *spanReader) Read(p []byte) (int, error) {
	for s.left > 0 && len(s.spans) > 0 {
		n := min(int64(len(p)), s.left, s.spans[0].Len-s.at)
		if n == 0 {
			s.spans, s.at = s.spans[1:], 0
			continue
		}
		if s.spans[0].Off < 0 {
			clear(p[:n])
		} else if _, err := s.r.ReadAt(p[:n], s.spans[0].Off+s.at); err != nil {
			return 0, err
		}
		s.at += n
		s.left -= n
		return int(n), nil
	}
	if s.left > 0 {
		return 0, io.ErrUnexpectedEOF
	}
	return 0, io.EOF
}

// ReadAt is for a file nobody has read from yet, such as a zip whose list stands at its end.
func (s *spanReader) ReadAt(p []byte, off int64) (int, error) {
	if off < 0 || off >= s.left {
		return 0, io.EOF
	}
	t := &spanReader{s.r, s.spans, off, s.left - off}
	for len(t.spans) > 0 && t.at >= t.spans[0].Len {
		t.spans, t.at = t.spans[1:], t.at-t.spans[0].Len
	}
	n, err := io.ReadFull(t, p)
	if err == io.ErrUnexpectedEOF && t.left == 0 {
		err = io.EOF
	}
	return n, err
}

func (f *File) open(r io.ReaderAt) io.Reader {
	if f.Data != nil {
		return &spanReader{bytesAt(f.Data), []Span{{0, int64(len(f.Data))}}, 0, f.Size}
	}
	return &spanReader{r, f.Spans, 0, f.Size}
}

func (f *File) read(r io.ReaderAt, limit int64) ([]byte, error) {
	if f.Size > limit {
		return nil, fmt.Errorf("%s is too large to be a list", f.Path)
	}
	return io.ReadAll(f.open(r))
}

type bytesAt []byte

func (b bytesAt) ReadAt(p []byte, off int64) (int, error) {
	if off < 0 || off >= int64(len(b)) {
		return 0, io.EOF
	}
	n := copy(p, b[off:])
	if n < len(p) {
		return n, io.EOF
	}
	return n, nil
}

// Volume is one partition and what is on it.
type Volume struct {
	Number int
	Span   Span
	Kind   string // "FAT32", "exFAT", "ext4", ...
	Label  string
	Files  []File
	Used   []Span // what a complete backup needs of it
	Whole  string // why all of it has to be backed up
	Bad    string // why its files can't be read
}

func readAt(r io.ReaderAt, off int64, n int64) ([]byte, error) {
	if n < 0 || n > 512*mib || off < 0 {
		return nil, errors.New("damaged file system")
	}
	b := make([]byte, n)
	if k, err := r.ReadAt(b, off); int64(k) < n {
		if err == nil || err == io.EOF {
			err = io.ErrUnexpectedEOF
		}
		return nil, err
	}
	return b, nil
}

type partition struct {
	number int
	kind   byte
	span   Span
}

// bare says whether a card is one file system without a partition table, as
// some computers format it.
func bare(r io.ReaderAt, first []byte) bool {
	if string(first[3:11]) == "EXFAT   " || string(first[82:87]) == "FAT32" || string(first[54:58]) == "FAT1" {
		return true
	}
	ext, err := readAt(r, 1024, sector)
	return err == nil && first[510] != 0x55 && ext[56] == 0x53 && ext[57] == 0xef
}

// partitions reads an MBR with logical partitions, or a GPT.
func partitions(r io.ReaderAt, size int64) ([]partition, error) {
	mbr, err := readAt(r, 0, sector)
	if err != nil {
		return nil, err
	}
	if bare(r, mbr) {
		return []partition{{1, 0, Span{0, size}}}, nil
	}
	if mbr[510] != 0x55 || mbr[511] != 0xaa {
		return nil, errors.New("no partition table")
	}
	var out []partition
	put := func(number int, kind byte, start, length int64) error {
		s := Span{start * sector, length * sector}
		if start < 1 || length < 1 || s.end() > size {
			return fmt.Errorf("partition %d lies outside the card", number)
		}
		out = append(out, partition{number, kind, s})
		return nil
	}
	entry := func(b []byte, i int) (byte, int64, int64) {
		e := b[446+16*i:]
		return e[4], int64(le.Uint32(e[8:])), int64(le.Uint32(e[12:]))
	}
	for i := range 4 {
		kind, start, length := entry(mbr, i)
		switch kind {
		case 0:
		case 0xee:
			return gpt(r, size, put, &out)
		case 5, 0xf, 0x85:
			next, number := start, 5
			for steps := 0; ; steps++ {
				if steps == 64 {
					return nil, errors.New("the partition list never ends")
				}
				ebr, err := readAt(r, next*sector, sector)
				if err != nil {
					return nil, err
				}
				if ebr[510] != 0x55 || ebr[511] != 0xaa {
					return nil, errors.New("damaged partition list")
				}
				k, s, l := entry(ebr, 0)
				if k != 0 {
					if err := put(number, k, next+s, l); err != nil {
						return nil, err
					}
					number++
				}
				k, s, _ = entry(ebr, 1)
				if k == 0 {
					break
				}
				next = start + s
			}
		default:
			if err := put(i+1, kind, start, length); err != nil {
				return nil, err
			}
		}
	}
	return out, overlap(out)
}

func gpt(r io.ReaderAt, size int64, put func(int, byte, int64, int64) error, out *[]partition) ([]partition, error) {
	h, err := readAt(r, sector, sector)
	if err != nil {
		return nil, err
	}
	count, each := int64(le.Uint32(h[80:])), int64(le.Uint32(h[84:]))
	if string(h[:8]) != "EFI PART" || count > 1024 || each < 128 || each > 4096 {
		return nil, errors.New("damaged partition table")
	}
	list, err := readAt(r, int64(le.Uint64(h[72:]))*sector, count*each)
	if err != nil {
		return nil, err
	}
	// The H700 starts from sector 16, so on a card that Anbernic made its first
	// stage lies over the end of the list. Only what is before it are entries.
	const stage = 16 * sector
	if from := int64(le.Uint64(h[72:])) * sector; from < stage && from+count*each > stage {
		if b, err := readAt(r, stage, sector); err == nil && string(b[4:12]) == "eGON.BT0" {
			count = (stage - from) / each
		}
	}
	for i := range count {
		e := list[i*each:]
		if le.Uint64(e) == 0 && le.Uint64(e[8:]) == 0 {
			continue
		}
		first, last := int64(le.Uint64(e[32:])), int64(le.Uint64(e[40:]))
		if first < 0 || last > size/sector {
			return nil, fmt.Errorf("partition %d lies outside the card", i+1)
		}
		if err := put(int(i+1), 0, first, last-first+1); err != nil {
			return nil, err
		}
	}
	return *out, overlap(*out)
}

func overlap(parts []partition) error {
	s := append([]partition(nil), parts...)
	sort.Slice(s, func(i, j int) bool { return s[i].span.Off < s[j].span.Off })
	for i := 1; i < len(s); i++ {
		if s[i].span.Off < s[i-1].span.end() {
			return errors.New("two partitions overlap")
		}
	}
	return nil
}

// Contents is everything the converter knows about a card.
type Contents struct {
	Size    int64
	Volumes []*Volume
	Used    []Span // every byte that matters: all of these go into the backup
	Table   string // what is wrong with the partition table, if anything
}

// look reads the card without changing it. Whatever it does not understand
// is marked as used, so the backup always holds it.
func look(r io.ReaderAt, size int64) (*Contents, error) {
	c := &Contents{Size: size}
	parts, err := partitions(r, size)
	if err != nil {
		if size < sector {
			return nil, err
		}
		c.Table, c.Used = err.Error(), []Span{{0, size}}
		return c, nil
	}
	at := int64(0)
	sort.Slice(parts, func(i, j int) bool { return parts[i].span.Off < parts[j].span.Off })
	for _, p := range parts {
		c.Used = append(c.Used, Span{at, p.span.Off - at}) // loaders live between partitions
		at = p.span.end()
		v := readVolume(r, p)
		// On a damaged volume the list of used space may be wrong too.
		for i := range v.Files {
			f := &v.Files[i]
			if f.Odd != "" && !slices.Contains(harmless, f.Odd) {
				v.Whole = f.Path + " " + f.Odd
			}
			for _, s := range f.Spans {
				if s.Off >= 0 {
					v.Used = append(v.Used, s)
				}
			}
		}
		if v.Whole != "" || v.Bad != "" {
			v.Used = []Span{v.Span}
		}
		c.Used = append(c.Used, v.Used...)
		c.Volumes = append(c.Volumes, v)
	}
	// Behind the last partition: a table's copy at the very end, or nothing.
	c.Used = append(c.Used, Span{at, size - at})
	c.Used = near(merge(c.Used))
	return c, nil
}

const (
	oddLink = "is a link"
	oddKind = "is not a file"
	oddOwn  = "is part of the file system"
	oddCode = "is encrypted"
)

var harmless = []string{oddLink, oddKind, oddOwn, oddCode}

func readVolume(r io.ReaderAt, p partition) *Volume {
	v := &Volume{Number: p.number, Span: p.span}
	head, err := readAt(r, p.span.Off, min(p.span.Len, 4096))
	switch {
	case err != nil:
	case string(head[3:11]) == "EXFAT   ":
		v.Kind, err = "exFAT", readExFAT(r, v, head)
	case len(head) >= 2048 && le.Uint16(head[1024+56:]) == 0xef53:
		v.Kind, err = "ext4", readExt4(r, v, head[1024:2048])
	case head[510] == 0x55 && head[511] == 0xaa && le.Uint16(head[11:]) == sector && head[13] != 0 && head[16] != 0:
		err = readFAT(r, v, head)
	default:
		v.Kind, err = "unknown", errors.New("not a file system this app can read")
	}
	if err != nil {
		v.Bad, v.Files = err.Error(), nil
	}
	return v
}

func utf16le(b []byte) string {
	u := make([]uint16, len(b)/2)
	for i := range u {
		u[i] = le.Uint16(b[2*i:])
	}
	return string(utf16.Decode(u))
}

// dosTime decodes the time FAT and exFAT share. They store no time zone, or
// one we add afterward.
func dosTime(stamp uint32) time.Time {
	if stamp == 0 {
		return time.Time{}
	}
	return time.Date(int(stamp>>25)+1980, time.Month(stamp>>21&15), int(stamp>>16&31),
		int(stamp>>11&31), int(stamp>>5&63), int(stamp&31)*2, 0, time.UTC)
}

const maxFiles = 4 << 20 // a card with more is damaged, or not for a handheld
const maxDepth = 64
