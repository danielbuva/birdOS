// SPDX-License-Identifier: GPL-2.0-or-later

//go:build !darwin

package main

import "errors"

var errNoCards = errors.New("real cards only work on a Mac so far")

func disks() ([]Disk, error)                                { return nil, errNoCards }
func openDisk(name string, write bool) (*deviceCard, error) { return nil, errNoCards }
func diskOf(path string) string                             { return "" }
