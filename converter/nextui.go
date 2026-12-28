// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"archive/zip"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

// BaseOS 1.7.2 expand-storage grows and reformats p7, then writes its
// example configuration. Installing a frontend before that would lose it.
func baseStorage(c *Contents) (*Volume, error) {
	for _, v := range c.Volumes {
		if v.Number != 7 || v.Kind != "FAT32" || v.Label != "BASEOS" || v.Span.Len <= 64*mib ||
			c.Size-v.Span.end() > 2*mib || v.Bad != "" || v.Whole != "" {
			continue
		}
		configured := false
		for _, f := range v.Files {
			switch strings.ToLower(f.Path) {
			case "baseos.conf":
				configured = !f.Dir
			case ".system", "minui.zip", "h700/dmenu.bin":
				return nil, errors.New("BASEOS already has a frontend or a pending installation. Start it before bringing your files")
			}
		}
		if configured {
			return v, nil
		}
	}
	return nil, errors.New("start BaseOS with TF2 empty. Shut down at ADD FRONTEND TO SD CARD before adding NextUI to BASEOS")
}

func (j Job) planNextUI(r io.ReaderAt, c *Contents) (*transfer, error) {
	v, err := baseStorage(c)
	if err != nil {
		return nil, err
	}
	h, err := readAt(r, sector, sector)
	if err != nil {
		return nil, err
	}
	if string(h[:8]) != "EFI PART" {
		return nil, errors.New("the BaseOS card needs its GPT partition table")
	}
	p := &Plan{System: "baseos", Target: "nextui", Counts: map[string]int{}, Next: nextUI.Next}
	t := &transfer{Plan: p, data: v}
	if j.Image == "" {
		return t, nil
	} // metadata-only preview before choosing a local file
	in, err := os.Open(j.Image)
	if err != nil {
		return nil, err
	}
	defer in.Close()
	info, err := in.Stat()
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() || info.Size() != nextUI.Bytes {
		return nil, fmt.Errorf("choose the complete %s from %s", nextUI.File, nextUI.Page)
	}
	// Pin the bytes actually used. Decode the outer archive only. Stage
	// streams in one private file, never extract paths on the computer.
	tmp, err := os.CreateTemp(filepath.Dir(j.Backup), ".nextui-")
	if err != nil {
		return nil, err
	}
	t.close = func() { tmp.Close(); os.Remove(tmp.Name()) }
	success := false
	defer func() {
		if !success {
			t.Close()
		}
	}()
	if _, err = io.CopyN(tmp, in, nextUI.Bytes); err != nil {
		return nil, err
	}
	if _, err = checkDigest(tmp, nextUI, j.SHA256); err != nil {
		return nil, err
	}
	z, err := zip.NewReader(tmp, nextUI.Bytes)
	if err != nil {
		return nil, err
	}
	exists := map[string]*File{}
	for i := range v.Files {
		f := &v.Files[i]
		exists[strings.ToLower(f.Path)] = f
	}
	at := nextUI.Bytes
	var frontend, launcher bool
	for _, entry := range z.File {
		dir := entry.FileInfo().IsDir()
		name := strings.TrimSuffix(entry.Name, "/")
		if !fs.ValidPath(name) || name == "." || !dir && !entry.Mode().IsRegular() || entry.Mode()&os.ModeSymlink != 0 {
			return nil, fmt.Errorf("unsupported name in the NextUI package: %q", entry.Name)
		}
		m := Move{Kind: "frontend", From: entry.Name, To: name, time: entry.Modified}
		if f := exists[strings.ToLower(name)]; f != nil {
			if dir && f.Dir {
				continue
			}
			// Both projects include a README. Keep both.
			if name != "README.txt" || f.Dir || exists["nextui readme.txt"] != nil {
				return nil, fmt.Errorf("%s already exists on BASEOS", name)
			}
			m.To = "NextUI README.txt"
		}
		if dir {
			m.Kind = "folders"
		} else {
			if entry.UncompressedSize64 > 0xffffffff || entry.UncompressedSize64 > uint64(v.Span.Len-p.Bytes) {
				return nil, errFull
			}
			src, err := entry.Open()
			if err != nil {
				return nil, err
			}
			n, err := io.Copy(tmp, io.LimitReader(src, int64(entry.UncompressedSize64)+1))
			closeErr := src.Close()
			if err != nil {
				return nil, err
			}
			if closeErr != nil {
				return nil, closeErr
			}
			if uint64(n) != entry.UncompressedSize64 {
				return nil, io.ErrUnexpectedEOF
			}
			pos := at
			m.size = n
			m.open = func() io.Reader { return io.NewSectionReader(tmp, pos, n) }
			at += n
			if name == "MinUI.zip" && n > 0 {
				frontend = true
			}
			if name == "h700/dmenu.bin" && n > 0 {
				launcher = true
			}
		}
		p.Moves = append(p.Moves, m)
		p.Counts[m.Kind]++
		p.Bytes += m.size
	}
	if !frontend || !launcher {
		return nil, errors.New("this package lacks the NextUI H700 launcher or MinUI.zip")
	}
	if t.add, err = appendFAT(r, v, p.Moves); err != nil {
		return nil, err
	}
	success = true
	return t, nil
}
