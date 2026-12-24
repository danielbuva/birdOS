// SPDX-License-Identifier: GPL-2.0-or-later

package main

import (
	"crypto/subtle"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sync"
	"time"
)

//go:embed page.html
var page []byte

// The window is a page in the person's own browser. The program answers only
// on this computer, only under its own address, and only with the secret that
// is in the link it opened.
type server struct {
	secret, host string
	mu           sync.Mutex
	stage        string
	done, all    int64
	busy         bool
	failed       string
	plan         *Plan
	stop         bool
}

var errStopped = errors.New("stopped")

func (s *server) say(stage string) Progress {
	return func(done, all int64) error {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.stage, s.done, s.all = stage, done, all
		// Stopping is free until the card is being written. Then a second
		// run finishes it, or going back does.
		if s.stop {
			return errStopped
		}
		return nil
	}
}

func (s *server) start(work func() (*Plan, error)) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.busy {
		return errors.New("still busy")
	}
	s.busy, s.stop, s.failed, s.plan, s.stage, s.done, s.all = true, false, "", nil, "look", 0, 0
	go func() {
		plan, err := work()
		s.mu.Lock()
		defer s.mu.Unlock()
		s.busy, s.plan = false, plan
		if err != nil {
			s.failed = err.Error()
		} else {
			s.stage = "done"
		}
	}()
	return nil
}

func (s *server) handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write(page)
	})
	api := func(name string, work func(*json.Decoder) (any, error)) {
		mux.HandleFunc("POST /"+name, func(w http.ResponseWriter, r *http.Request) {
			if subtle.ConstantTimeCompare([]byte(r.Header.Get("X-Secret")), []byte(s.secret)) != 1 {
				http.Error(w, "no", http.StatusForbidden)
				return
			}
			out, err := work(json.NewDecoder(http.MaxBytesReader(w, r.Body, mib)))
			if err != nil {
				out = map[string]string{"error": err.Error()}
			}
			w.Header().Set("Content-Type", "application/json")
			json.NewEncoder(w).Encode(out)
		})
	}
	api("begin", func(*json.Decoder) (any, error) {
		home, _ := os.UserHomeDir()
		return map[string]any{"systems": sortedKeys(systems), "backup": filepath.Join(home, "card-"+time.Now().Format("2006-01-02")+".birdbackup")}, nil
	})
	api("preview", func(d *json.Decoder) (any, error) {
		var j Job
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		return j.preview()
	})
	api("convert", func(d *json.Decoder) (any, error) {
		var j Job
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		return true, s.start(func() (*Plan, error) { return j.run(s.say) })
	})
	api("back", func(d *json.Decoder) (any, error) {
		var j struct {
			Card, Backup, Keep string
			Other              bool
		}
		if err := d.Decode(&j); err != nil {
			return nil, err
		}
		return true, s.start(func() (*Plan, error) { return nil, goBack(j.Card, j.Backup, j.Keep, "", j.Other, s.say) })
	})
	api("state", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		defer s.mu.Unlock()
		return map[string]any{"stage": s.stage, "done": s.done, "all": s.all, "busy": s.busy, "failed": s.failed, "plan": s.plan}, nil
	})
	api("stop", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.stop = true
		return true, nil
	})
	api("quit", func(*json.Decoder) (any, error) {
		s.mu.Lock()
		defer s.mu.Unlock()
		if s.busy {
			return nil, errors.New("still busy")
		}
		time.AfterFunc(200*time.Millisecond, func() {
			if b := keptImage; b != nil {
				keptImage = nil
				b.Close()
			}
			os.Exit(0)
		})
		return true, nil
	})
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != s.host { // another site's name pointing here
			http.Error(w, "no", http.StatusForbidden)
			return
		}
		w.Header().Set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		mux.ServeHTTP(w, r)
	})
}

func serve() error {
	keepImage = true
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return err
	}
	s := &server{secret: newID() + newID(), host: l.Addr().String()}
	link := "http://" + s.host + "/#" + s.secret // behind # a browser never sends it
	fmt.Println("The converter is open in your browser. If not, open this link:")
	fmt.Println(link)
	if os.Getenv("BIRD_NO_BROWSER") == "" {
		switch runtime.GOOS {
		case "darwin":
			exec.Command("open", link).Start()
		case "windows":
			exec.Command("rundll32", "url.dll,FileProtocolHandler", link).Start()
		default:
			exec.Command("xdg-open", link).Start()
		}
	}
	return http.Serve(l, s.handler())
}
