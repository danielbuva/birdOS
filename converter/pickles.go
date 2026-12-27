// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"fmt"
	"hash/crc32"
	"io"
	"strconv"
	"strings"
)

// As in tools/migration/pickles_preview.py, only live raw regions with a
// matching length, CRC and content parent can be used. Rotated copies and
// state containers stay in the backup.
func (p *planner) pickle(s source, m match) {
	_, suffix := cutBattery(m.rest)
	if suffix != ".srm" && suffix != ".rtc" {
		p.keep(s, "Pickles metadata or an older copy")
		return
	}
	var sum *File
	for i := range s.v.Files {
		f := &s.v.Files[i]
		if strings.EqualFold(f.Path, s.f.Path+".sum") && !f.Dir && f.Odd == "" {
			sum = f
			break
		}
	}
	if sum == nil {
		p.keep(s, "Missing Pickles checksum")
		return
	}
	raw, err := sum.read(p.card, 160)
	fields := strings.Fields(string(raw))
	if err != nil || len(fields) != 5 || len(fields[0]) != 8 {
		p.keep(s, "Unreadable Pickles checksum")
		return
	}
	for _, field := range fields[1:] {
		if _, err := strconv.ParseInt(field, 10, 64); err != nil {
			p.keep(s, "Invalid Pickles size or metadata")
			return
		}
	}
	want, err := strconv.ParseUint(fields[0], 16, 32)
	length, _ := strconv.ParseInt(fields[1], 10, 64)
	h := crc32.NewIEEE()
	n, e := io.Copy(h, s.f.open(p.card))
	if err != nil || e != nil || n != length || n != s.f.Size || uint32(want) != h.Sum32() {
		p.keep(s, "Pickles length or checksum does not match")
		return
	}
	p.save(s, m.core, m.system, m.rest)
}

func (p *planner) pickleSum(i int) error {
	m := p.Moves[i]
	to := m.To + ".sum"
	if _, exists := p.taken[strings.ToLower(to)]; exists {
		return nil
	}
	h := crc32.NewIEEE()
	n, err := io.Copy(h, m.open())
	if err != nil {
		return err
	}
	if n != m.size {
		return io.ErrUnexpectedEOF
	}
	// Original timestamps and inode numbers cannot describe a new volume.
	// Pickles accepts the data CRC and size, and refreshes them on next save.
	p.textMove("checksums", m.From, to, fmt.Sprintf("%08X %d 0 0 0\n", h.Sum32(), n))
	return nil
}
