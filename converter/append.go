// SPDX-License-Identifier: GPL-2.0-or-later
package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"sort"
)

// An addition is a stream split across one or more extents on the data
// partition. Plan all allocations before touching the partition table.
type addition struct {
	spans []Span
	size  int64
	open  func() io.Reader
}

type changes []addition

func (a *changes) bytes(spans []Span, data []byte) {
	*a = append(*a, addition{spans, int64(len(data)), func() io.Reader { return bytes.NewReader(data) }})
}

func (a changes) check(area Span) (int64, error) {
	var spans []Span
	var written int64
	for _, item := range a {
		if item.size < 0 || item.size > total(item.spans) {
			return 0, errors.New("incomplete allocation")
		}
		written += item.size
		spans = append(spans, item.spans...)
	}
	sort.Slice(spans, func(i, j int) bool { return spans[i].Off < spans[j].Off })
	end := max(area.Off, sector)
	for _, s := range spans {
		if s.Len <= 0 || s.Off < end || s.Off > area.end()-s.Len {
			return 0, errors.New("overlapping additions or a write outside the data partition")
		}
		end = s.end()
	}
	return written, nil
}

// Skip gaps even when small. Other files can be using those clusters.
func (a changes) write(w *writer) error {
	for _, item := range a {
		src, left := item.open(), item.size
		for _, s := range item.spans {
			if s.Off != w.at+int64(len(w.buf)) {
				if err := w.flush(); err != nil {
					return err
				}
				w.at = s.Off
			}
			n := min(left, s.Len)
			if _, err := io.CopyN(w, src, n); err != nil {
				return fmt.Errorf("copy to %d: %w", s.Off, err)
			}
			left -= n
		}
		if left != 0 {
			return io.ErrUnexpectedEOF
		}
	}
	return w.flush()
}
