// SPDX-License-Identifier: GPL-2.0-or-later

//go:build !windows

package main

import (
	"bytes"
	"errors"
	"os"
	"os/exec"
	"strings"
	"syscall"
)

// received runs a program that has the rights we lack, and takes the open
// drive it sends through its output.
func received(program func(*os.File) *exec.Cmd) (*os.File, error) {
	pair, err := syscall.Socketpair(syscall.AF_UNIX, syscall.SOCK_STREAM, 0)
	if err != nil {
		return nil, err
	}
	syscall.CloseOnExec(pair[0])
	syscall.CloseOnExec(pair[1])
	defer syscall.Close(pair[0])
	theirs := os.NewFile(uintptr(pair[1]), "handover")
	c := program(theirs)
	var said bytes.Buffer
	c.Stderr = &said
	err = c.Start()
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
	refused := errors.New("your computer didn't allow it")
	if c.Wait() != nil || err != nil || n == 0 {
		if why, ok := strings.CutPrefix(strings.TrimSpace(said.String()), "bird-converter: "); ok {
			refused = errors.New(why)
		}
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
	return os.NewFile(uintptr(got[0]), "card"), nil
}
