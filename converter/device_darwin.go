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
	"time"
	"unsafe"
)

const askWho = "macOS asks for your password"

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
		return nil, errLocked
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
		close: func(wrote bool) (bool, error) {
			defer f.Close()
			if !wrote {
				return false, nil
			}
			// Closing a drive after writing makes macOS mount it, and its FAT
			// driver damages BIRD's short names. So the card leaves first.
			err := control(f, dkEject)
			for range 60 { // something else may still look at the drive
				if err != syscall.EBUSY {
					break
				}
				time.Sleep(250 * time.Millisecond)
				err = control(f, dkEject)
			}
			f.Close()
			if err == nil && left(name) {
				return true, nil
			}
			// The last way: let go, and have it ejected before anyone uses it.
			err = exec.Command("/usr/sbin/diskutil", "eject", name).Run()
			return err == nil && left(name), nil
		}}, nil
}

// left waits for macOS to take an ejected drive away. Only then is it safe to
// tell a person that the card can come out.
func left(name string) bool {
	for range 12 {
		if _, err := os.Stat("/dev/" + name); errors.Is(err, os.ErrNotExist) {
			return true
		}
		time.Sleep(250 * time.Millisecond)
	}
	return false
}

// askOpen lets macOS ask the person for permission. The program itself never
// has more rights than they do: it gets this one open drive and nothing else.
func askOpen(path string, flags int) (*os.File, error) {
	f, err := received(func(out *os.File) *exec.Cmd {
		c := exec.Command("/usr/libexec/authopen", "-stdoutpipe", "-o", strconv.Itoa(flags), path)
		c.Stdout = out
		return c
	})
	if err != nil {
		return nil, errors.New("macOS did not give access to the card. Nothing was changed")
	}
	return f, nil
}

func openFor([]string) error { return errors.New("don't know what to do") }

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

func places(string) []string {
	var out []string
	found, _ := filepath.Glob("/Volumes/*")
	for _, p := range found {
		if to, err := os.Readlink(p); err != nil || to != "/" { // the computer's own drive
			out = append(out, p)
		}
	}
	return out
}

func openLink(link string) error { return exec.Command("/usr/bin/open", link).Start() }

// awake keeps the computer from sleeping until the returned function is called.
func awake() func() {
	c := exec.Command("/usr/bin/caffeinate", "-ims", "-w", strconv.Itoa(os.Getpid()))
	if c.Start() != nil {
		return func() {}
	}
	return func() { c.Process.Kill(); c.Wait() }
}

// forget drops what macOS still holds of a file in memory: mapped and
// invalidated, the pages have to come from the drive again.
func forget(name string) {
	f, err := os.Open(name)
	if err != nil {
		return
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return
	}
	for at := int64(0); at < info.Size(); at += 1 << 30 {
		if b, err := syscall.Mmap(int(f.Fd()), at, int(min(info.Size()-at, 1<<30)), syscall.PROT_READ, syscall.MAP_SHARED); err == nil {
			syscall.Syscall(syscall.SYS_MSYNC, uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)), syscall.MS_INVALIDATE)
			syscall.Munmap(b)
		}
	}
}

func console() {}

// detach starts the program again on its own when it was opened as an app. An
// app without a window has to end, or opening it again would do nothing.
func detach() bool {
	self, err := os.Executable()
	if err != nil || !strings.Contains(self, ".app/Contents/") || os.Getenv("BIRD_DETACHED") != "" {
		return false
	}
	c := exec.Command(self)
	c.Env = append(os.Environ(), "BIRD_DETACHED=1")
	c.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	return c.Start() == nil
}
