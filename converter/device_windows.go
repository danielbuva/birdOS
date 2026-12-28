// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const askWho = "Windows asks whether this app may make changes. Choose Yes"

var (
	kernel      = syscall.NewLazyDLL("kernel32.dll")
	shell       = syscall.NewLazyDLL("shell32.dll")
	firstVolume = kernel.NewProc("FindFirstVolumeW")
	nextVolume  = kernel.NewProc("FindNextVolumeW")
	volumeInfo  = kernel.NewProc("GetVolumeInformationW")
	errorMode   = kernel.NewProc("SetErrorMode")
	keepRunning = kernel.NewProc("SetThreadExecutionState")
	attach      = kernel.NewProc("AttachConsole")
	execute     = shell.NewProc("ShellExecuteExW")
)

// From winioctl.h.
const (
	getProperty  = 0x2d1400
	getNumber    = 0x2d1080
	eject        = 0x2d4808
	getGeometry  = 0x700a0
	isWritable   = 0x70024
	lockVolume   = 0x90018
	letGo        = 0x90020
	accessDenied = syscall.Errno(5)
	writeLocked  = syscall.Errno(19)
)

func openPath(path string, access uint32) (syscall.Handle, error) {
	p, err := syscall.UTF16PtrFromString(path)
	if err != nil {
		return 0, err
	}
	return syscall.CreateFile(p, access, syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE, nil, syscall.OPEN_EXISTING, 0, 0)
}

func ask(h syscall.Handle, code uint32, in, out []byte) (int, error) {
	var a, b *byte
	if len(in) > 0 {
		a = &in[0]
	}
	if len(out) > 0 {
		b = &out[0]
	}
	var n uint32
	err := syscall.DeviceIoControl(h, code, a, uint32(len(in)), b, uint32(len(out)), &n, nil)
	return int(n), err
}

func driveNumber(h syscall.Handle) int {
	b := make([]byte, 12)
	if n, err := ask(h, getNumber, nil, b); err != nil || n < 12 || binary.LittleEndian.Uint32(b) != 7 { // a disk
		return -1
	}
	return int(binary.LittleEndian.Uint32(b[4:]))
}

func driveOf(path string) int {
	if v := filepath.VolumeName(path); len(v) == 2 {
		if h, err := openPath(`\\.\`+v, 0); err == nil {
			defer syscall.CloseHandle(h)
			return driveNumber(h)
		}
	}
	return -1
}

// volumes lists what Windows made of each drive's partitions, letters or not.
func volumes() map[int][]string {
	out := map[int][]string{}
	b := make([]uint16, 260)
	find, _, _ := firstVolume.Call(uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)))
	if find == ^uintptr(0) {
		return out
	}
	defer syscall.FindClose(syscall.Handle(find))
	for {
		name := syscall.UTF16ToString(b)
		if h, err := openPath(strings.TrimSuffix(name, `\`), 0); err == nil {
			if n := driveNumber(h); n >= 0 {
				out[n] = append(out[n], name)
			}
			syscall.CloseHandle(h)
		}
		if ok, _, _ := nextVolume.Call(find, uintptr(unsafe.Pointer(&b[0])), uintptr(len(b))); ok == 0 {
			return out
		}
	}
}

func label(volume string) string {
	p, _ := syscall.UTF16PtrFromString(volume)
	b := make([]uint16, 261)
	volumeInfo.Call(uintptr(unsafe.Pointer(p)), uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)), 0, 0, 0, 0, 0)
	return syscall.UTF16ToString(b)
}

func readDisk(number int, on []string) Disk {
	h, err := openPath(fmt.Sprintf(`\\.\PhysicalDrive%d`, number), 0)
	if err != nil {
		return Disk{}
	}
	defer syscall.CloseHandle(h)
	g, b := make([]byte, 256), make([]byte, 1024)
	if n, err := ask(h, getGeometry, nil, g); err != nil || n < 32 {
		return Disk{} // a reader without a card
	}
	n, err := ask(h, getProperty, make([]byte, 12), b)
	if err != nil || n < 32 {
		return Disk{}
	}
	u32 := binary.LittleEndian.Uint32
	text := func(at uint32) string {
		if at == 0 || int(at) >= n {
			return ""
		}
		return strings.TrimSpace(cString(b[at:n]))
	}
	d := Disk{Name: fmt.Sprintf("disk%d", number), Whole: true, Size: int64(binary.LittleEndian.Uint64(g[24:])), Block: int64(u32(g[20:])),
		Media: strings.TrimSpace(text(u32(b[12:])) + " " + text(u32(b[16:]))), Removable: b[10] != 0, Virtual: u32(b[28:]) == 15}
	_, err = ask(h, isWritable, nil, nil)
	d.Writable = err != writeLocked
	home, _ := os.UserHomeDir()
	for _, p := range []string{os.Getenv("SystemDrive"), os.Getenv("SystemRoot"), os.Getenv("ProgramFiles"), home} {
		if p != "" && driveOf(p) == number {
			d.System = true
		}
	}
	for _, v := range on {
		if l := label(v); l != "" {
			d.Volumes = append(d.Volumes, l)
		}
	}
	return d
}

// disks lists every whole drive, also those that are refused.
func disks() ([]Disk, error) {
	errorMode.Call(1) // no "insert a disk" windows
	on := volumes()
	var out []Disk
	for n := range 64 {
		if d := readDisk(n, on[n]); d.Name != "" {
			out = append(out, d)
		}
	}
	return out, nil
}

// openHere opens a drive with the rights this process has. The first handle is
// the drive. The others keep Windows off its volumes for as long as they are open.
func openHere(name string, write bool) (Disk, []syscall.Handle, error) {
	all, err := disks()
	if err != nil {
		return Disk{}, nil, err
	}
	var d Disk
	for _, x := range all {
		if x.Name == name {
			d = x
		}
	}
	if d.Name == "" {
		return d, nil, fmt.Errorf("there is no card in %s", name)
	}
	if why := d.refuse(testImages); why != "" {
		return d, nil, fmt.Errorf("%s %s", name, why)
	}
	if write && !d.Writable {
		return d, nil, errLocked
	}
	access := uint32(syscall.GENERIC_READ)
	if write {
		access |= syscall.GENERIC_WRITE
	}
	number, _ := strconv.Atoi(strings.TrimPrefix(name, "disk"))
	drive, err := openPath(fmt.Sprintf(`\\.\PhysicalDrive%d`, number), access)
	if err != nil {
		return d, nil, err
	}
	open := []syscall.Handle{drive}
	for _, v := range volumes()[number] {
		h, err := openPath(strings.TrimSuffix(v, `\`), access)
		if err == nil {
			open = append(open, h)
			for range 20 { // something may just be looking at a new card
				if _, err = ask(h, lockVolume, nil, nil); err == nil {
					break
				}
				time.Sleep(250 * time.Millisecond)
			}
			if err == nil {
				_, err = ask(h, letGo, nil, nil)
			}
		}
		if err != nil {
			closeAll(open)
			if err == accessDenied && len(open) == 1 {
				return d, nil, err
			}
			return d, nil, errors.New("the card is in use. Close what uses it and try again")
		}
	}
	return d, open, nil
}

func closeAll(all []syscall.Handle) {
	for _, h := range all {
		syscall.CloseHandle(h)
	}
}

func openDisk(name string, write bool) (*deviceCard, error) {
	d, open, err := openHere(name, write)
	if err == nil && os.Getenv("BIRD_TEST_ASK") != "" {
		closeAll(open)
		err = accessDenied
	}
	if err == accessDenied {
		open, err = askOpen(name, write)
	}
	if err != nil {
		return nil, err
	}
	f := os.NewFile(uintptr(open[0]), name)
	return &deviceCard{disk: d, dev: f, cache: map[int64][]byte{}, flush: f.Sync,
		close: func(wrote bool) (bool, error) {
			gone := false
			if wrote { // so Windows adds no files of its own to the new card
				_, err := ask(open[0], eject, nil, nil)
				gone = err == nil
			}
			err := f.Close()
			closeAll(open[1:])
			return gone, err
		}}, nil
}

type handed struct {
	Secret, Error string
	Open          []uint64
}

// askOpen lets Windows ask the person. A second copy of this program then
// opens that one drive, hands it over and ends. This one never has more rights
// than they do.
func askOpen(name string, write bool) ([]syscall.Handle, error) {
	refused := errors.New("Windows did not give access to the card. Nothing was changed")
	self, err := os.Executable()
	if err != nil {
		return nil, err
	}
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return nil, err
	}
	defer l.Close()
	secret := newID() + newID()
	verb, _ := syscall.UTF16PtrFromString("runas")
	file, _ := syscall.UTF16PtrFromString(self)
	args, _ := syscall.UTF16PtrFromString(fmt.Sprintf("open-disk %s %t %d %s %s", name, write, os.Getpid(), l.Addr(), secret))
	in := struct { // SHELLEXECUTEINFOW
		size, mask               uint32
		window                   uintptr
		verb, file, args, folder *uint16
		show                     int32
		_                        uintptr
		_                        uintptr
		_                        uintptr
		_                        uintptr
		_                        uint32
		_                        uintptr
		process                  syscall.Handle
	}{mask: 0x40 | 0x400, verb: verb, file: file, args: args}
	in.size = uint32(unsafe.Sizeof(in))
	runtime.LockOSThread()
	ok, _, _ := execute.Call(uintptr(unsafe.Pointer(&in)))
	runtime.UnlockOSThread()
	if ok == 0 {
		return nil, refused
	}
	defer syscall.CloseHandle(in.process)
	go func() { // it ended without a word
		syscall.WaitForSingleObject(in.process, syscall.INFINITE)
		time.Sleep(time.Second)
		l.Close()
	}()
	for {
		c, err := l.Accept()
		if err != nil {
			return nil, refused
		}
		c.SetDeadline(time.Now().Add(10 * time.Second))
		var got handed
		if json.NewDecoder(c).Decode(&got) != nil || got.Secret != secret {
			c.Close()
			continue
		}
		c.Close()
		if got.Error != "" || len(got.Open) == 0 {
			return nil, errors.New(got.Error)
		}
		var open []syscall.Handle
		for _, h := range got.Open {
			open = append(open, syscall.Handle(h))
		}
		return open, nil
	}
}

// openFor is that second copy.
func openFor(args []string) error {
	if len(args) != 5 || !diskName.MatchString(args[0]) || !strings.HasPrefix(args[3], "127.0.0.1:") {
		return errors.New("don't know what to do")
	}
	say := handed{Secret: args[4]}
	_, open, err := openHere(args[0], args[1] == "true")
	if err == nil {
		var pid int
		var them syscall.Handle
		if pid, err = strconv.Atoi(args[2]); err == nil {
			them, err = syscall.OpenProcess(0x40, false, uint32(pid)) // PROCESS_DUP_HANDLE
		}
		me, _ := syscall.GetCurrentProcess()
		for _, h := range open {
			var there syscall.Handle
			if err == nil {
				err = syscall.DuplicateHandle(me, h, them, &there, 0, false, syscall.DUPLICATE_SAME_ACCESS)
			}
			say.Open = append(say.Open, uint64(there))
		}
	}
	if err != nil {
		say.Error, say.Open = err.Error(), nil
	}
	c, err := net.Dial("tcp4", args[3])
	if err != nil {
		return err
	}
	defer c.Close()
	return json.NewEncoder(c).Encode(say)
}

// diskOf says which drive a file, or the folder it will be in, lies on.
func diskOf(path string) string {
	if full, err := filepath.Abs(path); err == nil {
		if n := driveOf(full); n >= 0 {
			return fmt.Sprintf("disk%d", n)
		}
	}
	return ""
}

func places(string) (out []string) {
	for c := 'A'; c <= 'Z'; c++ {
		if p := string(c) + `:\`; freeSpace(p) > 0 {
			out = append(out, p)
		}
	}
	return
}

func openLink(link string) error {
	return exec.Command("rundll32", "url.dll,FileProtocolHandler", link).Start()
}

// awake keeps the computer from sleeping until the returned function is called.
func awake() func() {
	done := make(chan bool)
	go func() {
		runtime.LockOSThread() // Windows remembers this for one thread
		keepRunning.Call(0x80000001)
		<-done
		keepRunning.Call(0x80000000)
	}()
	return func() { close(done) }
}

func detach() bool { return false }

// console lets the commands print where they were typed. As an app the
// program has no black window.
func console() {
	if ok, _, _ := attach.Call(^uintptr(0)); ok == 0 {
		return
	}
	for _, f := range []**os.File{&os.Stdout, &os.Stderr} {
		if _, err := (*f).Stat(); err != nil { // not sent into a file
			if out, err := os.OpenFile("CONOUT$", os.O_RDWR, 0); err == nil {
				*f = out
			}
		}
	}
}
