// SPDX-License-Identifier: GPL-2.0-or-later

// The birdOS converter turns a card with another system into a birdOS card
// and back. One program, no installation. See docs/CONVERTER.md.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

const usage = `birdOS converter

  bird-converter                      open the window in your browser
  bird-converter look CARD            what is on a card
  bird-converter preview [options] CARD IMAGE BACKUP
  bird-converter convert [options] CARD IMAGE BACKUP
  bird-converter back [options] CARD BACKUP
  bird-converter verify BACKUP

CARD is a card image. This version does not touch real cards.

  -same SYSTEM,...     the old system used birdOS's emulator for these
  -folder NAME=SYSTEM  which console an unknown folder is for, - to leave it
  -sha256 SUM          what the birdOS image must be
  -keep FILE           back: first save the card as it is now
  -other               back: write over a card that is not from this backup
`

func main() {
	if err := command(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "bird-converter:", err)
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
	set := flag.NewFlagSet(args[0], flag.ContinueOnError)
	set.Usage = func() { fmt.Fprint(os.Stderr, usage) }
	job := Job{Answers: Answers{Folders: map[string]string{}, Cores: map[string]bool{}}}
	same := set.String("same", "", "")
	set.Var(pairs(job.Answers.Folders), "folder", "")
	set.StringVar(&job.SHA256, "sha256", "", "")
	keep := set.String("keep", "", "")
	other := set.Bool("other", false, "")
	if err := set.Parse(args[1:]); err != nil {
		return err
	}
	for _, s := range strings.Split(*same, ",") {
		if s != "" {
			job.Answers.Cores[s] = true
		}
	}
	need := map[string]int{"look": 1, "preview": 3, "convert": 3, "back": 2, "verify": 1}[args[0]]
	if need == 0 || set.NArg() != need {
		set.Usage()
		return fmt.Errorf("don't know what to do")
	}
	stage := ""
	say := func(name string) Progress {
		return func(done, all int64) error {
			if name != stage {
				stage = name
				fmt.Fprintln(os.Stderr, name, human(all))
			}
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
	case "look":
		card, err := openCard(set.Arg(0), false)
		if err != nil {
			return err
		}
		defer card.Close()
		c, err := look(card, card.Size())
		if err != nil {
			return err
		}
		fmt.Printf("%s, %s, %s in use\n", detect(c), human(c.Size), human(total(c.Used)))
		if c.Table != "" {
			fmt.Println(c.Table)
		}
		for _, v := range c.Volumes {
			fmt.Printf("%d %s %q %s, %d files %s\n", v.Number, v.Kind, v.Label, human(v.Span.Len), len(v.Files), v.Bad)
		}
		return nil
	case "back":
		return goBack(set.Arg(0), set.Arg(1), *keep, *other, say)
	case "verify":
		b, err := openBackup(set.Arg(0))
		if err != nil {
			return err
		}
		defer b.Close()
		return b.verify(nil, say("verify"))
	}
	job.Card, job.Image, job.Backup = set.Arg(0), set.Arg(1), filepath.Clean(set.Arg(2))
	if args[0] == "preview" {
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
