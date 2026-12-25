// SPDX-License-Identifier: GPL-2.0-or-later

//go:build !windows

package main

import "syscall"

// freeSpace is how many bytes fit in a folder, -1 when nobody knows.
func freeSpace(folder string) int64 {
	var s syscall.Statfs_t
	if syscall.Statfs(folder, &s) != nil {
		return -1
	}
	return int64(s.Bavail) * int64(s.Bsize)
}
