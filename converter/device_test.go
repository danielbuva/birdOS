// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// strict is a drive that takes whole blocks only, as macOS has them.
type strict struct{ imageCard }

func (s strict) ReadAt(p []byte, off int64) (int, error) {
	if off%sector != 0 || len(p)%sector != 0 {
		return 0, errors.New("not a whole block")
	}
	return s.imageCard.ReadAt(p, off)
}

func (s strict) WriteAt(p []byte, off int64) (int, error) {
	if off%sector != 0 || len(p)%sector != 0 {
		return 0, errors.New("not a whole block")
	}
	return s.imageCard.WriteAt(p, off)
}

func asDevice(c imageCard) *deviceCard {
	return &deviceCard{disk: Disk{Name: "disk6", Media: "Reader", Size: c.size, Block: sector}, dev: strict{c},
		cache: map[int64][]byte{}, flush: c.Sync, close: func(wrote bool) (bool, error) { return wrote, nil }}
}

func TestDevice(t *testing.T) {
	cards, image := fixtures(t)
	for _, name := range cards {
		if !strings.Contains("knulli.img stock.img unknown.img", filepath.Base(name)) {
			continue
		}
		t.Run(filepath.Base(name), func(t *testing.T) {
			t.Parallel()
			was, err := openCardImage(name, false)
			must(t, err)
			defer was.Close()
			file := copyOf(t, name)
			card := asDevice(file)
			code, err := card.code()
			must(t, err)
			job := Job{Image: image, Backup: filepath.Join(t.TempDir(), "b")}
			_, err = job.runOn(card, quiet)
			must(t, err)
			if now, _ := card.code(); now == code {
				t.Error("a card that was written needs another look")
			}
			second := asDevice(copyOf(t, name))
			_, err = (Job{Image: image, Backup: job.Backup + "2"}).runOn(second, quiet)
			must(t, err)
			one, _ := card.code()
			if two, _ := second.code(); one == two {
				t.Error("two converted cards can be mixed up")
			}
			b, err := openBackup(job.Backup)
			must(t, err)
			defer b.Close()
			report := job.Backup + ".txt"
			if bad, err := compareCard(card, b, report, quiet); err != nil || bad == 0 {
				t.Errorf("a birdOS card is the old one: %d, %v", bad, err)
			}
			must(t, goBackOn(card, job.Backup, "", loseBird, quiet))
			equalUsed(t, was, card)
			if bad, err := compareCard(card, b, report, quiet); err != nil || bad != 0 {
				text, _ := os.ReadFile(report)
				t.Fatalf("%d differences, %v\n%.2000s", bad, err, text)
			}
			// One changed byte in one file is found, by its name.
			c, err := look(card, card.Size())
			must(t, err)
			for _, v := range c.Volumes {
				for _, f := range v.Files {
					if filepath.Base(f.Path) == "Zelda.gba" {
						_, err := card.WriteAt([]byte{1, 2, 3}, f.Spans[0].Off+5)
						must(t, err)
					}
				}
			}
			bad, err := compareCard(card, b, report, quiet)
			text, _ := os.ReadFile(report)
			if err != nil || bad != 1 || !bytes.Contains(text, []byte("\r\ndiffers\t")) || !bytes.Contains(text, []byte("Zelda.gba\t")) {
				t.Errorf("%d, %v\n%.2000s", bad, err, text)
			}
		})
	}
}

func TestDeviceEdges(t *testing.T) {
	f, err := os.Create(filepath.Join(t.TempDir(), "x"))
	must(t, err)
	defer f.Close()
	model := bytes.Repeat([]byte("0123456789abcdef"), 1<<14)
	size := int64(len(model))
	f.Write(model)
	c := asDevice(imageCard{f, size})
	for _, at := range []int64{0, 1, 511, 512, 65535, 65536, 100_001, size - 700} {
		for _, n := range []int64{1, 511, 512, 700, 65536, 90_001} {
			got := make([]byte, n)
			k, _ := c.ReadAt(got, at)
			if want := model[at:min(size, at+n)]; !bytes.Equal(got[:k], want) {
				t.Fatalf("read %d at %d", n, at)
			}
			if at+n > size {
				if _, err := c.WriteAt(got, at); err == nil {
					t.Fatal("wrote behind the end")
				}
				continue
			}
			new := bytes.Repeat([]byte{byte(at + n)}, int(n))
			_, err := c.WriteAt(new, at)
			must(t, err)
			copy(model[at:], new)
			all := make([]byte, size)
			c.ReadAt(all, 0)
			if !bytes.Equal(all, model) {
				t.Fatalf("write %d at %d", n, at)
			}
		}
	}
}

const macInfo = `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>DeviceBlockSize</key><integer>512</integer><key>DeviceIdentifier</key><string>disk6</string>
<key>MediaName</key><string>SD &amp; MMC</string><key>RemovableMedia</key><true/><key>Size</key><integer>31914983424</integer>
<key>VirtualOrPhysical</key><string>Physical</string><key>WholeDisk</key><true/><key>WritableMedia</key><true/></dict></plist>`

const macList = `<plist version="1.0"><dict><key>Content</key><string>FDisk_partition_scheme</string><key>DeviceIdentifier</key><string>disk6</string>
<key>Partitions</key><array><dict><key>Content</key><string>Windows_NTFS</string><key>MountPoint</key><string>/Volumes/ROMS</string>
<key>VolumeName</key><string>ROMS</string></dict><dict/></array><key>Size</key><integer>31914983424</integer></dict></plist>`

func TestChoosing(t *testing.T) {
	read := func(info, list string) Disk {
		i, err := plist([]byte(info))
		must(t, err)
		l, err := plist([]byte(list))
		must(t, err)
		return macDisk(i, l)
	}
	if d := read(macInfo, macList); d.refuse(false) != "" || d.Media != "SD & MMC" || d.Volumes[0] != "ROMS" {
		t.Fatalf("a card is refused: %+v %s", d, d.refuse(false))
	}
	for what, d := range map[string]Disk{
		"an SSD":       read(strings.Replace(macInfo, "<key>RemovableMedia</key><true/>", "<key>RemovableMedia</key><false/>", 1), macList),
		"nothing said": read(strings.Replace(macInfo, "<key>RemovableMedia</key><true/>", "", 1), macList),
		"an image":     read(strings.Replace(macInfo, ">Physical<", ">Virtual<", 1), macList),
		"a partition":  read(strings.Replace(macInfo, "<key>WholeDisk</key><true/>", "", 1), macList),
		"another disk": read(macInfo, strings.Replace(macList, "disk6", "disk7", 1)),
		"a Mac volume": read(macInfo, strings.Replace(macList, "Windows_NTFS", "Apple_APFS", 1)),
		"the system":   read(macInfo, strings.Replace(macList, "/Volumes/ROMS", "/", 1)),
		"large":        read(strings.Replace(macInfo, "31914983424", "8001563222016", 1), macList),
		"no blocks":    read(strings.Replace(macInfo, "<integer>512<", "<integer>4096<", 1), macList),
		"nothing":      {},
	} {
		if d.refuse(false) == "" {
			t.Errorf("%s is taken for a card", what)
		}
	}
	if _, err := openCard("disk6", true); err == nil || !strings.Contains(err.Error(), "look at disk6 first") {
		t.Error("writing without looking:", err)
	}
}
