// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"errors"
	"fmt"
	"io"
	"time"
)

// ext4 is read only and small on purpose: no journal replay. A volume that
// was not shut down cleanly is backed up whole, and its files are not used.
type ext4 struct {
	r         io.ReaderAt
	base      int64
	size      int64 // of the volume
	block     int64
	inodeSize int64
	perGroup  uint32
	inodes    uint32
	tables    []int64 // inode table of each group
	filetype  bool
	seen      map[uint32]bool
}

var errDirty = errors.New("was not shut down properly. Start the handheld with this card once, turn it off from its menu, then try again")

func readExt4(r io.ReaderAt, v *Volume, s []byte) error {
	compat, incompat, roCompat := le.Uint32(s[92:]), le.Uint32(s[96:]), le.Uint32(s[100:])
	v.Label = cString(s[120:136])
	if incompat&4 != 0 {
		return errDirty
	}
	// What this reader understands: filetype, meta_bg, extents, 64bit, mmp,
	// flex_bg, checksum seed, large folders, inline data. Encryption is only
	// a problem for the encrypted files themselves.
	if x := incompat &^ (0x2 | 0x10 | 0x40 | 0x80 | 0x100 | 0x200 | 0x2000 | 0x4000 | 0x8000 | 0x10000 | 0x20000); x != 0 {
		return fmt.Errorf("an ext4 feature this app does not know (%#x)", x)
	}
	if le.Uint32(s[24:]) > 6 {
		return errors.New("damaged ext4")
	}
	fs := &ext4{r: r, base: v.Span.Off, size: v.Span.Len, block: 1024 << le.Uint32(s[24:]), inodeSize: 128,
		perGroup: le.Uint32(s[40:]), inodes: le.Uint32(s[0:]), filetype: incompat&2 != 0, seen: map[uint32]bool{}}
	if le.Uint32(s[76:]) > 0 {
		fs.inodeSize = int64(le.Uint16(s[88:]))
	}
	blocks, firstBlock, blocksPer := int64(le.Uint32(s[4:])), int64(le.Uint32(s[20:])), int64(le.Uint32(s[32:]))
	descSize := int64(32)
	if incompat&0x80 != 0 {
		blocks |= int64(le.Uint32(s[336:])) << 32
		descSize = int64(le.Uint16(s[254:]))
	}
	if blocks <= 0 || blocksPer == 0 || blocksPer > fs.block*8 || fs.perGroup == 0 || fs.inodeSize < 128 ||
		fs.inodeSize > fs.block || descSize < 32 || descSize > 1024 || blocks > v.Span.Len/fs.block || roCompat&0x200 != 0 {
		return errors.New("damaged ext4")
	}
	groups := (blocks - firstBlock + blocksPer - 1) / blocksPer
	perBlock := fs.block / descSize
	// Descriptor blocks sit behind the first superblock, or with meta_bg in
	// the first group of the run they describe.
	reserved := int64(0)
	if compat&0x10 != 0 {
		reserved = int64(le.Uint16(s[206:]))
	}
	descBlocks := (groups + perBlock - 1) / perBlock
	firstMeta := descBlocks
	if incompat&0x10 != 0 {
		firstMeta = min(int64(le.Uint32(s[260:])), descBlocks)
	}
	sparse := roCompat&1 != 0
	v.Used = []Span{{v.Span.Off, (firstBlock + 1) * fs.block},
		{v.Span.Off + blocks*fs.block, v.Span.Len - blocks*fs.block}}
	use := func(block, n int64) { v.Used = add(v.Used, fs.base+block*fs.block, n*fs.block) }
	var desc []byte
	for i := range descBlocks {
		at := firstBlock + 1 + i
		if i >= firstMeta {
			g := i * perBlock
			at = firstBlock + g*blocksPer
			if hasSuper(g, sparse) {
				at++
			}
			use(at, 1)
		}
		b, err := fs.read(at, 1)
		if err != nil {
			return err
		}
		desc = append(desc, b...)
	}
	itable := (int64(fs.perGroup)*fs.inodeSize + fs.block - 1) / fs.block
	for g := range groups {
		d := desc[g*descSize:]
		bitmap, inodeMap, table := int64(le.Uint32(d)), int64(le.Uint32(d[4:])), int64(le.Uint32(d[8:]))
		if descSize >= 64 {
			bitmap |= int64(le.Uint32(d[32:])) << 32
			inodeMap |= int64(le.Uint32(d[36:])) << 32
			table |= int64(le.Uint32(d[40:])) << 32
		}
		if bitmap <= 0 || inodeMap <= 0 || table <= 0 || max(bitmap, inodeMap, table+itable-1) >= blocks {
			return errors.New("damaged ext4")
		}
		fs.tables = append(fs.tables, table)
		start := firstBlock + g*blocksPer
		n := min(blocksPer, blocks-start)
		// The start of every group may hold copies of the superblock and of
		// the descriptors. Keeping it always costs little.
		use(start, min(n, 2+descBlocks+reserved))
		use(bitmap, 1)
		use(inodeMap, 1)
		use(table, itable)
		if le.Uint16(d[18:])&2 != 0 { // never used, and its bitmap never written
			continue
		}
		bits, err := fs.read(bitmap, 1)
		if err != nil {
			return err
		}
		for i := range n {
			if bits[i/8]>>(i%8)&1 != 0 {
				use(start+i, 1)
			}
		}
	}
	v.Used = merge(v.Used)
	if le.Uint16(s[58:]) != 1 {
		v.Whole = "it was not shut down properly, or has errors"
	}
	return fs.folder(v, 2, "", 0)
}

func hasSuper(g int64, sparse bool) bool {
	if g < 2 || !sparse {
		return true
	}
	for _, p := range []int64{3, 5, 7} {
		n := p
		for n < g {
			n *= p
		}
		if n == g {
			return true
		}
	}
	return false
}

func cString(b []byte) string {
	for i, x := range b {
		if x == 0 {
			return string(b[:i])
		}
	}
	return string(b)
}

func (fs *ext4) read(block, n int64) ([]byte, error) {
	if block <= 0 && fs.block > 1024 || block < 0 || (block+n)*fs.block > fs.size {
		return nil, errors.New("damaged ext4")
	}
	return readAt(fs.r, fs.base+block*fs.block, n*fs.block)
}

func (fs *ext4) inode(n uint32) ([]byte, error) {
	if n == 0 || n > fs.inodes || int(n-1)/int(fs.perGroup) >= len(fs.tables) {
		return nil, errors.New("points nowhere")
	}
	return readAt(fs.r, fs.base+fs.tables[(n-1)/fs.perGroup]*fs.block+int64((n-1)%fs.perGroup)*fs.inodeSize, fs.inodeSize)
}

func (fs *ext4) spans(in []byte, size int64) ([]Span, []byte, error) {
	flags := le.Uint32(in[32:])
	switch {
	case flags&0x800 != 0:
		return nil, nil, errors.New(oddCode)
	case flags&0x10000000 != 0:
		return fs.inline(in, size)
	}
	var out []Span
	at := int64(0) // the next byte of the file
	limit := (size + fs.block - 1) / fs.block
	put := func(logical, physical, n int64) error {
		n = min(n, limit-logical)
		if n <= 0 {
			return nil
		}
		if logical*fs.block < at {
			return errors.New("has a damaged map")
		}
		if gap := logical*fs.block - at; gap > 0 {
			out = add(out, -1, gap)
		}
		if physical < 0 {
			out = add(out, -1, n*fs.block)
		} else if physical == 0 || (physical+n)*fs.block > fs.size {
			return errors.New("lies outside the card")
		} else {
			out = add(out, fs.base+physical*fs.block, n*fs.block)
		}
		at = (logical + n) * fs.block
		return nil
	}
	var err error
	if flags&0x80000 != 0 {
		err = fs.extents(in[40:100], put, 0)
	} else {
		for i := int64(0); i < 12 && err == nil; i++ {
			if p := int64(le.Uint32(in[40+4*i:])); p != 0 {
				err = put(i, p, 1)
			}
		}
		per, start := fs.block/4, int64(12)
		for level := int64(1); level <= 3 && err == nil && start < limit; level++ {
			err = fs.indirect(int64(le.Uint32(in[84+4*level:])), level, start, limit, put)
			n := per
			for range level - 1 {
				n *= per
			}
			start += n
		}
	}
	if err != nil {
		return nil, nil, err
	}
	if at < size {
		out = add(out, -1, size-at)
	}
	return out, nil, nil
}

func (fs *ext4) extents(b []byte, put func(int64, int64, int64) error, depth int) error {
	n := int(le.Uint16(b[2:]))
	if le.Uint16(b) != 0xf30a || depth > 5 || 12+12*n > len(b) {
		return errors.New("has a damaged map")
	}
	for i := range n {
		e := b[12+12*i:]
		if le.Uint16(b[6:]) == 0 {
			length := int64(le.Uint16(e[4:]))
			physical := int64(le.Uint16(e[6:]))<<32 | int64(le.Uint32(e[8:]))
			if length > 32768 { // reserved, never written
				length, physical = length-32768, -1
			}
			if err := put(int64(le.Uint32(e)), physical, length); err != nil {
				return err
			}
			continue
		}
		child, err := fs.read(int64(le.Uint16(e[8:]))<<32|int64(le.Uint32(e[4:])), 1)
		if err == nil {
			err = fs.extents(child, put, depth+1)
		}
		if err != nil {
			return err
		}
	}
	return nil
}

func (fs *ext4) indirect(block, level, start, limit int64, put func(int64, int64, int64) error) error {
	if block == 0 || start >= limit {
		return nil
	}
	if level == 0 {
		return put(start, block, 1)
	}
	b, err := fs.read(block, 1)
	if err != nil {
		return err
	}
	step := int64(1)
	for range level - 1 {
		step *= fs.block / 4
	}
	for i := int64(0); i < fs.block/4 && start+i*step < limit; i++ {
		if err := fs.indirect(int64(le.Uint32(b[4*i:])), level-1, start+i*step, limit, put); err != nil {
			return err
		}
	}
	return nil
}

// inline files live in the inode: 60 bytes, then the "system.data" attribute.
func (fs *ext4) inline(in []byte, size int64) ([]Span, []byte, error) {
	data := append([]byte{}, in[40:100]...)
	if fs.inodeSize > 128 && size > 60 {
		first := 128 + int64(le.Uint16(in[128:]))
		if first+4 <= fs.inodeSize && le.Uint32(in[first:]) == 0xea020000 {
			body := in[first+4:]
			for e := body; len(e) >= 16 && le.Uint32(e) != 0; e = e[min(len(e), (16+int(e[0])+3)&^3):] {
				n, off, length := int(e[0]), int(le.Uint16(e[2:])), int(le.Uint32(e[8:]))
				if e[1] == 7 && n == 4 && len(e) >= 20 && string(e[16:20]) == "data" && off+length <= len(body) {
					data = append(data, body[off:off+length]...)
					break
				}
			}
		}
	}
	if int64(len(data)) < size {
		return nil, nil, errors.New("has a damaged map")
	}
	return nil, data[:size], nil
}

func (fs *ext4) folder(v *Volume, number uint32, prefix string, depth int) error {
	if depth > maxDepth || fs.seen[number] {
		return errors.New("a folder contains itself")
	}
	fs.seen[number] = true
	in, err := fs.inode(number)
	if err != nil {
		return err
	}
	size := int64(le.Uint32(in[4:])) | int64(le.Uint32(in[108:]))<<32
	spans, data, err := fs.spans(in, size)
	if err != nil {
		return err
	}
	var blocks [][]byte
	if data != nil { // the first four bytes name the parent
		if len(data) > 60 {
			blocks = append(blocks, data[60:])
		}
		blocks = append(blocks, data[4:min(60, len(data))])
	} else {
		if size > 256*mib {
			return errors.New("a folder is too large")
		}
		all, err := io.ReadAll(&spanReader{fs.r, spans, 0, size})
		if err != nil {
			return err
		}
		for ; int64(len(all)) >= fs.block; all = all[fs.block:] {
			blocks = append(blocks, all[:fs.block])
		}
	}
	type below struct {
		number uint32
		path   string
	}
	var folders []below
	for _, b := range blocks {
		for len(b) >= 8 {
			child, step, n := le.Uint32(b), int(le.Uint16(b[4:])), int(b[6])
			if step < 8 || step > len(b) || 8+n > step {
				break
			}
			name := string(b[8 : 8+n])
			b = b[step:]
			if child == 0 || name == "." || name == ".." || n == 0 {
				continue
			}
			if len(v.Files) >= maxFiles {
				return errors.New("too many files")
			}
			f := File{Path: prefix + name}
			in, err := fs.inode(child)
			if err == nil {
				f.Time = time.Unix(int64(int32(le.Uint32(in[16:]))), 0).UTC()
				switch le.Uint16(in) & 0xf000 {
				case 0x4000:
					f.Dir = true
					folders = append(folders, below{child, f.Path + "/"})
				case 0x8000:
					f.Size = int64(le.Uint32(in[4:])) | int64(le.Uint32(in[108:]))<<32
					if f.Size < 0 || f.Size > 1<<44 {
						err = errors.New("has a damaged size")
					} else {
						f.Spans, f.Data, err = fs.spans(in, f.Size)
					}
				case 0xa000:
					f.Odd = oddLink
				default:
					f.Odd = oddKind
				}
			}
			if err != nil {
				f.Odd = err.Error()
			} else if !goodName(name) {
				f.Odd = "has a damaged name"
			}
			v.Files = append(v.Files, f)
		}
	}
	for _, d := range folders {
		if err := fs.folder(v, d.number, d.path, depth+1); err != nil {
			return fmt.Errorf("%s: %w", d.path, err)
		}
	}
	return nil
}
