// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"encoding/binary"
	"os"
	"path/filepath"
	"testing"
)

func TestRockDevice(t *testing.T) {
	useTempRecords(t)
	fake := make([]byte, 1024)
	binary.BigEndian.PutUint32(fake, 0xd00dfeed)
	binary.BigEndian.PutUint32(fake[4:], uint32(len(fake)))
	copy(fake[40:], "a made-up SP tree")
	tree := sampleTree(t, map[string]string{rockTree: string(fake), "device_trees/another-device.dtb": "other", "SYSTEM": "untouched"})
	source := partitionedSize(t, tree, "FAT32", "ROCKNIX", 36*mib)
	raw, err := os.ReadFile(source.Name())
	must(t, err)
	for _, target := range []string{"rocknix-ddr3", "rocknix-ddr4"} {
		t.Run(target, func(t *testing.T) {
			r, _ := published(target)
			img, packed := standIn(t, r, raw)
			card := partitionedSize(t, sampleTree(t, map[string]string{"old": "one"}), "FAT32", "GAMES", 36*mib)
			j := Job{Card: card.Name(), Image: img, Target: target, Backup: filepath.Join(t.TempDir(), "old.birdbackup")}
			plan, err := j.run(quiet)
			must(t, err)
			if plan.Next != rockPrepared {
				t.Fatal(plan.Next)
			}
			kept, err := os.ReadFile(img)
			must(t, err)
			if !bytes.Equal(kept, packed) {
				t.Fatal("the original release changed")
			}
			c, err := look(card, card.Size())
			must(t, err)
			v := c.Volumes[0]
			got := filesAt(t, card, v)
			if got["dtb.img"] != string(fake) || got[rockTree] != string(fake) || got["SYSTEM"] != "untouched" || got["device_trees/another-device.dtb"] != "other" {
				t.Fatal(sortedKeys(got))
			}
			checkVolume(t, card, v)
		})
	}
}
