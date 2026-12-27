// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

// A foreign image has no Bird/library/converted.json. Publish the path on
// this computer before marking the card, even when called from the CLI.
// During a write the sector supplies the exact ID. After first start the
// loader can suggest several backups. It never proves ownership.
type receipt struct {
	Source, SourceID string // bringing files after first start
	Returning        bool
	ID               string
	Path             string
	Target           string
	Loader           string
	Size             int64
}

var backupID = regexp.MustCompile("^[0-9a-f]{16}$")

func recordsDir() (string, error) {
	dir, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(dir, "birdOS Installer", "backups"), nil
}

func loaderKey(r io.ReaderAt, size int64) (string, error) {
	// The MBR, boot counters and partition sizes can change on first start.
	// Only use this hint for recommendations, never to authorize a write.
	b, err := readAt(r, 16*sector, min(64*1024, size-16*sector))
	if err != nil {
		return "", err
	}
	return fmt.Sprintf("%x", sha256.Sum256(b)), nil
}

func rememberBackup(b *Backup, target, loader string) error {
	return recordBackup(b, receipt{Target: target, Loader: loader})
}

func recordBackup(b *Backup, rec receipt) error {
	dir, err := recordsDir()
	if err != nil {
		return err
	}
	if err = os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	path, err := filepath.Abs(b.f.Name())
	if err != nil {
		return err
	}
	rec.ID, rec.Path, rec.Size = b.ID, path, b.Size
	if !backupID.MatchString(rec.ID) {
		return errDamaged
	}
	f, err := os.CreateTemp(dir, ".record-*")
	if err != nil {
		return err
	}
	defer func() { f.Close(); os.Remove(f.Name()) }()
	if err = json.NewEncoder(f).Encode(rec); err != nil {
		return err
	}
	if err = f.Sync(); err != nil {
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	dest := filepath.Join(dir, rec.ID+".json")
	if err = os.Rename(f.Name(), dest); err != nil {
		return err
	}
	syncFolder(dir)
	if readReceipt(dest) != rec {
		return errors.New("could not remember the backup. The card has not been changed")
	}
	return nil
}

func readReceipt(name string) receipt {
	var rec receipt
	raw, err := os.ReadFile(name)
	if err != nil || json.Unmarshal(raw, &rec) != nil || filepath.Base(name) != rec.ID+".json" || !backupID.MatchString(rec.ID) {
		return receipt{}
	}
	return rec
}

func recorded(id string) receipt {
	dir, err := recordsDir()
	if err != nil || !backupID.MatchString(id) {
		return receipt{}
	}
	return readReceipt(filepath.Join(dir, id+".json"))
}

func (r receipt) about(own bool) *About {
	b, err := openBackup(r.Path)
	if err != nil {
		return nil
	}
	defer b.Close()
	if b.ID != r.ID || b.Size != r.Size {
		return nil
	}
	a := oldBackup{r.Path, b.ID, b.System, b.Made}.about(own)
	return &a
}

func suggestions(card Card) []About {
	dir, err := recordsDir()
	if err != nil {
		return nil
	}
	key, err := loaderKey(card, card.Size())
	if err != nil {
		return nil
	}
	files, _ := filepath.Glob(filepath.Join(globless(dir), "*.json"))
	var out []About
	for _, file := range files {
		r := readReceipt(file)
		if r.Size == card.Size() && r.Loader == key {
			if a := r.about(false); a != nil {
				out = append(out, *a)
			}
		}
	}
	slices.SortFunc(out, func(a, b About) int { return strings.Compare(b.Made, a.Made) })
	return out
}

// After first start even the loader can change. Leave every recorded
// backup findable by its date, system and path. Do not treat an entry in
// this catalog as a match, or preselect it for restoration.
func otherRecords(shown []About) []About {
	dir, err := recordsDir()
	if err != nil {
		return nil
	}
	omit := map[string]bool{}
	for _, b := range shown {
		omit[b.Path] = true
	}
	files, _ := filepath.Glob(filepath.Join(globless(dir), "*.json"))
	var out []About
	for _, file := range files {
		r := readReceipt(file)
		if r.Path == "" || omit[r.Path] {
			continue
		}
		if a := r.about(false); a != nil {
			out = append(out, *a)
		}
	}
	slices.SortFunc(out, func(a, b About) int { return strings.Compare(b.Made, a.Made) })
	return out
}
