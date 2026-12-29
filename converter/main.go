// SPDX-License-Identifier: GPL-2.0-or-later

// Install a system on an RG34XX SP card or restore a backup. See docs/CONVERTER.md.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const usage = `birdOS converter

  bird-converter                      open the window in your browser
  bird-converter cards                the cards in this computer's readers
  bird-converter look CARD            what is on a card
  bird-converter preview [options] CARD IMAGE BACKUP
  bird-converter convert [options] CARD IMAGE BACKUP
  bird-converter move-off [options] OLD_CARD IMAGE FILE   copy what moves into FILE. The old card is only read
  bird-converter move-on -erase NEW_CARD FILE             birdOS and those files on another card
  bird-converter preview-carry -to SYSTEM [options] CARD OLD_BACKUP CURRENT_BACKUP
  bird-converter carry -to SYSTEM [options] CARD OLD_BACKUP CURRENT_BACKUP
  bird-converter back [options] CARD BACKUP
  bird-converter compare CARD BACKUP  every file against the backup
  bird-converter verify BACKUP
  bird-converter get [-build LINK_OR_CODE] [-part NAME] FOLDER   birdOS from its page

CARD is a card image, or on a Mac a card such as disk6. To change a real card,
use the longer name that "look" prints for it.

  -to paperplane,muos,knulli,rocknix-ddr3,rocknix-ddr4,baseos,stock
                       use a published RG34XX SP image with get, preview or convert (default birdos)
  -to nextui           add the verified base package to BaseOS after first start
  -same SYSTEM,...     the old system used the destination emulator for these
  -same-build SYSTEM,...  allow states only with the same exact build and state format
  -fresh               install just the system and still make a backup
  -folder NAME=SYSTEM  which console an unknown folder is for, - to leave it
  -sha256 SUM          additional check of the archive or image
  -no-checksum         stock only, accept the lack of an official checksum
  -keep FILE           back: first save the card as it is now
  -report FILE         back: then compare every file and write what is the same
  -erase               convert, move-on: nothing on the card is needed. No backup and no way back, so leave BACKUP out
  -drop                back: what was played on birdOS may go
  -other               back: everything on the card may go, also when it is not from this backup
`

func main() {
	if len(os.Args) > 1 {
		console()
	}
	if err := command(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "bird-converter:", err)
		if e := (cardError{}); errors.As(err, &e) {
			fmt.Fprintln(os.Stderr, e.detail())
		}
		os.Exit(1)
	}
}

type pairs map[string]string

func (p pairs) String() string { return "" }
func (p pairs) Set(s string) error {
	i := strings.LastIndex(s, "=")
	if i < 1 {
		return fmt.Errorf("expected NAME=SYSTEM")
	}
	p[s[:i]] = s[i+1:]
	return nil
}

func command(args []string) error {
	if len(args) == 0 {
		return serve()
	}
	if args[0] == "open-disk" { // started by this program itself, see askOpen
		return openFor(args[1:])
	}
	set := flag.NewFlagSet(args[0], flag.ContinueOnError)
	set.Usage = func() { fmt.Fprint(os.Stderr, usage) }
	job := Job{Answers: Answers{Folders: map[string]string{}, Cores: map[string]bool{}}}
	set.StringVar(&job.Target, "to", "birdos", "")
	same := set.String("same", "", "")
	builds := set.String("same-build", "", "")
	set.BoolVar(&job.Answers.Fresh, "fresh", false, "")
	set.Var(pairs(job.Answers.Folders), "folder", "")
	set.BoolVar(&job.NoChecksum, "no-checksum", false, "")
	set.StringVar(&job.SHA256, "sha256", "", "")
	keep := set.String("keep", "", "")
	report := set.String("report", "", "")
	part, build := set.String("part", "", ""), set.String("build", "p=standard", "")
	drop := set.Bool("drop", false, "")
	other := set.Bool("other", false, "")
	set.BoolVar(&job.Unsaved, "erase", false, "")
	if err := set.Parse(args[1:]); err != nil {
		return err
	}
	job.Answers.Builds = map[string]bool{}
	for _, s := range strings.Split(*builds, ",") {
		if s != "" {
			job.Answers.Builds[s] = true
		}
	}
	for _, s := range strings.Split(*same, ",") {
		if s != "" {
			job.Answers.Cores[s] = true
		}
	}
	need, known := map[string]int{"cards": 0, "look": 1, "preview": 3, "carry": 3, "preview-carry": 3, "convert": 3, "back": 2, "compare": 2, "verify": 1, "get": 1, "move-off": 3, "move-on": 2}[args[0]]
	if job.Unsaved {
		known, need = args[0] == "convert" || args[0] == "move-on", 2
	}
	if !known || set.NArg() != need {
		set.Usage()
		return fmt.Errorf("don't know what to do")
	}
	stage, began, bytes := "", time.Now(), int64(0)
	over := func() {
		if t := time.Since(began); stage != "" {
			fmt.Fprintf(os.Stderr, "%s: %s in %.0f s, %.0f MB/s\n", stage, human(bytes), t.Seconds(), float64(bytes)/1e6/t.Seconds())
		}
	}
	defer func() { over() }()
	say := func(name string) Progress {
		start := time.Now()
		return func(done, all int64) error {
			if name != stage {
				over()
				stage, began = name, start
			}
			bytes = done
			return nil
		}
	}
	print := func(v any) error {
		out := json.NewEncoder(os.Stdout)
		out.SetIndent("", " ")
		out.SetEscapeHTML(false)
		return out.Encode(v)
	}
	switch args[0] {
	case "cards":
		all, err := disks()
		if err != nil {
			return err
		}
		for _, d := range all {
			why := d.refuse(testImages)
			if why != "" {
				why = ", " + why
			}
			fmt.Printf("%s  %s  %s %q%s\n", d.Name, human(d.Size), d.Media, d.Volumes, why)
		}
		return nil
	case "look":
		card, err := openCard(set.Arg(0), false)
		if err != nil {
			return err
		}
		defer card.Close()
		s, err := study(card)
		if err != nil {
			return err
		}
		if c := s.c; c != nil {
			fmt.Printf("%s, %s, %s in use\n", detect(c), human(c.Size), human(total(c.Used)))
			if c.Table != "" {
				fmt.Println(c.Table)
			}
			for _, v := range c.Volumes {
				fmt.Printf("%d %s %q %s, %d files %s\n", v.Number, v.Kind, v.Label, human(v.Span.Len), len(v.Files), v.Bad)
			}
		}
		if id := s.id; s.half {
			r := recorded(id)
			fmt.Printf("Half converted. The backup is %s %s\n", id, r.Path)
			if !r.Returning && r.SourceID != "" {
				fmt.Printf("Bring files from %s %s to %s again, or put the backup back.\n", r.SourceID, r.Source, r.Target)
			}
		} else if s.cut {
			fmt.Println("The write was interrupted without a backup. Start over to finish.")
		} else if id == "" {
			matches := suggestions(card)
			for _, a := range matches {
				fmt.Printf("Possible backup (check the date and system): %s %s %s\n", a.Made, a.Was, a.Path)
			}
			for _, a := range otherRecords(matches) {
				fmt.Printf("Other backup on this computer: %s %s %s\n", a.Made, a.Was, a.Path)
			}

		}
		if d, ok := card.(*deviceCard); ok {
			name, err := d.code()
			if err != nil {
				return err
			}
			fmt.Printf("To change this card, call it %s\n", name)
		}
		return nil
	case "back":
		lose := loseNothing
		if *other {
			lose = loseAny
		} else if *drop {
			lose = loseBird
		}
		return goBack(set.Arg(0), set.Arg(1), *keep, *report, lose, say)
	case "compare":
		report := set.Arg(1) + ".compare.txt"
		if sameFile(report, set.Arg(0)) || sameFile(report, set.Arg(1)) {
			return errors.New("the list needs a file of its own")
		}
		if err := apart(set.Arg(0), set.Arg(1), report); err != nil {
			return err
		}
		card, err := openCard(set.Arg(0), false)
		if err != nil {
			return err
		}
		defer card.Close()
		return compareWith(card, set.Arg(1), report, say)
	case "get":
		if job.foreign() {
			r, err := published(job.Target)
			if job.Target == "nextui" {
				r, err = nextUI, nil
			}
			if err != nil {
				return err
			}
			name, err := r.download(set.Arg(0), say("get"))
			if err == nil {
				fmt.Println(name)
			}
			return err
		}
		o, err := offered()
		if err != nil {
			return err
		}
		var needs []Need
		for _, p := range strings.Split(*part, ",") {
			needs = append(needs, Need{Part: p})
		}
		b, err := o.read(*build)
		if err != nil {
			return err
		}
		name, err := getImage(o, b.with(needs), set.Arg(0), nil)
		if err == nil {
			fmt.Println(name)
		}
		return err
	case "verify":
		b, err := openBackup(set.Arg(0))
		if err != nil {
			return err
		}
		defer b.Close()
		return b.verify(nil, say("verify"))
	}
	if job.Target == "stock" && !strings.HasSuffix(args[0], "carry") {
		fmt.Fprintln(os.Stderr, noStockSum)
	}
	job.Card, job.Image = set.Arg(0), set.Arg(1)
	job.Other = args[0] == "move-off"
	if args[0] == "move-on" {
		job.Move, job.Image = filepath.Clean(set.Arg(1)), ""
	} else if job.Unsaved {
		job.Answers.Fresh = true
		job.Backup = filepath.Join(os.TempDir(), "none") // only its folder is used, to unpack
		fmt.Fprintln(os.Stderr, "You chose to erase the card. No backup will be made and there is no way back.")
	} else {
		job.Backup = filepath.Clean(set.Arg(2))
	}
	if strings.HasSuffix(args[0], "carry") {
		job.Source, job.Image = job.Image, ""
		if job.Source == "" {
			return errors.New("choose the original backup")
		}
	}
	if args[0] == "preview" || args[0] == "preview-carry" {
		p, err := job.preview()
		if err != nil {
			return err
		}
		return print(p)
	}
	plan, err := job.run(say)
	if err != nil {
		return err
	}
	return print(plan)
}
