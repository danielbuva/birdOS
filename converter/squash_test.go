// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"bytes"
	"math/rand"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

func TestPacked(t *testing.T) {
	tool, err := exec.LookPath("mksquashfs")
	if err != nil {
		t.Skip("mksquashfs is missing")
	}
	dir, random := t.TempDir(), rand.New(rand.NewSource(1))
	noise := make([]byte, 300_000)
	random.Read(noise)
	files := map[string][]byte{"empty": {}, "small": []byte("one line\n"), "noise": noise, "hole": make([]byte, 400_000),
		"exact": noise[:131072], "text": bytes.Repeat([]byte("the same again\n"), 20_000)}
	for i := range 700 { // more names and records than fit one block
		files["many-"+string(rune('a'+i%26))+string(rune('a'+i/26))] = noise[i : i+200]
	}
	for name, data := range files {
		must(t, os.WriteFile(filepath.Join(dir, name), data, 0600))
	}
	out := filepath.Join(t.TempDir(), "bird.sqfs")
	if text, err := exec.Command(tool, dir, out, "-comp", "zstd", "-b", "128K", "-quiet", "-no-progress", "-no-xattrs").CombinedOutput(); err != nil {
		t.Fatalf("%v %s", err, text)
	}
	pack, err := os.ReadFile(out)
	must(t, err)
	for name, want := range files {
		if got, err := packed(pack, name); err != nil || !bytes.Equal(got, want) {
			t.Fatal(name, len(got), len(want), err)
		}
	}
	if got, err := packed(pack, "absent"); got != nil || err != nil {
		t.Fatal("found a file that isn't there")
	}
	for range 300 { // damaged: an error or other bytes, never a crash
		bad := bytes.Clone(pack[:len(pack)-random.Intn(len(pack)/2)*random.Intn(2)])
		for range 1 + random.Intn(8) {
			bad[96+random.Intn(len(bad)-96)] ^= byte(1 + random.Intn(255))
		}
		packed(bad, "text")
		packed(bad, "many-aa")
	}
}
