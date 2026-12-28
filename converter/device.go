// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"os"
	"regexp"
	"strings"
	"sync"
)

// openCard opens a card image, or a real card. A real card is called disk6 to
// read it. To write, it takes the longer name that looking at it gave:
// disk6-1f0c22ab. So nobody writes a card they haven't seen, and never the
// one that got its number since.
func openCard(name string, write bool) (Card, error) {
	if !diskName.MatchString(name) {
		return openCardImage(name, write)
	}
	disk, code, _ := strings.Cut(name, "-")
	if write && code == "" {
		return nil, fmt.Errorf("look at %s first, then use the name that is shown there", disk)
	}
	c, err := openDisk(disk, write)
	if err != nil {
		return nil, err
	}
	if code != "" {
		now, err := c.code()
		if err == nil && now != name {
			err = errors.New("this is not the card you looked at, or it changed since. Nothing was written. Look at it again")
		}
		if err != nil {
			c.Close()
			return nil, err
		}
	}
	return c, nil
}

// disk6 on a Mac, disk1 on Windows, and the names Linux has.
var diskName = regexp.MustCompile(`^(disk[0-9]+|sd[a-z]+|mmcblk[0-9]+|loop[0-9]+)(-[0-9a-f]{8})?$`)

var errLocked = errors.New("the card is locked. Take it out, move the small switch on its side and put it in again")

// Disk is what the computer says about one drive.
type Disk struct {
	Name      string // disk6
	Media     string // what the reader calls itself
	Size      int64
	Block     int64
	Whole     bool
	Removable bool // the medium can be taken out: a card reader, not an SSD
	Virtual   bool // an attached image
	Writable  bool
	System    bool     // of the computer itself
	Contents  []string // kinds of its partitions
	Volumes   []string // names of its volumes, for the person
}

const smallest, largest = 1 << 30, 2200 << 30

// refuse says why a drive can't be the card, "" when it can. Every rule has
// to hold: a wrong drive here costs someone their data.
func (d Disk) refuse(images bool) string {
	switch {
	case d.Name == "" || !d.Whole:
		return "is not a whole drive"
	case d.System:
		return "belongs to this computer"
	case d.Virtual && !images:
		return "is an attached image, not a card"
	case !d.Virtual && !d.Removable:
		return "is not a card in a reader"
	case d.Size < smallest || d.Size > largest:
		return "has no size a card has"
	case d.Block != sector:
		return "has blocks of an unusual size"
	}
	for _, c := range d.Contents {
		if strings.HasPrefix(c, "Apple_") {
			return "holds a Mac volume, and no handheld uses those"
		}
	}
	return ""
}

// deviceCard is an open drive. Drives only take whole blocks, and every call
// goes all the way to the card, so small reads share larger ones.
type deviceCard struct {
	disk Disk
	dev  interface {
		io.ReaderAt
		io.WriterAt
	}
	flush func() error
	close func(wrote bool) (gone bool, err error) // gone: the system ejected it, so it can be taken out

	mu    sync.Mutex
	cache map[int64][]byte
	order []int64
	wrote bool
	out   bool // it was only read, and is to be taken out next
	gone  bool
}

const share = 64 << 10

func (c *deviceCard) Size() int64 { return c.disk.Size }
func (c *deviceCard) Sync() error { return c.flush() }

func (c *deviceCard) Close() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	gone, err := c.close(c.wrote || c.out)
	c.gone = gone
	return err
}

// ejected says whether a closed card can be taken out as it is.
func ejected(card Card) bool {
	d, ok := card.(*deviceCard)
	return ok && d.gone
}

// closeCard closes the card for a command and says what to do with it.
func closeCard(card Card) {
	card.Close()
	if d, ok := card.(*deviceCard); ok && d.wrote {
		if d.gone {
			fmt.Fprintln(os.Stderr, "The card is ejected. You can take it out now.")
		} else {
			fmt.Fprintln(os.Stderr, "The card is not ejected. Eject it before you take it out.")
		}
	}
}

func (c *deviceCard) ReadAt(p []byte, off int64) (int, error) {
	if off < 0 || off >= c.disk.Size {
		return 0, io.EOF
	}
	want, block := p[:min(int64(len(p)), c.disk.Size-off)], c.disk.Block
	var err error
	if n := int64(len(want)); n < share {
		err = c.small(want, off)
	} else if off%block == 0 && n%block == 0 {
		_, err = io.ReadFull(io.NewSectionReader(c.dev, off, n), want)
	} else {
		from := off / block * block
		b := make([]byte, (off+n+block-1)/block*block-from)
		if _, err = io.ReadFull(io.NewSectionReader(c.dev, from, int64(len(b))), b); err == nil {
			copy(want, b[off-from:])
		}
	}
	if err != nil {
		return 0, err
	}
	if len(want) < len(p) {
		return len(want), io.EOF
	}
	return len(p), nil
}

func (c *deviceCard) small(p []byte, off int64) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	for len(p) > 0 {
		at := off / share * share
		b, ok := c.cache[at]
		if !ok {
			b = make([]byte, min(share, c.disk.Size-at))
			if _, err := io.ReadFull(io.NewSectionReader(c.dev, at, int64(len(b))), b); err != nil {
				return err
			}
			if len(c.order) == 256 {
				delete(c.cache, c.order[0])
				c.order = c.order[1:]
			}
			c.cache[at], c.order = b, append(c.order, at)
		}
		n := copy(p, b[off-at:])
		p, off = p[n:], off+int64(n)
	}
	return nil
}

func (c *deviceCard) WriteAt(p []byte, off int64) (int, error) {
	if off < 0 || off+int64(len(p)) > c.disk.Size {
		return 0, errors.New("outside the card")
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	clear(c.cache) // what is read next comes from the card itself
	c.order, c.wrote = c.order[:0], true
	block, n := c.disk.Block, int64(len(p))
	if off%block != 0 || n%block != 0 {
		from, to := off/block*block, (off+n+block-1)/block*block
		b := make([]byte, to-from)
		for _, at := range []int64{from, to - block} { // keep what shares a block
			if _, err := c.dev.ReadAt(b[at-from:at-from+block], at); err != nil {
				return 0, err
			}
		}
		copy(b[off-from:], p)
		if _, err := c.dev.WriteAt(b, from); err != nil {
			return 0, err
		}
		return len(p), nil
	}
	return c.dev.WriteAt(p, off)
}

// forget makes the next small reads come from the card itself.
func (c *deviceCard) forget() {
	c.mu.Lock()
	defer c.mu.Unlock()
	clear(c.cache)
	c.order = c.order[:0]
	c.flush()
}

// code names this card as it is now. A different card, or the same after
// anything rewrote its start, has another one.
func (c *deviceCard) code() (string, error) {
	b, err := readAt(c, 0, mib)
	if err != nil {
		return "", err
	}
	id, _ := whose(c, c.Size()) // two converted cards start alike
	sum := sha256.Sum256(fmt.Appendf(b, "\n%s\n%s\n%d\n%s", c.disk.Name, c.disk.Media, c.disk.Size, id))
	return fmt.Sprintf("%s-%x", c.disk.Name, sum[:4]), nil
}

// apart refuses files that lie on the card itself.
func apart(card string, files ...string) error {
	if disk, _, _ := strings.Cut(card, "-"); diskName.MatchString(card) {
		for _, f := range files {
			if f != "" && diskOf(f) == disk {
				return fmt.Errorf("%s is on the card itself. Choose another drive for it", f)
			}
		}
	}
	return nil
}

// plist reads Apple's XML lists: dict, array, string, integer, true, false.
func plist(text []byte) (any, error) {
	d := xml.NewDecoder(bytes.NewReader(text))
	var value func(xml.StartElement) (any, error)
	value = func(e xml.StartElement) (any, error) {
		switch e.Name.Local {
		case "dict", "array", "plist":
			fields, list, key := map[string]any{}, []any{}, ""
			for {
				t, err := d.Token()
				if err != nil {
					return nil, err
				}
				switch t := t.(type) {
				case xml.StartElement:
					if t.Name.Local == "key" {
						if err := d.DecodeElement(&key, &t); err != nil {
							return nil, err
						}
						continue
					}
					v, err := value(t)
					if err != nil {
						return nil, err
					}
					fields[key], list = v, append(list, v)
				case xml.EndElement:
					switch {
					case e.Name.Local == "dict":
						return fields, nil
					case e.Name.Local == "plist" && len(list) == 1:
						return list[0], nil
					}
					return list, nil
				}
			}
		case "true", "false":
			return e.Name.Local == "true", d.Skip()
		case "integer":
			var n int64
			err := d.DecodeElement(&n, &e)
			return n, err
		}
		var s string
		err := d.DecodeElement(&s, &e)
		return s, err
	}
	for {
		t, err := d.Token()
		if err != nil {
			return nil, err
		}
		if e, ok := t.(xml.StartElement); ok {
			return value(e)
		}
	}
}

// macDisk reads what diskutil says about one drive: info of it, and its entry
// in the list of all. Anything it leaves out counts against the drive.
func macDisk(info, list any) Disk {
	i, _ := info.(map[string]any)
	l, _ := list.(map[string]any)
	text := func(m map[string]any, k string) string { s, _ := m[k].(string); return s }
	number := func(k string) int64 { n, _ := i[k].(int64); return n }
	is := func(k string) bool { b, _ := i[k].(bool); return b }
	d := Disk{Name: text(i, "DeviceIdentifier"), Media: text(i, "MediaName"), Size: number("Size"), Block: number("DeviceBlockSize"),
		Whole: is("WholeDisk"), Removable: is("RemovableMedia"), Virtual: text(i, "VirtualOrPhysical") == "Virtual",
		Writable: is("WritableMedia")}
	if text(l, "DeviceIdentifier") != d.Name {
		return Disk{}
	}
	var walk func(m map[string]any)
	walk = func(m map[string]any) {
		if c := text(m, "Content"); c != "" {
			d.Contents = append(d.Contents, c)
		}
		if v := text(m, "VolumeName"); v != "" {
			d.Volumes = append(d.Volumes, v)
		}
		if at := text(m, "MountPoint"); at != "" && !strings.HasPrefix(at, "/Volumes/") {
			d.System = true
		}
		if b, _ := m["OSInternal"].(bool); b {
			d.System = true
		}
		for _, k := range []string{"Partitions", "APFSVolumes"} {
			parts, _ := m[k].([]any)
			for _, p := range parts {
				if p, ok := p.(map[string]any); ok {
					walk(p)
				}
			}
			if k == "APFSVolumes" && len(parts) > 0 {
				d.Contents = append(d.Contents, "Apple_APFS")
			}
		}
	}
	walk(l)
	return d
}

// testImages lets a test use attached images as if they were cards.
var testImages = os.Getenv("BIRD_TEST_IMAGES") == "1"
