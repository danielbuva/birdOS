// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"syscall"
)

const askWho = "Your computer asks for your password"

func sys(path ...string) string {
	b, _ := os.ReadFile(filepath.Join(append([]string{"/sys/block"}, path...)...))
	return strings.TrimSpace(string(b))
}

// partsOf are the names of a drive's parts, and its own.
func partsOf(name string) []string {
	out := []string{name}
	found, _ := filepath.Glob("/sys/block/" + name + "/*/partition")
	for _, p := range found {
		out = append(out, filepath.Base(filepath.Dir(p)))
	}
	return out
}

var octal = regexp.MustCompile(`\\[0-7]{3}`)

func unescape(s string) string {
	return octal.ReplaceAllStringFunc(s, func(o string) string {
		n, _ := strconv.ParseUint(o[1:], 8, 8)
		return string([]byte{byte(n)})
	})
}

// mounts lists where the parts of a drive are open now.
func mounts(name string) (out []string) {
	numbers := map[string]bool{}
	for _, p := range partsOf(name) {
		b, _ := os.ReadFile("/sys/class/block/" + p + "/dev")
		numbers[strings.TrimSpace(string(b))] = true
	}
	b, _ := os.ReadFile("/proc/self/mountinfo")
	for _, l := range strings.Split(string(b), "\n") {
		if f := strings.Fields(l); len(f) > 5 && numbers[f[2]] {
			out = append(out, unescape(f[4]))
		}
	}
	return
}

func readDisk(name string) Disk {
	number := func(path ...string) int64 {
		n, _ := strconv.ParseInt(sys(append([]string{name}, path...)...), 10, 64)
		return n
	}
	d := Disk{Name: name, Whole: true, Size: number("size") * 512, Block: number("queue", "logical_block_size"),
		Writable: sys(name, "ro") == "0", Virtual: strings.HasPrefix(name, "loop"),
		// A card reader on the board says nothing about removing, but names the card.
		Removable: number("removable") == 1 || sys(name, "device", "type") == "SD",
		Media:     strings.TrimSpace(sys(name, "device", "vendor") + " " + sys(name, "device", "model"))}
	if d.Media == "" {
		d.Media = sys(name, "device", "name")
	}
	for _, at := range mounts(name) {
		if !slices.ContainsFunc([]string{"/media/", "/run/media/", "/mnt/", "/tmp/"}, func(p string) bool { return strings.HasPrefix(at, p) }) {
			d.System = true
		}
	}
	swaps, _ := os.ReadFile("/proc/swaps")
	labels, _ := filepath.Glob("/dev/disk/by-label/*")
	for _, p := range partsOf(name) {
		if strings.Contains(string(swaps), "/dev/"+p+" ") {
			d.System = true
		}
		if held, _ := os.ReadDir("/sys/class/block/" + p + "/holders"); len(held) > 0 {
			d.System = true // encrypted, or part of a larger drive
		}
		for _, l := range labels {
			if to, _ := os.Readlink(l); filepath.Base(to) == p {
				d.Volumes = append(d.Volumes, strings.ReplaceAll(filepath.Base(l), `\x20`, " "))
			}
		}
	}
	return d
}

// disks lists every whole drive, also those that are refused.
func disks() ([]Disk, error) {
	all, err := os.ReadDir("/sys/block")
	if err != nil {
		return nil, err
	}
	var out []Disk
	for _, e := range all {
		if diskName.MatchString(e.Name()) {
			if d := readDisk(e.Name()); d.Size > 0 { // else a reader without a card
				out = append(out, d)
			}
		}
	}
	return out, nil
}

// openHere opens a drive with the rights this process has.
func openHere(d Disk, write bool) ([]*os.File, error) {
	if why := d.refuse(testImages); why != "" {
		return nil, fmt.Errorf("%s %s", d.Name, why)
	}
	flags := os.O_RDONLY
	if write {
		flags = os.O_RDWR
	}
	f, err := os.OpenFile("/dev/"+d.Name, flags, 0) // before anything is unmounted
	if err != nil {
		return nil, err
	}
	f.Close()
	for _, at := range mounts(d.Name) {
		if err := syscall.Unmount(at, 0); err != nil {
			return nil, errors.New("the card is in use. Close what uses it and try again")
		}
	}
	// Alone: the kernel refuses while any part is mounted.
	if f, err = os.OpenFile("/dev/"+d.Name, flags|syscall.O_EXCL, 0); err != nil {
		if errors.Is(err, syscall.EBUSY) {
			err = errors.New("the card is in use. Close what uses it and try again")
		}
		return nil, err
	}
	return []*os.File{f}, nil
}

func openDisk(name string, write bool) (*deviceCard, error) {
	d := readDisk(name)
	if d.Size == 0 {
		return nil, fmt.Errorf("there is no card in %s", name)
	}
	if why := d.refuse(testImages); why != "" {
		return nil, fmt.Errorf("%s %s", name, why)
	}
	if write && !d.Writable {
		return nil, errLocked
	}
	var f *os.File
	files, err := openHere(d, write)
	if err == nil && os.Getenv("BIRD_TEST_ASK") == "" {
		f = files[0]
	} else if err == nil || errors.Is(err, os.ErrPermission) {
		for _, x := range files {
			x.Close()
		}
		f, err = askOpen(name, write)
	}
	if err != nil {
		return nil, err
	}
	return &deviceCard{disk: d, dev: f, cache: map[int64][]byte{},
		flush: func() error {
			if err := f.Sync(); err != nil {
				return err
			}
			// What is read next has to come from the card, not from memory.
			_, _, e := syscall.Syscall6(syscall.SYS_FADVISE64, f.Fd(), 0, 0, dontNeed, 0, 0)
			if e != 0 {
				return e
			}
			return nil
		},
		close: func(bool) (bool, error) { return false, f.Close() }}, nil
}

// askOpen lets the system ask for the password. A second copy of this program
// then opens that one drive, hands it over and ends. The rest never has more
// rights than the person.
func askOpen(name string, write bool) (*os.File, error) {
	self, err := os.Executable()
	if err != nil {
		return nil, err
	}
	tool, err := exec.LookPath("pkexec")
	if err != nil {
		return nil, errors.New("there is no permission to open the card. Start the installer with sudo")
	}
	f, err := received(func(out *os.File) *exec.Cmd {
		c := exec.Command(tool, self, "open-disk", name, strconv.FormatBool(write))
		c.Stdout = out
		return c
	})
	if err != nil {
		return nil, fmt.Errorf("no access to the card: %w. Nothing was changed", err)
	}
	return f, nil
}

// openFor is that second copy.
func openFor(args []string) error {
	if len(args) != 2 || !diskName.MatchString(args[0]) {
		return errors.New("don't know what to do")
	}
	files, err := openHere(readDisk(args[0]), args[1] == "true")
	if err != nil {
		return err
	}
	return syscall.Sendmsg(1, []byte{1}, syscall.UnixRights(int(files[0].Fd())), nil, 0)
}

// diskOf says which drive a file, or the folder it will be in, lies on.
func diskOf(path string) string {
	var s syscall.Stat_t
	if syscall.Stat(path, &s) != nil && syscall.Stat(filepath.Dir(path), &s) != nil {
		return ""
	}
	major, minor := s.Dev>>8&0xfff, s.Dev&0xff|s.Dev>>12&0xfff00
	at, err := filepath.EvalSymlinks(fmt.Sprintf("/sys/dev/block/%d:%d", major, minor))
	if err != nil {
		return ""
	}
	if _, err := os.Stat(at + "/partition"); err == nil {
		at = filepath.Dir(at)
	}
	return filepath.Base(at)
}

func places(home string) []string {
	user := filepath.Base(home)
	out := []string{}
	for _, p := range []string{"/media/" + user + "/*", "/run/media/" + user + "/*", "/mnt/*"} {
		found, _ := filepath.Glob(p)
		out = append(out, found...)
	}
	return out
}

func openLink(link string) error { return exec.Command("xdg-open", link).Start() }

// awake keeps the computer from sleeping until the returned function is called.
func awake() func() {
	c := exec.Command("systemd-inhibit", "--what=sleep:idle", "--who=birdOS Installer", "--why=Writing a card", "sleep", "infinity")
	c.SysProcAttr = &syscall.SysProcAttr{Pdeathsig: syscall.SIGTERM}
	if c.Start() != nil {
		return func() {}
	}
	return func() { c.Process.Signal(syscall.SIGTERM); c.Wait() }
}

// forget drops what Linux still holds of a file in memory.
func forget(name string) {
	if f, err := os.Open(name); err == nil {
		syscall.Syscall6(syscall.SYS_FADVISE64, f.Fd(), 0, 0, dontNeed, 0, 0)
		f.Close()
	}
}

const dontNeed = 4 // POSIX_FADV_DONTNEED

func console() {}

func detach() bool { return false }
