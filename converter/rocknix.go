// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"io"
	"strings"
)

const rockTree = "device_trees/sun50i-h700-anbernic-rg34xx-sp.dtb"
const rockManual = "Before starting, copy " + rockTree + " to dtb.img at the root of ROCKNIX. Then start it once and shut it down."
const rockPrepared = "The prepared image includes the RG34XX SP device tree as dtb.img. Start ROCKNIX once, then shut down from its menu."

// The H700 release is shared by several handhelds. Follow ROCKNIX's
// instructions inside the private, authenticated copy. If the expected
// boot volume or filename isn't present, retain the manual instruction.
func (b *baseImage) rockDevice(parts []partition) error {
	if dataSystem(b.release.Target) != "rocknix" {
		return nil
	}
	for _, p := range parts {
		if p.number != 1 || p.span.end() > b.size {
			continue
		}
		v := readVolume(b.f, p)
		if v.Bad != "" || v.Whole != "" || v.Kind != "FAT32" || !strings.EqualFold(v.Label, "ROCKNIX") {
			continue
		}
		var device, active *File
		for i := range v.Files {
			f := &v.Files[i]
			if strings.EqualFold(f.Path, rockTree) {
				device = f
			}
			if strings.EqualFold(f.Path, "dtb.img") {
				active = f
			}
		}
		if device == nil {
			return nil
		}
		data, err := device.read(b.f, 4*mib)
		if err != nil {
			return err
		}
		if device.Dir || device.Odd != "" || len(data) < 40 || binary.BigEndian.Uint32(data) != 0xd00dfeed || binary.BigEndian.Uint32(data[4:]) < 40 || int64(binary.BigEndian.Uint32(data[4:])) > device.Size {
			return errors.New("the RG34XX SP device tree in this image is damaged")
		}
		if active != nil {
			if !active.Dir && active.Odd == "" && same(active.open(b.f), bytes.NewReader(data), active.Size == device.Size) {
				b.release.Next = rockPrepared
			}
			return nil
		}
		m := Move{From: device.Path, To: "dtb.img", size: device.Size, time: device.Time, open: func() io.Reader { return bytes.NewReader(data) }}
		edits, err := appendFAT(b.f, v, []Move{m})
		if err != nil {
			return err
		}
		ignore := func(int64, int64) error { return nil }
		w := &writer{card: imageCard{b.f, b.size}, progress: ignore, buf: make([]byte, 0, piece)}
		if err = edits.write(w); err != nil {
			return err
		}
		after := readVolume(b.f, p)
		for i := range after.Files {
			f := &after.Files[i]
			if f.Path == "dtb.img" && f.Odd == "" && same(f.open(b.f), bytes.NewReader(data), f.Size == device.Size) {
				b.release.Next = rockPrepared
				return nil
			}
		}
		return errors.New("could not verify dtb.img in the temporary ROCKNIX image")
	}
	return nil
}
