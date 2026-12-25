// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"syscall"
	"unsafe"
)

// forget drops what Windows still holds of a file in memory: opening it past
// the cache, with nobody else using it, does that.
func forget(name string) {
	if p, err := syscall.UTF16PtrFromString(name); err == nil {
		if h, err := syscall.CreateFile(p, syscall.GENERIC_READ, 0, nil, syscall.OPEN_EXISTING, 0x20000000, 0); err == nil {
			syscall.CloseHandle(h)
		}
	}
}

func freeSpace(folder string) int64 {
	name, err := syscall.UTF16PtrFromString(folder)
	if err != nil {
		return -1
	}
	var free uint64
	ok, _, _ := syscall.NewLazyDLL("kernel32.dll").NewProc("GetDiskFreeSpaceExW").Call(
		uintptr(unsafe.Pointer(name)), uintptr(unsafe.Pointer(&free)), 0, 0)
	if ok == 0 {
		return -1
	}
	return int64(free)
}
