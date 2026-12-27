// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path"
	"path/filepath"
	"strings"
)

// e2fsprogs only sees a private regular file. Never mount anything, pass
// the card path to another program, replay a journal or repair a filesystem.
// An absent tool or a failed check stops the job before marking the card.
func extCommand(dir, name, input string, args ...string) error {
	tool, err := exec.LookPath(name)
	if err != nil {
		return errors.New("adding files to ext4 needs debugfs and e2fsck from e2fsprogs on this computer")
	}
	cmd := exec.Command(tool, args...)
	cmd.Dir = dir
	cmd.Stdin = strings.NewReader(input)
	var log bytes.Buffer
	cmd.Stderr = &log
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("%s could not check the temporary copy: %w. %s", name, err, strings.TrimSpace(log.String()))
	}
	return nil
}

// The names in debugfs's command language are always quoted absolute
// paths. Reject escapes and never descend through a link. Only generated
// names in the private folder ever designate files on this computer.
func extScript(dir string, v *Volume, moves []Move) (string, error) {
	have := map[string]bool{}
	for _, f := range v.Files {
		have[f.Path] = f.Dir && f.Odd == ""
	}
	var script strings.Builder
	for i, m := range moves {
		if len(m.To) > 4095 {
			return "", fmt.Errorf("path too long on ext4: %s", m.To)
		}
		parts := strings.Split(m.To, "/")
		for j, part := range parts {
			if !goodName(part) || len(part) > 255 || safeName(part) != part {
				return "", fmt.Errorf("unsupported ext4 path %q", m.To)
			}
			name := strings.Join(parts[:j+1], "/")
			if isDir, ok := have[name]; ok {
				if m.combine && !isDir && j == len(parts)-1 {
					// Only inside the temporary copy. debugfs write needs a
					// free name for the list containing both sets of entries.
					fmt.Fprintf(&script, "rm \"/%s\"\n", name)
					continue
				}
				if !isDir || j == len(parts)-1 {
					return "", fmt.Errorf("cannot add a file at or under %s", name)
				}
			} else if j < len(parts)-1 {
				fmt.Fprintf(&script, "mkdir \"/%s\"\n", name)
				have[name] = true
			}
		}
		host := fmt.Sprintf("data-%d", i)
		f, err := os.OpenFile(filepath.Join(dir, host), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
		if err != nil {
			return "", err
		}
		_, err = io.CopyN(f, m.open(), m.size)
		closeErr := f.Close()
		if err != nil {
			return "", err
		}
		if closeErr != nil {
			return "", closeErr
		}
		fmt.Fprintf(&script, "write %s \"/%s\"\n", host, m.To)
		have[m.To] = false
	}
	return script.String(), nil
}

// Compare only allocated blocks. Newly allocated blocks must always be
// written, including all-zero ones. Their old bytes were not backed up.
func extDelta(r io.ReaderAt, old, new *Volume, f *os.File) (changes, error) {
	oldUsed := merge(old.Used)
	var relative, absolute []Span
	base := old.Span.Off
	for _, s := range merge(new.Used) {
		for at := s.Off; at < s.end(); {
			n := min(int64(64<<10), s.end()-at)
			for len(oldUsed) > 0 && oldUsed[0].end() <= base+at {
				oldUsed = oldUsed[1:]
			}
			equal := false
			if len(oldUsed) > 0 && base+at >= oldUsed[0].Off && base+at+n <= oldUsed[0].end() {
				before, err := readAt(r, base+at, n)
				if err != nil {
					return nil, err
				}
				after, err := readAt(f, at, n)
				if err != nil {
					return nil, err
				}
				equal = bytes.Equal(before, after)
			}
			if !equal {
				relative = add(relative, at, n)
				absolute = add(absolute, base+at, n)
			}
			at += n
		}
	}
	size := total(relative)
	if size == 0 {
		return nil, errors.New("no changes found in the temporary copy")
	}
	return changes{{absolute, size, func() io.Reader { return &spanReader{f, relative, 0, size} }}}, nil
}

func (t *transfer) appendExt(r io.ReaderAt) error {
	v := t.data
	super, err := readAt(r, v.Span.Off+1024, 1024)
	if err != nil {
		return err
	}
	if le.Uint32(super[228:]) != 0 {
		return errors.New("cannot add files to ext4 with an external journal")
	}
	used := merge(v.Used)
	if t.Bytes > v.Span.Len-total(used) {
		return errFull
	}
	dir, err := os.MkdirTemp("", "bird-transfer-")
	if err != nil {
		return err
	}
	var f *os.File
	t.close = func() {
		if f != nil {
			f.Close()
		}
		os.RemoveAll(dir)
	}
	if n := freeSpace(dir); n >= 0 && n < total(used)+2*t.Bytes+64*mib {
		return fmt.Errorf("need about %s of temporary space on this computer for ext4", human(total(used)+2*t.Bytes+64*mib))
	}
	const name = "partition.img"
	f, err = os.OpenFile(filepath.Join(dir, name), os.O_CREATE|os.O_RDWR|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	if err = f.Truncate(v.Span.Len); err != nil {
		return err
	}
	for _, s := range used {
		if s.Off < v.Span.Off || s.end() > v.Span.end() {
			return errors.New("ext4 data outside the partition")
		}
		if _, err = f.Seek(s.Off-v.Span.Off, io.SeekStart); err != nil {
			return err
		}
		if _, err = io.CopyN(f, io.NewSectionReader(r, s.Off, s.Len), s.Len); err != nil {
			return err
		}
	}
	if err = extCommand(dir, "e2fsck", "", "-fn", name); err != nil {
		return err
	}
	script, err := extScript(dir, v, t.Moves)
	if err != nil {
		return err
	}
	if err = extCommand(dir, "debugfs", script, "-w", "-f", "-", name); err != nil {
		return err
	}
	if err = extCommand(dir, "e2fsck", "", "-fn", name); err != nil {
		return err
	}
	// debugfs can exit successfully even when individual commands failed.
	// Read all incoming files through our independent reader before writing.
	after := readVolume(f, partition{number: v.Number, span: Span{0, v.Span.Len}})
	if after.Bad != "" || after.Whole != "" || after.Kind != "ext4" {
		return errors.New("the temporary ext4 copy could not be read")
	}
	found := map[string]*File{}
	for i := range after.Files {
		found[after.Files[i].Path] = &after.Files[i]
	}
	combined := map[string]bool{}
	for _, m := range t.Moves {
		if m.combine {
			combined[m.To] = true
		}
		got := found[m.To]
		if got == nil || got.Dir || got.Odd != "" || !same(m.open(), got.open(f), got.Size == m.size) {
			return fmt.Errorf("could not add %s to the temporary ext4 copy. Check space and folder names", m.To)
		}
	}
	for _, prev := range v.Files {
		got := found[prev.Path]
		if got == nil || got.Dir != prev.Dir || !prev.Dir && !combined[prev.Path] && got.Size != prev.Size || got.Odd != prev.Odd {
			return fmt.Errorf("ext4 lost %s while adding files", path.Base(prev.Path))
		}
	}
	t.add, err = extDelta(r, v, after, f)
	return err
}
