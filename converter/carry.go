// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path"
	"path/filepath"
	"strings"
)

// Most systems create or resize their user partition on first start. Wait
// for its actual layout, then bring files from the original backup. The
// initialized card gets a different backup, which can undo this step alone.
type transfer struct {
	*Plan
	data  *Volume
	add   changes
	close func()
}

func (t *transfer) Close() {
	if t.close != nil {
		t.close()
	}
}

func initialized(c *Contents, target string) (*Volume, error) {
	if target == "nextui" {
		return baseStorage(c)
	}
	var data *Volume
	for _, v := range c.Volumes {
		if v.Span.Off < sector || v.Bad != "" || v.Whole != "" || dataSystem(detect(&Contents{Volumes: []*Volume{v}})) != target {
			continue
		}
		roms, system := false, false
		for _, f := range v.Files {
			// The updater can create .system before it finishes unpacking.
			if target == "baseos" && !f.Dir && strings.EqualFold(f.Path, "MinUI.zip") {
				return nil, errors.New("NextUI setup is still pending. Finish starting it on the handheld and shut down before bringing files")
			}
			if f.Dir {
				switch strings.ToLower(f.Path) {
				case "roms":
					roms = true
				case "etc", "usr", "sbin":
					system = true
				}
			}
		}
		if !roms || system {
			continue
		}
		if data != nil {
			return nil, errors.New("more than one partition could hold the games")
		}
		data = v
	}
	if data == nil {
		return nil, fmt.Errorf("no separate, clean %s data partition with a games folder. Finish first start on the handheld and shut it down before bringing files over", systemNames[target])
	}
	return data, nil
}

// The planner has resolved saves from the source with its usual rule.
// Only a recognized game list can grow. Never replace existing saves. In
// particular, don't attach progress to a different ROM with the same name.
func (p *Plan) additions(r io.ReaderAt, v *Volume) error {
	existing := map[string]*File{}
	for i := range v.Files {
		f := &v.Files[i]
		existing[strings.ToLower(f.Path)] = f
	}
	var keep []Move
	for _, m := range p.Moves {
		key := strings.ToLower(m.To)
		f := existing[key]
		why := ""
		if f != nil {
			switch {
			case !f.Dir && f.Odd == "" && same(m.open(), f.open(r), m.size == f.Size):
				why = "An identical file is already on the card at " + m.To
			case m.Kind == "games":
				return fmt.Errorf("a different game already uses %s. Move it aside before bringing over this game and its saves", m.To)
			case m.Kind == "saves":
				why = "Two different saves for this game. The card already has " + m.To
			default:
				ok, err := p.combine(&m, r, f)
				if err != nil {
					return err
				}
				if !ok {
					why = "A different file already uses " + m.To
				} else if !m.combine {
					why = "These entries are already on the card in " + m.To
				}
			}
		} else if p.Target == "muos" && (m.Kind == "checksums" && existing[strings.TrimSuffix(key, ".sum")] != nil || m.Kind == "saves" && existing[key+".sum"] != nil) {
			why = "This Pickles save or its checksum is already on the card"
		} else if p.Target == "stock" && m.Kind == "favorites" && existing[path.Dir(key)] == nil {
			why = "This stock card has no known RetroArch favorites folder"
		}
		if why != "" {
			p.remove(m, why)
			continue
		}
		keep = append(keep, m)
	}
	p.Moves = keep
	return nil
}

func (j Job) planCarry(old *Backup, r io.ReaderAt, c *Contents) (*transfer, error) {
	if j.Target == "nextui" {
		return j.planNextUI(r, c)
	}
	target := dataSystem(j.Target)
	if destinations[target] == nil {
		return nil, errors.New("choose a supported destination system for the files")
	}
	v, err := initialized(c, target)
	if err != nil {
		return nil, err
	}
	if target == "paperplane" {
		first, err := readAt(r, 0, sector)
		if err != nil {
			return nil, err
		}
		if v.Number != 3 || v.Kind != "FAT32" || v.Label != "GAMES" || v.Span.Off != paperGames*sector || first[482] != 0x0c || v.Span.Len%(2*sector) != 0 {
			return nil, errors.New("PaperPlane GAMES has not finished setting up")
		}
	}
	src, err := look(old, old.Size)
	if err != nil {
		return nil, err
	}
	d, err := destinations[target].configured(r, v)
	if err != nil {
		return nil, err
	}
	p, err := d.planFiles(src, old, j.Answers)
	if err != nil {
		return nil, err
	}
	p.Original = old.ID
	if err = p.additions(r, v); err != nil {
		return nil, err
	}
	t := &transfer{Plan: p, data: v}
	if len(p.Moves) == 0 {
		p.Next = "No new files can be added with these choices. Read the list of files left in the original backup."
		return t, nil
	}
	switch v.Kind {
	case "ext4":
		if err = apart(j.Card, os.TempDir()); err == nil {
			err = t.appendExt(r)
		}
		if err != nil {
			t.Close()
		}
	case "FAT32", "exFAT":
		t.add, err = appendFAT(r, v, p.Moves)
	default:
		return nil, fmt.Errorf("cannot add files to this %s data partition", v.Kind)
	}
	if err != nil {
		return nil, err
	}
	p.Next = "Check your games and progress on the handheld. Keep both backups until you have done so."
	if target == "muos" {
		p.Next += " Use the emulator named in each Pickles save path."
	}
	return t, nil
}

func (j Job) sourceBackup() (*Backup, error) {
	if j.Target == "nextui" {
		if j.Unsaved || j.Source != "" || j.Backup == "" || sameFile(j.Card, j.Backup) ||
			j.Image != "" && (sameFile(j.Card, j.Image) || sameFile(j.Backup, j.Image)) {
			return nil, errors.New("adding NextUI needs the package and a separate backup of BaseOS")
		}
		return nil, apart(j.Card, j.Backup, j.Image)
	}
	if j.Unsaved || j.Answers.Fresh || j.Backup == "" || j.Source == "" || sameFile(j.Card, j.Source) || sameFile(j.Card, j.Backup) || sameFile(j.Source, j.Backup) {
		return nil, errors.New("bringing files needs a source backup and a separate backup of the initialized card")
	}
	if err := apart(j.Card, j.Source, j.Backup); err != nil {
		return nil, err
	}
	return openBackup(j.Source)
}

func (j Job) checkTransfer(id string, old *Backup) error {
	rec := recorded(id)
	sourceID := ""
	if old != nil {
		sourceID = old.ID
	}
	if rec.Returning || rec.SourceID != sourceID || rec.Target != dataSystem(j.Target) {
		return errOtherBackup
	}
	return nil
}

func (j Job) previewCarry(card Card, s *studied) (*Preview, error) {
	old, err := j.sourceBackup()
	if err != nil {
		return nil, err
	}
	if old != nil {
		defer old.Close()
	}
	var r io.ReaderAt = card
	c := s.c
	if s.half {
		if err = j.checkTransfer(s.id, old); err != nil {
			return nil, err
		}
		b, err := openBackup(j.Backup)
		if err != nil {
			return nil, err
		}
		defer b.Close()
		if b.ID != s.id || b.Size != card.Size() {
			return nil, errOtherBackup
		}
		c, err = look(b, b.Size)
		if err != nil {
			return nil, err
		}
		r = b
	}
	t, err := j.planCarry(old, r, c)
	if err != nil {
		return nil, err
	}
	defer t.Close()
	return &Preview{Plan: t.Plan, Used: total(c.Used), Free: freeSpace(filepath.Dir(j.Backup)), CardSize: card.Size(), Resume: s.half}, nil
}

func (j Job) carryOn(card Card, say func(string) Progress) (*Plan, error) {
	old, err := j.sourceBackup()
	if err != nil {
		return nil, err
	}
	if old != nil {
		defer old.Close()
	}
	id, err := recoveryMark(card)
	if err != nil {
		return nil, err
	}
	half := id != "" && id != unsaved
	if half {
		if err = j.checkTransfer(id, old); err != nil {
			return nil, err
		}
	} else {
		c, err := look(card, card.Size())
		if err != nil {
			return nil, err
		}
		if _, err = initialized(c, dataSystem(j.Target)); err != nil {
			return nil, err
		}
	}
	if old != nil {
		if err = old.verify(nil, say("source")); err != nil {
			return nil, err
		}
	} else if j.Image == "" {
		return nil, errors.New("choose the NextUI base package")
	}
	b, err := snapshot(card, j.Backup, say)
	if err != nil {
		return nil, err
	}
	defer b.Close()
	if old != nil && b.ID == old.ID {
		return nil, errOtherBackup
	}
	c, err := look(b, b.Size)
	if err != nil {
		return nil, err
	}
	t, err := j.planCarry(old, b, c)
	if err != nil {
		return nil, err
	}
	defer t.Close()
	size, err := t.add.check(t.data.Span)
	if err != nil {
		return nil, err
	}
	if err = writeReport(j.Backup+".txt", b, t.Plan); err != nil {
		return nil, err
	}
	if size == 0 {
		if half {
			return nil, errors.New("no files chosen. Put back the initialized card's backup to finish instead")
		}
		return t.Plan, nil
	}
	key, err := loaderKey(b, b.Size)
	if err != nil {
		return nil, err
	}
	rec := receipt{Target: t.Target, Loader: key}
	if old != nil {
		rec.Source, err = filepath.Abs(j.Source)
		if err != nil {
			return nil, err
		}
		rec.SourceID = old.ID
	}
	if err = recordBackup(b, rec); err != nil {
		return nil, err
	}
	first, err := readAt(b, 0, sector)
	if err != nil {
		return nil, err
	}
	stage := "write"
	if half {
		stage = "recover"
	}
	if err = say(stage)(0, 1); err != nil {
		return nil, err
	}
	if err = mark(card, b.ID); err != nil {
		return nil, err
	}
	if half {
		// The choices may have changed since the interruption. Undo even
		// writes to folders no longer in the new plan, under the same mark.
		if err = restoreData(card, b, t.data, say); err != nil {
			return nil, err
		}
	}
	w := &writer{card: card, all: size, progress: say("write"), buf: make([]byte, 0, piece)}
	if err = t.add.write(w); err != nil {
		return nil, err
	}
	if err = w.check(say("check")); err != nil {
		return nil, err
	}
	return t.Plan, finish(card, first)
}

func restoreData(card Card, b *Backup, v *Volume, say func(string) Progress) error {
	spans := merge(v.Used)
	a := changes{{spans, total(spans), func() io.Reader { return &spanReader{b, spans, 0, total(spans)} }}}
	size, err := a.check(v.Span)
	if err != nil {
		return err
	}
	w := &writer{card: card, all: size, progress: say("recover"), buf: make([]byte, 0, piece)}
	if err = a.write(w); err != nil {
		return err
	}
	return w.check(say("recover"))
}
