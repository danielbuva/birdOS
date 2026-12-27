// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

// The cards come from kernel/rocknix/tests/test-converter.py.
func fixtures(t *testing.T) (cards []string, image string) {
	cards, _ = filepath.Glob(filepath.Join(os.Getenv("BIRD_CARDS"), "*.img"))
	if len(cards) == 0 {
		t.Skip("run kernel/rocknix/tests/test-converter.py")
	}
	return cards, os.Getenv("BIRD_IMAGE")
}

var errCut = errors.New("the power went")

// cutCard stops after some writes and tears the last one in half.
type cutCard struct {
	Card
	left, made int
}

func (c *cutCard) WriteAt(p []byte, off int64) (int, error) {
	if c.made++; c.left == 0 {
		n, _ := c.Card.WriteAt(p[:len(p)/2], off)
		return n, errCut
	}
	c.left--
	return c.Card.WriteAt(p, off)
}

func quiet(string) Progress { return func(int64, int64) error { return nil } }

func copyOf(t *testing.T, name string) imageCard {
	to := filepath.Join(t.TempDir(), "card.img")
	if out, err := exec.Command("cp", "--sparse=always", name, to).CombinedOutput(); err != nil {
		t.Fatal(string(out))
	}
	c, err := openCardImage(to, true)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { c.Close() })
	return c
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

// equalUsed compares every byte the old card used.
func equalUsed(t *testing.T, was, now Card) {
	t.Helper()
	c, err := look(was, was.Size())
	must(t, err)
	for _, s := range c.Used {
		a, b := make([]byte, mib), make([]byte, mib)
		for at := s.Off; at < s.end(); at += mib {
			n := min(mib, s.end()-at)
			_, e1 := was.ReadAt(a[:n], at)
			_, e2 := now.ReadAt(b[:n], at)
			if e1 != nil || e2 != nil || !bytes.Equal(a[:n], b[:n]) {
				t.Fatalf("the old card differs at %d", at)
			}
		}
	}
}

func TestCuts(t *testing.T) {
	cards, image := fixtures(t)
	for _, name := range cards {
		// Logical partitions, plain ones, and a card without a table.
		if !strings.Contains("knulli.img muos.img unknown.img", filepath.Base(name)) {
			continue
		}
		t.Run(filepath.Base(name), func(t *testing.T) {
			t.Parallel()
			was, err := openCard(name, false)
			must(t, err)
			defer was.Close()
			job := Job{Image: image, Backup: filepath.Join(t.TempDir(), "b")}
			whole := &cutCard{Card: copyOf(t, name), left: -1}
			_, err = job.runOn(whole, quiet)
			must(t, err)
			last := whole.made
			first, err := readAt(whole, 0, sector)
			must(t, err)
			for _, cut := range []int{0, 1, 2, 3, last / 2, last - 8, last - 2, last - 1} {
				card := copyOf(t, name)
				if _, err := job.runOn(&cutCard{Card: card, left: cut}, quiet); !errors.Is(err, errCut) {
					t.Fatalf("cut %d of %d: %v", cut, last, err)
				}
				// No computer may take a half written card for a whole one.
				// The very last write is one sector, which a card keeps or not.
				if head, _ := readAt(card, 0, sector); cut > 0 && cut < last-1 && head[510] == 0x55 {
					t.Fatalf("cut %d left a partition table", cut)
				}
				if cut == last-1 || cut == 0 {
					continue // half a sector is not something a card does
				}
				if _, err := (Job{Image: image, Backup: job.Backup + "none"}).runOn(card, quiet); err == nil {
					t.Fatal("a half card must ask for its backup")
				}
				if cut%2 == 0 { // finish it
					_, err := job.runOn(card, quiet)
					must(t, err)
					now, err := readAt(card, 0, sector)
					must(t, err)
					if !bytes.Equal(now, first) {
						t.Fatal("finishing gave another card")
					}
				}
				// Go back, with a cut there too.
				if err := goBackOn(&cutCard{Card: card, left: cut % 20}, job.Backup, "", loseBird, quiet); !errors.Is(err, errCut) {
					t.Fatal(err)
				}
				must(t, goBackOn(card, job.Backup, "", loseBird, quiet))
				equalUsed(t, was, card)
				card.Close()
				os.Remove(card.Name())
			}
		})
	}
}

// A damaged backup must never be written over a card, nor a card be touched
// when it can't work out.
func TestRefusals(t *testing.T) {
	cards, image := fixtures(t)
	dir := t.TempDir()
	name := cards[len(cards)-1]
	job := Job{Image: image, Backup: filepath.Join(dir, "b")}
	card := copyOf(t, name)
	never := &cutCard{Card: card, left: 0}
	refuse := func(why string, err error) {
		t.Helper()
		if err == nil || errors.Is(err, errCut) || never.made != 0 {
			t.Fatalf("%s: %v, %d writes", why, err, never.made)
		}
	}
	c, err := look(card, card.Size())
	must(t, err)
	must(t, makeBackup(card, c.Used, Header{Size: card.Size()}, job.Backup, quiet("")))
	good, err := os.ReadFile(job.Backup)
	must(t, err)
	for _, at := range []int{100, len(good) / 2, len(good) - 200, len(good) - 10} {
		bad := bytes.Clone(good)
		bad[at] ^= 1
		must(t, os.WriteFile(job.Backup, bad, 0o600))
		_, err := job.runOn(never, quiet)
		refuse("a flipped bit", err)
		refuse("going back with a flipped bit", goBackOn(never, job.Backup, "", loseAny, quiet))
	}
	must(t, os.WriteFile(job.Backup, good[:len(good)-1], 0o600))
	_, err = job.runOn(never, quiet)
	refuse("a short backup", err)
	must(t, os.WriteFile(job.Backup, good, 0o600))
	refuse("another card", goBackOn(never, job.Backup, "", loseBird, quiet))
	stopped := job
	stopped.Backup = filepath.Join(dir, "stopped")
	_, err = stopped.runOn(never, func(string) Progress { return func(int64, int64) error { return errStopped } })
	refuse("stopped", err)
	if left, _ := filepath.Glob(filepath.Join(dir, ".bird*")); len(left) != 0 {
		t.Fatal("scratch files stay behind", left)
	}
	_, err = Job{Image: image, SHA256: strings.Repeat("0", 64), Backup: job.Backup}.runOn(never, quiet)
	refuse("another image", err)
	_, err = Job{Image: name, Backup: job.Backup}.runOn(never, quiet)
	refuse("not birdOS", err)
	// The card changed after its backup was made.
	must(t, func() error { _, err := card.WriteAt([]byte("new"), 446+100000); return err }())
	_, err = job.runOn(never, quiet)
	refuse("a changed card", err)
	if _, err := openCard("/dev/null", true); err == nil {
		t.Fatal("a device was opened")
	}
}

// Damaged cards must end in an error or a whole backup, never in a crash.
func TestFresh(t *testing.T) {
	cards, image := fixtures(t)
	card := copyOf(t, cards[0])
	job := Job{Card: card.Name(), Image: image, Backup: filepath.Join(t.TempDir(), "old.birdbackup"), Answers: Answers{Fresh: true}}
	plan, err := job.runOn(card, quiet)
	must(t, err)
	c, err := look(card, card.Size())
	must(t, err)
	now, err := makePlan(c, card, &baseImage{cores: starts}, Answers{})
	must(t, err)
	if len(plan.Moves) > 0 || len(plan.Kept) == 0 || now.System != "birdos" || now.Counts["games"]+now.Counts["saves"]+now.Counts["listen"] > 0 {
		t.Fatalf("a fresh card has something on it: %+v, now %v", plan.Counts, now.Counts)
	}
	must(t, goBackOn(card, job.Backup, "", loseBird, quiet))
	old, err := openCard(cards[0], false)
	must(t, err)
	defer old.Close()
	equalUsed(t, old, card)

	// A card with nothing on it at all, as some are sold.
	name := filepath.Join(t.TempDir(), "blank.img")
	must(t, os.WriteFile(name, nil, 0o600))
	must(t, os.Truncate(name, 3<<30))
	blank, err := openCardImage(name, true)
	must(t, err)
	defer blank.Close()
	job.Card, job.Backup = name, filepath.Join(t.TempDir(), "blank.birdbackup")
	_, err = job.runOn(blank, quiet)
	must(t, err)
}

// Even an old window asking to skip the backup must not get a write.
// A fresh install interrupted at the same steps can still start again.
func TestUnsaved(t *testing.T) {
	cards, image := fixtures(t)
	card := copyOf(t, cards[0])
	job := Job{Card: card.Name(), Image: image, Backup: filepath.Join(t.TempDir(), "old.birdbackup"), Unsaved: true}
	was, err := readAt(card, 0, mib)
	must(t, err)
	if _, err := job.runOn(card, quiet); err == nil {
		t.Fatal("files to keep went without a backup")
	}
	job.Answers.Fresh = true
	if _, err := job.runOn(&cutCard{Card: card, left: 0}, quiet); err == nil || errors.Is(err, errCut) {
		t.Fatal("start fresh bypassed the backup")
	}
	job.Unsaved = false
	stopAt := func(stage string, after int) func(string) Progress {
		return func(now string) Progress {
			return func(int64, int64) error {
				if now == stage {
					if after--; after < 0 {
						return errStopped
					}
				}
				return nil
			}
		}
	}
	if _, err := job.runOn(card, stopAt("write", 0)); !errors.Is(err, errStopped) {
		t.Fatal(err)
	}
	if now, _ := readAt(card, 0, mib); !bytes.Equal(was, now) {
		t.Fatal("stopping before the first write changed the card")
	}
	for _, at := range []struct {
		stage string
		after int
	}{{"write", 1}, {"write", 3}, {"check", 0}} {
		if _, err := job.runOn(card, stopAt(at.stage, at.after)); !errors.Is(err, errStopped) {
			t.Fatal(at, err)
		}
		if id, half := whose(card, card.Size()); id == "" || !half || cutShort(card) {
			t.Fatalf("%v: a half done card is taken for %q %v", at, id, half)
		}
		if _, err := study(card); err != nil {
			t.Fatal(at, err)
		}
	}
	_, err = job.runOn(card, quiet)
	must(t, err)
	c, err := look(card, card.Size())
	must(t, err)
	now, err := makePlan(c, card, &baseImage{cores: starts}, Answers{})
	must(t, err)
	if cutShort(card) || now.System != "birdos" || now.Counts["games"]+now.Counts["saves"]+now.Counts["listen"] > 0 {
		t.Fatalf("not a fresh birdOS card: %s %v", now.System, now.Counts)
	}
	b, err := openBackup(job.Backup)
	must(t, err)
	defer b.Close()
	if !b.complete() {
		t.Fatal("incomplete backup of fresh install")
	}
	must(t, b.verify(nil, quiet("verify")))
	// A card that is half done with a backup still needs that backup.
	must(t, mark(card, newID()))
	if _, err := job.runOn(card, quiet); err == nil {
		t.Fatal("a card with a backup lost its way back")
	}
}

func TestInName(t *testing.T) {
	for name, want := range map[string]string{
		"/x/birdOS Installer 21BN-3": "21BN-3", `birdOS Installer 0010-5071-B324-VHY (2).exe`: "0010-5071-B324-VHY",
		"/a/birdOS Installer 27A 2.app/Contents/MacOS/bird-converter": "27A", "birdOS Installer.exe": "", "birdOS Installer (1).exe": "", "/usr/bin/bird-converter": "",
	} {
		if got := named(name); got != want {
			t.Errorf("%s: %q, not %q", name, got, want)
		}
	}
}

func TestDamage(t *testing.T) {
	cards, _ := fixtures(t)
	for _, name := range cards {
		card, err := openCard(name, false)
		must(t, err)
		defer card.Close()
		c, err := look(card, card.Size())
		must(t, err)
		seed := uint32(1)
		for _, v := range c.Volumes {
			if v.Bad != "" {
				continue
			}
			spans := v.Used
			for range 1500 {
				seed = seed*1664525 + 1013904223
				s := spans[int(seed>>8)%min(len(spans), 6)]
				// Most of what steers a file system is near its start.
				at := s.Off + int64(seed>>4)%min(s.Len, 3*mib)
				hurt := damaged{card, at, byte(seed >> 24)}
				readVolume(hurt, partition{v.Number, 0, v.Span})
			}
		}
	}
}

type damaged struct {
	io.ReaderAt
	at int64
	x  byte
}

func (d damaged) ReadAt(p []byte, off int64) (int, error) {
	n, err := d.ReaderAt.ReadAt(p, off)
	for i := d.at; i < d.at+4; i++ {
		if i >= off && i < off+int64(n) {
			p[i-off] ^= d.x | 1
		}
	}
	return n, err
}

func TestWindow(t *testing.T) {
	s := &server{secret: "s", host: "127.0.0.1:1"}
	try := func(host, path, secret string) int {
		r := httptest.NewRequest("POST", path, strings.NewReader("{}"))
		r.Host = host
		r.Header.Set("X-Secret", secret)
		w := httptest.NewRecorder()
		s.handler().ServeHTTP(w, r)
		return w.Code
	}
	if try("127.0.0.1:1", "/state", "s") != http.StatusOK || try("evil.example:1", "/state", "s") != http.StatusForbidden ||
		try("127.0.0.1:1", "/convert", "x") != http.StatusForbidden || try("127.0.0.1:1", "/convert", "") != http.StatusForbidden {
		t.Fatal("the window answers strangers")
	}
}

func TestNames(t *testing.T) {
	// What system_for, on the handheld, says to the same names.
	var names map[string]string
	must(t, json.Unmarshal([]byte(os.Getenv("BIRD_NAMES")), &names))
	for name, want := range names {
		if got := systemFor(name); got != want {
			t.Errorf("%s: %q, not %q", name, got, want)
		}
	}
	if relative("MEDIA/LISTEN/a", "MEDIA/LISTEN/b/c.mp3") != "../b/c.mp3" || safeName("a:b. ") != "a_b__" {
		t.Error("names")
	}
}
