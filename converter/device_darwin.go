// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"syscall"
)

func diskutil(args ...string) (any, error) {
	out, err := exec.Command("/usr/sbin/diskutil", args...).Output()
	if err != nil {
		return nil, fmt.Errorf("diskutil %s: %w", args[0], err)
	}
	return plist(out)
}

// disks lists every whole drive, also those that are refused.
func disks() ([]Disk, error) {
	list, err := diskutil("list", "-plist")
	if err != nil {
		return nil, err
	}
	top, _ := list.(map[string]any)
	all, _ := top["AllDisksAndPartitions"].([]any)
	var out []Disk
	for _, entry := range all {
		m, _ := entry.(map[string]any)
		name, _ := m["DeviceIdentifier"].(string)
		if !diskName.MatchString(name) {
			continue
		}
		info, err := diskutil("info", "-plist", name)
		if err != nil {
			continue // pulled out just now
		}
		out = append(out, macDisk(info, entry))
	}
	return out, nil
}

// From sys/disk.h.
const (
	dkEject = 0x20006415
	dkSync  = 0x20006416
	noCache = 48 // F_NOCACHE
)

func control(f *os.File, what uintptr) error {
	if _, _, e := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), what, 0); e != 0 {
		return e
	}
	return nil
}

func openDisk(name string, write bool) (*deviceCard, error) {
	all, err := disks()
	if err != nil {
		return nil, err
	}
	var d Disk
	for _, x := range all {
		if x.Name == name {
			d = x
		}
	}
	if d.Name == "" {
		return nil, fmt.Errorf("there is no %s", name)
	}
	if why := d.refuse(testImages); why != "" {
		return nil, fmt.Errorf("%s %s", name, why)
	}
	if write && !d.Writable {
		return nil, errors.New("the card is locked. Move the small switch on its side")
	}
	// Not by force: a program that still uses the card keeps it.
	if out, err := exec.Command("/usr/sbin/diskutil", "unmountDisk", name).CombinedOutput(); err != nil {
		return nil, fmt.Errorf("the card is in use. Close what uses it and try again: %s", strings.TrimSpace(string(out)))
	}
	flags := os.O_RDONLY
	if write {
		flags = os.O_RDWR
	}
	path := "/dev/r" + name
	f, err := os.OpenFile(path, flags, 0)
	if errors.Is(err, os.ErrPermission) {
		f, err = askOpen(path, flags)
	}
	if err != nil {
		return nil, err
	}
	syscall.Syscall(syscall.SYS_FCNTL, f.Fd(), noCache, 1)
	return &deviceCard{disk: d, dev: f, cache: map[int64][]byte{},
		flush: func() error {
			if err := control(f, dkSync); err != nil && err != syscall.ENOTSUP && err != syscall.ENOTTY {
				return err
			}
			return nil
		},
		close: func(wrote bool) error {
			defer f.Close()
			if !wrote {
				return nil
			}
			// Closing a drive after writing makes macOS mount it, and its FAT
			// driver damages BIRD's short names. So the card leaves first.
			if err := control(f, dkEject); err != nil {
				fmt.Fprintf(os.Stderr, "macOS did not let go of the card (%v). Take it out now.\n", err)
			}
			return nil
		}}, nil
}

// askOpen lets macOS ask the person for permission. The program itself never
// has more rights than they do: it gets this one open drive and nothing else.
func askOpen(path string, flags int) (*os.File, error) {
	pair, err := syscall.Socketpair(syscall.AF_UNIX, syscall.SOCK_STREAM, 0)
	if err != nil {
		return nil, err
	}
	syscall.CloseOnExec(pair[0])
	syscall.CloseOnExec(pair[1])
	defer syscall.Close(pair[0])
	theirs := os.NewFile(uintptr(pair[1]), "authopen")
	ask := exec.Command("/usr/libexec/authopen", "-stdoutpipe", "-o", strconv.Itoa(flags), path)
	ask.Stdout = theirs
	err = ask.Start()
	theirs.Close()
	if err != nil {
		return nil, err
	}
	data, rights := make([]byte, 64), make([]byte, syscall.CmsgSpace(4))
	var n int
	for {
		if _, n, _, _, err = syscall.Recvmsg(pair[0], data, rights, 0); err != syscall.EINTR {
			break
		}
	}
	refused := errors.New("macOS did not give access to the card. Nothing was changed")
	if ask.Wait() != nil || err != nil || n == 0 {
		return nil, refused
	}
	messages, err := syscall.ParseSocketControlMessage(rights[:n])
	if err != nil || len(messages) != 1 {
		return nil, refused
	}
	got, err := syscall.ParseUnixRights(&messages[0])
	if err != nil || len(got) != 1 {
		return nil, refused
	}
	syscall.CloseOnExec(got[0])
	return os.NewFile(uintptr(got[0]), path), nil
}

var mounted = regexp.MustCompile(`^/dev/(disk[0-9]+)`)

// diskOf says which drive a file, or the folder it will be in, lies on.
func diskOf(path string) string {
	var s syscall.Statfs_t
	if syscall.Statfs(path, &s) != nil && syscall.Statfs(filepath.Dir(path), &s) != nil {
		return ""
	}
	var b []byte
	for _, c := range s.Mntfromname {
		if c == 0 {
			break
		}
		b = append(b, byte(c))
	}
	if m := mounted.FindSubmatch(b); m != nil {
		return string(m[1])
	}
	return ""
}
