// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"archive/zip"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/ulikunitz/xz"
)

func useTempRecords(t *testing.T) {
	for _, key := range []string{"XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HOME", "APPDATA", "LocalAppData", "USERPROFILE"} {
		t.Setenv(key, t.TempDir())
	}
}

func mbrEntry(b []byte, n int, kind byte, start, length int) {
	b[510], b[511] = 0x55, 0xaa
	e := b[446+(n-1)*16:]
	e[4] = kind
	le.PutUint32(e[8:], uint32(start))
	le.PutUint32(e[12:], uint32(length))
}

// The published digest is replaced only inside this test process. There is
// no environment variable, flag or HTTP parameter that changes the catalog.
func standIn(t *testing.T, r release, raw []byte) (string, []byte) {
	var buf bytes.Buffer
	var w io.WriteCloser
	var err error
	switch {
	case strings.HasSuffix(r.File, ".img.zip"):
		z := zip.NewWriter(&buf)
		g, e := z.Create("baseos.img")
		must(t, e)
		_, e = g.Write(raw)
		must(t, e)
		must(t, z.Close())
	case strings.HasSuffix(r.File, ".xz"):
		w, err = xz.NewWriter(&buf)
	case strings.HasSuffix(r.File, ".gz"):
		w = gzip.NewWriter(&buf)
	default:
		buf.Write(raw)
	}
	must(t, err)
	if w != nil {
		_, err = w.Write(raw)
		must(t, err)
		must(t, w.Close())
	}
	name := filepath.Join(t.TempDir(), r.File)
	must(t, os.WriteFile(name, buf.Bytes(), 0600))
	for i, old := range releases {
		if old.Target == r.Target {
			t.Cleanup(func() { releases[i] = old })
			r.Bytes, r.Minimum = int64(buf.Len()), int64(len(raw))
			r.Raw = fmt.Sprintf("%x", sha256.Sum256(raw))
			r.Digest = fmt.Sprintf("%x", sha256.Sum256(buf.Bytes()))
			releases[i] = r
			return name, buf.Bytes()
		}
	}
	t.Fatal("unknown target")
	return "", nil
}

func fakeImage(target string) []byte {
	raw := make([]byte, 3*mib)
	mbrEntry(raw, 1, 0xc, 2048, 2048)
	if target == "baseos" {
		mbrEntry(raw, 1, 0xee, 1, len(raw)/sector-1)
		h := raw[sector:]
		copy(h, "EFI PART")
		le.PutUint64(h[72:], 2)
		le.PutUint32(h[80:], 1)
		le.PutUint32(h[84:], 128)
		entry := raw[2*sector:]
		entry[0] = 1
		le.PutUint64(entry[32:], 2048)
		le.PutUint64(entry[40:], 4095)
		copy(raw[len(raw)-sector:], "EFI PART")
	}
	if target == "paperplane" { // both system partitions reach past EOF
		mbrEntry(raw, 2, 0x83, 4096, 3072)
		mbrEntry(raw, 4, 0x83, 7168, 512)
	}
	copy(raw[16*sector:], "made up loader for "+target)
	copy(raw[2*mib:], "system")
	return raw
}

func TestReleaseWrite(t *testing.T) {
	for _, r := range releases {
		t.Run(r.Target, func(t *testing.T) {
			useTempRecords(t)
			raw := fakeImage(r.Target)
			img, packed := standIn(t, r, raw)
			dir := t.TempDir()
			job := Job{Card: filepath.Join(dir, "copy.img"), Backup: filepath.Join(dir, "before.birdbackup"), Image: img, Target: r.Target}
			old := bytes.Repeat([]byte{0xaa}, 4*mib)
			must(t, os.WriteFile(job.Card, old[:len(raw)-sector], 0600))
			if _, err := job.run(quiet); !errors.Is(err, errFull) {
				t.Fatal("too small", err)
			}
			if _, err := os.Stat(job.Backup); !os.IsNotExist(err) {
				t.Fatal("saved before checking capacity")
			}
			if b, _ := os.ReadFile(job.Card); !bytes.Equal(b, old[:len(raw)-sector]) {
				t.Fatal("small card changed")
			}
			must(t, os.WriteFile(job.Card, old, 0600))
			bad := bytes.Clone(packed)
			bad[len(bad)/2] ^= 1
			must(t, os.WriteFile(img, bad, 0600))
			job.SHA256 = fmt.Sprintf("%x", sha256.Sum256(bad))
			if _, err := job.run(quiet); err == nil {
				t.Fatal("user sum overrode published checksum")
			}
			job.SHA256 = ""
			must(t, os.WriteFile(img, packed, 0600))
			p, err := job.preview()
			must(t, err)
			if p.Used == 0 || p.Next == "" || p.Target != r.Target {
				t.Fatal(p)
			}
			card, err := openCardImage(job.Card, true)
			must(t, err)
			defer card.Close()
			for _, stage := range []string{"backup", "verify", "write"} {
				_, err = job.runOn(card, func(s string) Progress {
					return func(int64, int64) error {
						if s == stage {
							return errStopped
						}
						return nil
					}
				})
				if !errors.Is(err, errStopped) {
					t.Fatal(stage, err)
				}
				if got, _ := os.ReadFile(job.Card); !bytes.Equal(got, old) {
					t.Fatal("changed before verified", stage)
				}
			}
			_, err = job.runOn(&cutCard{Card: card, left: 2}, quiet)
			if !errors.Is(err, errCut) {
				t.Fatal(err)
			}
			id, half := whose(card, card.Size())
			if !half || recorded(id).Path != job.Backup {
				t.Fatal("cannot find backup", id)
			}
			other := job
			other.Backup += ".other"
			if _, err = other.runOn(card, quiet); err == nil {
				t.Fatal("lost the mark")
			}
			plan, err := job.runOn(card, quiet)
			must(t, err)
			if plan.Report == "" || len(plan.Kept) == 0 {
				t.Fatal("no report")
			}
			want := bytes.Clone(old)
			copy(want, raw)
			clear(want[len(want)-33*sector:])
			if r.Target == "paperplane" {
				// Partition 4 begins after the image.
				clear(want[7168*sector : (7168+24)*sector])
				clear(want[7168*sector+64*1024 : 7168*sector+68*1024])
				clear(want[7680*sector : (7680+24)*sector])
				clear(want[7680*sector+64*1024 : 7680*sector+68*1024])
			}
			if got, _ := os.ReadFile(job.Card); !bytes.Equal(got, want) {
				t.Fatal("image, stale headers or unallocated space changed")
			}
			choices := suggestions(card)
			if len(choices) != 1 || choices[0].Own || choices[0].Path != job.Backup {
				t.Fatal(choices)
			}
			keep := job.Backup + ".new"
			err = goBackOn(&cutCard{Card: card, left: 2}, job.Backup, keep, loseNothing, quiet)
			if !errors.Is(err, errCut) {
				t.Fatal("restore cut", err)
			}
			if err = goBackOn(card, keep, "", loseAny, quiet); !errors.Is(err, errOtherBackup) {
				t.Fatal("wrong half card", err)
			}
			must(t, goBackOn(card, job.Backup, keep, loseNothing, quiet))
			if got, _ := os.ReadFile(job.Card); !bytes.Equal(got, old) {
				t.Fatal("restore differs")
			}
		})
	}
}

// The box that nothing on the card is needed: no backup, and after a cut only a new start.
func TestReleaseUnsaved(t *testing.T) {
	useTempRecords(t)
	r, err := published("paperplane")
	must(t, err)
	raw := fakeImage(r.Target)
	img, _ := standIn(t, r, raw)
	dir := t.TempDir()
	job := Job{Card: filepath.Join(dir, "card.img"), Backup: filepath.Join(dir, "none"), Image: img, Target: r.Target, Unsaved: true}
	must(t, os.WriteFile(job.Card, bytes.Repeat([]byte{0xaa}, 24*mib), 0600))
	card, err := openCardImage(job.Card, true)
	must(t, err)
	defer card.Close()
	if _, err = job.runOn(&cutCard{Card: card, left: 0}, quiet); err == nil || errors.Is(err, errCut) {
		t.Fatal("went without a backup and without being told", err)
	}
	job.Answers.Fresh = true
	if _, err = job.runOn(&cutCard{Card: card, left: 2}, quiet); !errors.Is(err, errCut) || !cutShort(card) {
		t.Fatal(err)
	}
	_, err = job.runOn(card, quiet)
	must(t, err)
	if got, _ := os.ReadFile(job.Card); !bytes.Equal(got[:len(raw)], raw) {
		t.Fatal("not the image")
	}
	if _, err := os.Lstat(job.Backup); err == nil {
		t.Fatal("there is a backup")
	}
	must(t, mark(card, newID())) // half done with a backup: that one is still needed
	if _, err = job.runOn(card, quiet); err == nil {
		t.Fatal("went over a card whose backup is needed")
	}
}

func TestReleaseEraseInventory(t *testing.T) {
	useTempRecords(t)
	r, err := published("knulli")
	must(t, err)
	img, _ := standIn(t, r, fakeImage(r.Target))
	card := fatFixture(t, sampleTree(t, exampleFiles("birdos")), 64*mib)
	j := Job{Card: card.Name(), Image: img, Backup: filepath.Join(t.TempDir(), "none"), Target: r.Target, Unsaved: true, Answers: Answers{Fresh: true}}
	p, err := j.runOn(card, quiet)
	must(t, err)
	if p.System != "birdos" || p.Report != "" || len(p.Moves) != 0 {
		t.Fatal(p)
	}
	for name := range exampleFiles("birdos") {
		expectKept(t, p, name, "erase the card without a backup")
	}
	if _, err := os.Stat(j.Backup); !os.IsNotExist(err) {
		t.Fatal("made a backup despite the erase choice", err)
	}
}

type roundTrip func(*http.Request) (*http.Response, error)

func (f roundTrip) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }

func TestReleaseSource(t *testing.T) {
	old := downloadClient.Transport
	defer func() { downloadClient.Transport = old }()
	for _, r := range releases {
		t.Run(r.Target, func(t *testing.T) {
			if r.Digest == "" {
				return
			}
			if !strings.HasPrefix(r.url(), "https://github.com/") || !strings.Contains(r.url(), "/releases/download/") || len(r.Digest) != 64 {
				t.Fatal(r)
			}
			_, packed := standIn(t, r, fakeImage(r.Target))
			r, _ = published(r.Target)
			downloadClient.Transport = roundTrip(func(req *http.Request) (*http.Response, error) {
				if req.URL.String() != r.url() {
					t.Fatal(req.URL)
				}
				return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(packed))}, nil
			})
			dir := t.TempDir()
			name, err := r.download(dir, quiet("get"))
			must(t, err)
			packed[0] ^= 1
			must(t, os.WriteFile(name, packed, 0600))
			if _, err = r.download(dir, quiet("get")); err == nil {
				t.Fatal("accepted damaged cache")
			}
			if _, err = r.download(t.TempDir(), quiet("get")); err == nil {
				t.Fatal("accepted damaged download")
			}
		})
	}
}

func TestStockNeedsConsent(t *testing.T) {
	useTempRecords(t)
	r, err := published("stock")
	must(t, err)
	dir := t.TempDir()
	if _, err := r.download(dir, quiet("get")); err == nil || !strings.Contains(err.Error(), "no published checksum") {
		t.Fatal(err)
	}
	raw := fakeImage("stock")
	j := Job{Card: filepath.Join(dir, "old.img"), Backup: filepath.Join(dir, "old.birdbackup"), Image: filepath.Join(dir, r.File), Target: r.Target}
	must(t, os.WriteFile(j.Card, make([]byte, 4*mib), 0600))
	must(t, os.WriteFile(j.Image, raw, 0600))
	if _, err := j.run(quiet); err == nil || !strings.Contains(err.Error(), noStockSum) {
		t.Fatal(err)
	}
	j.NoChecksum = true
	j.SHA256 = strings.Repeat("0", 64)
	if _, err := j.run(quiet); err == nil {
		t.Fatal("ignored the local checksum")
	}
	if _, err := os.Stat(j.Backup); !os.IsNotExist(err) {
		t.Fatal("started too soon")
	}
	j.SHA256 = fmt.Sprintf("%x", sha256.Sum256(raw))
	p, err := j.run(quiet)
	must(t, err)
	if !strings.Contains(p.Warning, noStockSum) || !strings.Contains(p.Warning, j.SHA256) {
		t.Fatal(p.Warning)
	}
}

func TestLocalUnpacked(t *testing.T) {
	for _, r := range releases {
		if r.Digest == "" {
			continue
		}
		t.Run(r.Target, func(t *testing.T) {
			if len(r.Raw) != 64 || r.Raw == r.Digest {
				t.Fatal("missing unpacked checksum")
			}
			raw := fakeImage(r.Target)
			standIn(t, r, raw)
			dir := t.TempDir()
			j := Job{Target: r.Target, Image: filepath.Join(dir, "my copy.IMG"), Backup: filepath.Join(dir, "old.birdbackup")}
			must(t, os.WriteFile(j.Image, raw, 0600))
			b, err := j.openBase(4 * mib)
			must(t, err)
			b.Close()
			raw[sector*30] ^= 1
			must(t, os.WriteFile(j.Image, raw, 0600))
			j.SHA256 = fmt.Sprintf("%x", sha256.Sum256(raw))
			if _, err := j.openBase(4 * mib); err == nil {
				t.Fatal("accepted a different image")
			}
		})
	}
}

// Refuse even a read in the gap. On a large card a pass over that space
// would dwarf the image write. This guard wraps only the write phase.
type guardGap struct{ Card }

func (c guardGap) inGap(off int64, n int) bool {
	return off+int64(n) > 8*mib && off < c.Size()-33*sector
}
func (c guardGap) ReadAt(p []byte, off int64) (int, error) {
	if c.inGap(off, len(p)) {
		return 0, errors.New("read unused space")
	}
	return c.Card.ReadAt(p, off)
}
func (c guardGap) WriteAt(p []byte, off int64) (int, error) {
	if c.inGap(off, len(p)) {
		return 0, errors.New("wrote unused space")
	}
	return c.Card.WriteAt(p, off)
}
func TestSkipUnusedSpace(t *testing.T) {
	dir := t.TempDir()
	cardName := filepath.Join(dir, "large.img")
	old := bytes.Repeat([]byte{0xa1}, 8*mib)
	clear(old[:sector])
	mbrEntry(old, 1, 0xc, 8192, 2048)
	must(t, os.WriteFile(cardName, old, 0600))
	must(t, os.Truncate(cardName, 64*1024*mib))
	card, err := openCardImage(cardName, true)
	must(t, err)
	defer card.Close()
	_, err = card.WriteAt([]byte("EFI PART"), card.Size()-sector)
	must(t, err)
	r, _ := published("baseos")
	img, _ := standIn(t, r, fakeImage(r.Target))
	j := Job{Target: r.Target, Image: img, Backup: filepath.Join(dir, "before")}
	b, err := j.openBase(card.Size())
	must(t, err)
	defer b.Close()
	must(t, writeImage(guardGap{card}, b, card, newID(), quiet))
	// Skipping that space while writing doesn't make it disposable in
	// a later backup. The system hasn't started and claimed the tail.
	unstarted, err := look(guardGap{card}, card.Size())
	must(t, err)
	if got := total(unstarted.Used); got != card.Size() {
		t.Fatalf("counted %d of %d bytes before first start", got, card.Size())
	}
	for _, at := range []int64{4 * mib, card.Size() - sector} {
		got, err := readAt(card, at, sector)
		must(t, err)
		if !zero(got) {
			t.Fatal("stale header", at)
		}
	}
}

func TestRestoreOverGPT(t *testing.T) {
	useTempRecords(t)
	card := partitioned(t, sampleTree(t, exampleFiles("knulli")), "FAT32", "OLD")
	name := filepath.Join(t.TempDir(), "old.birdbackup")
	b, err := snapshot(card, name, quiet)
	must(t, err)
	defer b.Close()
	// An image with a secondary table inside the free part of the old
	// filesystem, plus another one left at the actual end.
	const imageEnd = 44 * mib
	const table = 33 * sector
	gpt := fakeImage("baseos")
	le.PutUint64(gpt[sector+32:], imageEnd/sector-1)
	le.PutUint32(gpt[sector+80:], 128)
	_, err = card.WriteAt(gpt[:2*sector], 0)
	must(t, err)
	for _, end := range []int64{imageEnd, card.Size()} {
		spare := bytes.Repeat([]byte{0x68}, table+sector)
		copy(spare[table:], "EFI PART")
		_, err = card.WriteAt(spare, end-table-sector)
		must(t, err)
	}
	// Interrupt one of the header clears. The primary must remain
	// available for rediscovery until both obsolete copies are gone.
	if err = goBackOn(&cutCard{Card: card, left: 1}, name, "", loseAny, quiet); !errors.Is(err, errCut) {
		t.Fatal(err)
	}
	must(t, goBackOn(card, name, "", loseAny, quiet))
	must(t, b.verify(card, quiet("compare")))
	for _, end := range []int64{imageEnd, card.Size()} {
		data, err := readAt(card, end-table-sector, table+sector)
		must(t, err)
		if !zero(data[sector:]) || !bytes.Equal(data[:sector], bytes.Repeat([]byte{0x68}, sector)) {
			t.Fatal("wrong range cleared", end)
		}
	}
}

func TestBirdTail(t *testing.T) {
	useTempRecords(t)
	card := fatFixture(t, sampleTree(t, exampleFiles("stock")), 64*mib)
	sentinel := bytes.Repeat([]byte{0x9b}, sector)
	at := card.Size() - 34*sector
	_, err := card.WriteAt(sentinel, at)
	must(t, err)
	_, err = card.WriteAt([]byte("EFI PART"), card.Size()-sector)
	must(t, err)
	j := Job{Card: card.Name(), Image: birdFixture(t), Backup: filepath.Join(t.TempDir(), "old.birdbackup")}
	_, err = j.run(quiet)
	must(t, err)
	tail, err := readAt(card, at, 34*sector)
	must(t, err)
	if !bytes.Equal(tail[:sector], sentinel) || !zero(tail[sector:]) {
		t.Fatal("cleared the wrong bytes")
	}
}

func TestCapacityBeforeDownload(t *testing.T) {
	useTempRecords(t)
	prev := downloadClient.Transport
	defer func() { downloadClient.Transport = prev }()
	downloadClient.Transport = roundTrip(func(*http.Request) (*http.Response, error) {
		t.Error("requested an image for a card that cannot hold it")
		return nil, errFull
	})
	for _, r := range releases {
		if r.Digest == "" {
			continue
		} // stock needs the user's local file
		t.Run(r.Target, func(t *testing.T) {
			if r.Minimum < r.Bytes {
				t.Fatal("missing the capacity bound")
			}
			dir := t.TempDir()
			j := Job{Target: r.Target, Backup: filepath.Join(dir, "old.birdbackup")}
			if _, err := j.openBase(r.Minimum - sector); !errors.Is(err, errFull) {
				t.Fatal("checked file first", err)
			}
			card := filepath.Join(dir, "small.img")
			must(t, os.WriteFile(card, make([]byte, 2*mib), 0600))
			p := person{t, &server{secret: "test", host: "localhost"}}
			defer p.s.release()
			p.look(card)
			if bad := p.ask("convert", j, nil); bad != "" {
				t.Fatal(bad)
			}
			if s := p.wait(""); s.Touched || !strings.Contains(s.Failed, "needs at least") {
				t.Fatal(s)
			}
			if _, err := os.Stat(j.Backup); !os.IsNotExist(err) {
				t.Fatal("saved a card too small")
			}
		})
	}
}
