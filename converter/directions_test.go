// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
)

func TestWindowDirections(t *testing.T) {
	for _, r := range releases {
		t.Run(r.Target, func(t *testing.T) {
			useTempRecords(t)
			dir := t.TempDir()
			p := person{t, &server{secret: "test", host: "localhost"}}
			defer p.s.release()
			var start struct {
				Releases []release
				NextUI   release
			}
			if msg := p.ask("begin", nil, &start); msg != "" || len(start.Releases) != len(releases) || start.NextUI != nextUI {
				t.Fatal("catalog", msg)
			}
			old := bytes.Repeat([]byte{0x67}, 4*mib)
			raw := fakeImage(r.Target)
			name := filepath.Join(dir, "card.img")
			must(t, os.WriteFile(name, old, 0600))
			j := Job{Backup: filepath.Join(dir, "copy.birdbackup"), Target: r.Target, Answers: Answers{Fresh: true}}
			if r.Digest == "" {
				j.Image = filepath.Join(dir, r.File)
				must(t, os.WriteFile(j.Image, raw, 0600))
			} else {
				var packed []byte
				j.Image, packed = standIn(t, r, raw)
				if r.Target == "muos" { // Download from a made-up page. No birdOS offer.
					old := downloadClient.Transport
					defer func() { downloadClient.Transport = old }()
					downloadClient.Transport = roundTrip(func(req *http.Request) (*http.Response, error) {
						if req.URL.String() != r.url() {
							t.Errorf("wrong release %s", req.URL)
						}
						return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(packed))}, nil
					})
					j.Image = ""
				}
			}
			p.look(name)
			var preview Preview
			if r.Digest == "" {
				if msg := p.ask("preview", j, &preview); msg == "" {
					t.Fatal("missing checksum not disclosed")
				}
				j.NoChecksum = true
			}
			if msg := p.ask("preview", j, &preview); msg != "" || preview.Target != r.Target || preview.Next != r.Next {
				t.Fatal(msg, preview)
			}
			if msg := p.ask("convert", j, nil); msg != "" {
				t.Fatal(msg)
			}
			state := p.wait("")
			if state.Failed != "" || state.Open || !state.Touched {
				t.Fatal(state.Failed)
			}
			var result struct{ Target, Next, Backup, Copy, Report string }
			must(t, json.Unmarshal(state.Result, &result))
			if result.Target != r.Target || result.Next == "" || result.Backup != j.Backup || result.Copy != name || result.Report == "" {
				t.Fatal(result)
			}
			if got, _ := os.ReadFile(name); !bytes.Equal(got[:len(raw)], raw) {
				t.Fatal("wrong image")
			}
			// A new window can suggest this backup, but cannot infer ownership.
			p = person{t, &server{secret: "new", host: "localhost"}}
			defer p.s.release()
			seen := p.look(name)
			if len(seen.Backups) != 1 || seen.Backups[0].Own || seen.Backups[0].Path != j.Backup {
				t.Fatal(seen)
			}
			if msg := p.ask("back", map[string]any{"backup": j.Backup, "keep": true}, nil); msg != "" {
				t.Fatal(msg)
			}
			if e := p.wait(""); e.Failed != "" {
				t.Fatal(e.Failed)
			}
			if got, _ := os.ReadFile(name); !bytes.Equal(got, old) {
				t.Fatal("did not restore")
			}
		})
	}
}
