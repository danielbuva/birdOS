// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"archive/zip"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/ulikunitz/xz"
)

// Pin the device, release and digest together. A newer release needs another
// look at its layout and first start. Never take a download URL from the page.
type release struct {
	Target  string `json:"target"`
	Page    string `json:"page"`
	File    string `json:"file"`
	Digest  string `json:"sha256"`
	Bytes   int64  `json:"bytes"`
	Minimum int64  `json:"minimum"`
	Next    string `json:"next"`
}

var releases = []release{
	{"paperplane", "https://github.com/PaperPlaneOS/paperplane/releases/tag/v0.2.0",
		"paperplane-rg34xx-sp-0.2.0.img.xz", "f01cef1f1b2a0ff182e87cca71da1943685b80a2148bf425bb43f1d930e055b5", 180492620, 4751360*sector + 64*mib,
		"Start PaperPlane once to create GAMES, then shut down from its menu."},
	{"muos", "https://github.com/MustardOS/release/releases/tag/2612_SUPERNOVA",
		"MustardOS_RG34XX-SP_2612_SUPERNOVA-3b415fa0b.img.xz", "96a23d58269027ec7a3fd5068defbdfd122353c0377f682c9658f834b26096f9", 873591332, 0,
		"Let muOS finish its first start. Shut down from its menu before moving your games."},
	{"knulli", "https://github.com/knulli-cfw/knulli-linux/releases/tag/20260511",
		"knulli-h700-rg34xx-sp-scarab-20260511.img.gz", "1bf72be0de75cbf7f0055272f7d1b4b474cffb4e42bc431cac62f448001caf4c", 1964951898, 0,
		"Start Knulli once to set up SHARE. Shut it down from its menu."},
	{"rocknix-ddr3", "https://github.com/ROCKNIX/distribution/releases/tag/20261202",
		"ROCKNIX-H700.aarch64-20261201-DDR3.img.gz", "9cd432c0453ac163167c6a3ff84951d13a9e00081b47617fef2e6469b5d88fa0", 1277661033, 0,
		"Before starting, copy device_trees/sun50i-h700-anbernic-rg34xx-sp.dtb to dtb.img at the root of ROCKNIX. Then start it once and shut it down."},
	{"rocknix-ddr4", "https://github.com/ROCKNIX/distribution/releases/tag/20261202",
		"ROCKNIX-H700.aarch64-20261201-DDR4.img.gz", "c6b340df5ccfaf9ca3f9c822ed73c984a743d8f37b4266694ccebd43e8a89f91", 1277660992, 0,
		"Before starting, copy device_trees/sun50i-h700-anbernic-rg34xx-sp.dtb to dtb.img at the root of ROCKNIX. Then start it once and shut it down."},
	{"baseos", "https://github.com/pvaibhav/BaseOS/releases/tag/v1.7.2",
		"baseos-rg34xxsp-1.7.2.img.zip", "04ed28a5f021481e5a496cf564c49dc9862ce01be745009b198a3a09f48bb3eb", 101262945, 4000000000,
		"Leave TF2 empty. Start BaseOS and shut down at ADD FRONTEND TO SD CARD. Copy the contents of NextUI base to BASEOS, keeping MinUI.zip zipped. Start it again."},
	{"stock", "https://win.anbernic.com/download/586.html",
		"RG34XXSP-V1.0.6-EN16GB-260526.img", "", 0, 0,
		"Start Anbernic's system once and shut it down from its menu."},
}

const noStockSum = "Anbernic publishes no checksum on its RG34XX SP page. The installer cannot authenticate this file. Use only the unpacked .img from that page"

var nextUI = release{"nextui", "https://github.com/LoveRetro/NextUI/releases/tag/v6.15.0",
	"NextUI-20261013-0-base.zip", "d660d064a800bb7019b3f1f0c9d7254fdc33e92cf478e6cc9b480d6788be8f2e", 130448580, 0,
	"Copy the contents to BASEOS after first start. Leave MinUI.zip zipped."}

func imageInZip(f *os.File, size int64) (io.ReadCloser, error) {
	z, err := zip.NewReader(f, size)
	if err != nil {
		return nil, err
	}
	var image *zip.File
	for _, entry := range z.File {
		if entry.Mode().IsRegular() && strings.HasSuffix(strings.ToLower(entry.Name), ".img") {
			if image != nil {
				return nil, errors.New("the archive has more than one card image")
			}
			image = entry
		}
	}
	if image == nil {
		return nil, errors.New("this ZIP has no card image")
	}
	return image.Open()
}

func published(target string) (release, error) {
	for _, r := range releases {
		if r.Target == target {
			return r, nil
		}
	}
	return release{}, fmt.Errorf("unknown destination %q", target)
}

func (r release) url() string {
	return strings.Replace(r.Page, "/releases/tag/", "/releases/download/", 1) + "/" + r.File
}

var downloadClient = &http.Client{Timeout: 2 * time.Hour, CheckRedirect: func(req *http.Request, via []*http.Request) error {
	u := req.URL
	if len(via) > 5 || u.Scheme != "https" || u.User != nil || u.Host != "release-assets.githubusercontent.com" {
		return errors.New("the download left the official release")
	}
	return nil
}}

func checkDigest(f *os.File, r release, want string) (string, error) {
	info, err := f.Stat()
	if err != nil {
		return "", err
	}
	if !info.Mode().IsRegular() || info.Size() <= 0 || r.Bytes != 0 && info.Size() != r.Bytes {
		return "", fmt.Errorf("choose the complete %s file from %s", r.File, r.Page)
	}
	h := sha256.New()
	if _, err = io.Copy(h, io.NewSectionReader(f, 0, info.Size())); err != nil {
		return "", err
	}
	got := hex.EncodeToString(h.Sum(nil))
	if r.Digest != "" && got != r.Digest || want != "" && !strings.EqualFold(want, got) {
		return "", fmt.Errorf("the SHA-256 checksum does not match %s. Download it again from %s", r.File, r.Page)
	}
	return got, nil
}

// download keeps only a complete, verified archive. Check cached files too.
func (r release) download(dir string, progress Progress) (string, error) {
	if r.Digest == "" {
		return "", fmt.Errorf("no published checksum. Get the RG34XX SP image from %s", r.Page)
	}
	name := filepath.Join(dir, r.File)
	if f, err := os.Open(name); err == nil {
		defer f.Close()
		_, err = checkDigest(f, r, "")
		return name, err
	} else if !os.IsNotExist(err) {
		return "", err
	}
	if free := freeSpace(dir); free >= 0 && free < r.Bytes {
		return "", errors.New("there is not enough room for the download")
	}
	resp, err := downloadClient.Get(r.url())
	if err != nil {
		return "", fmt.Errorf("could not reach %s", r.Page)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return "", fmt.Errorf("download failed (%d). See %s", resp.StatusCode, r.Page)
	}
	f, err := os.CreateTemp(dir, ".bird-download-*")
	if err != nil {
		return "", err
	}
	defer func() { f.Close(); os.Remove(f.Name()) }()
	buf := make([]byte, piece)
	for done := int64(0); done < r.Bytes; {
		n, e := io.ReadFull(resp.Body, buf[:min(piece, r.Bytes-done)])
		if e != nil {
			return "", fmt.Errorf("incomplete download of %s: %w", r.File, e)
		}
		if _, err = f.Write(buf[:n]); err != nil {
			return "", err
		}
		done += int64(n)
		if err = progress(done, r.Bytes); err != nil {
			return "", err
		}
	}
	if n, e := resp.Body.Read(buf[:1]); n != 0 || e != io.EOF {
		return "", errors.New("unexpected data after the download")
	}
	if err = f.Sync(); err != nil {
		return "", err
	}
	if _, err = checkDigest(f, r, ""); err != nil {
		return "", err
	}
	if err = f.Close(); err != nil {
		return "", err
	}
	if _, err = os.Lstat(name); !os.IsNotExist(err) {
		return "", errors.New("the download needs a file of its own")
	}
	return name, os.Rename(f.Name(), name)
}

func (j Job) foreign() bool { return j.Target != "" && j.Target != "birdos" }

// Open an official archive as a private, bounded snapshot. Neither the file
// picker nor a supplied -sha256 can override a published checksum.
func (j Job) openBase(size int64) (*baseImage, error) {
	dir := filepath.Dir(j.Backup)
	if !j.foreign() {
		return openImage(j.Image, dir, j.SHA256)
	}
	r, err := published(j.Target)
	if err != nil {
		return nil, err
	}
	if r.Digest == "" {
		if !j.NoChecksum {
			return nil, fmt.Errorf("%s. After checking its source, use -no-checksum to continue. See %s", noStockSum, r.Page)
		}
		name := strings.ToUpper(filepath.Base(j.Image))
		model := strings.NewReplacer("-", "", "_", "", " ", "").Replace(name)
		if !strings.Contains(model, "RG34XXSP") || !strings.HasSuffix(name, ".IMG") {
			return nil, fmt.Errorf("choose the unpacked RG34XX SP .img from %s", r.Page)
		}
	}
	src, err := os.Open(j.Image)
	if err != nil {
		return nil, err
	}
	defer src.Close()
	sum, err := checkDigest(src, r, j.SHA256)
	if err != nil {
		return nil, err
	}
	var in io.Reader = src
	switch {
	case strings.HasSuffix(r.File, ".img.zip"):
		var z io.ReadCloser
		z, err = imageInZip(src, r.Bytes)
		if err == nil {
			defer z.Close()
			in = z
		}
	case strings.HasSuffix(r.File, ".xz"):
		in, err = xz.NewReader(src)
	case strings.HasSuffix(r.File, ".gz"):
		var z *gzip.Reader
		z, err = gzip.NewReader(src)
		if err == nil {
			defer z.Close()
			in = z
		}
	}
	if err != nil {
		return nil, err
	}
	out, err := os.CreateTemp(dir, ".bird-image-*")
	if err != nil {
		return nil, err
	}
	b := &baseImage{f: out, scratch: out.Name(), sum: sum, release: &r}
	if os.Remove(b.scratch) == nil {
		b.scratch = ""
	}
	ok := false
	defer func() {
		if !ok {
			b.Close()
		}
	}()
	w := &holes{out}
	b.size, err = io.Copy(w, io.LimitReader(in, size+1))
	if err != nil {
		return nil, fmt.Errorf("cannot unpack %s: %w", r.File, err)
	}
	if b.size > size || size < r.Minimum {
		return nil, fmt.Errorf("%w for %s. It holds %s", errFull, r.File, human(size))
	}
	if err = w.finish(); err != nil {
		return nil, err
	}
	if b.size < 2*sector || b.size%sector != 0 {
		return nil, errors.New("this is not a complete card image")
	}
	// Some releases deliberately omit empty partitions created at first
	// boot. Check their bounds against the destination, not the archive.
	parts, err := partitions(out, size)
	if err != nil || len(parts) == 0 || parts[0].span.Off == 0 || parts[0].span.Off >= b.size {
		return nil, errors.New("this image has no usable card partition table")
	}
	if r.Digest == "" {
		// Without an upstream digest we can still check our private copy
		// against the file that was selected, and any sum supplied with it.
		if _, err = checkDigest(out, r, sum); err != nil {
			return nil, err
		}
	}
	ok = true
	return b, nil
}
