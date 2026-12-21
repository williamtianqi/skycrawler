// Package skycrawler calls the local SkyCrawler CLI without invoking a shell.
package skycrawler

import (
	"context"
	"encoding/json"
	"fmt"
	"os/exec"
	"strconv"
	"strings"
)

type Page struct {
	URL                         string
	URLSHA256                   string `json:"url_sha256"`
	Status                      *int
	OK                          bool
	Error                       *string
	Title, Text, Markdown, HTML string
	Links                       []string
}
type Summary struct{ Inputs, Unique, Duplicates, Succeeded, Failed, Resumed int }
type Crawler struct{ Binary string }

func (c Crawler) call(ctx context.Context, dest any, input string, args ...string) error {
	name := c.Binary
	if name == "" {
		name = "skycrawler"
	}
	cmd := exec.CommandContext(ctx, name, args...)
	cmd.Stdin = strings.NewReader(input)
	out, err := cmd.Output()
	if e, ok := err.(*exec.ExitError); ok {
		return fmt.Errorf("%w: %s", err, e.Stderr)
	}
	if err != nil {
		return err
	}
	return json.Unmarshal(out, dest)
}
func (c Crawler) Fetch(ctx context.Context, url string) (p Page, err error) {
	err = c.call(ctx, &p, "", "fetch", url)
	return
}
func (c Crawler) Parse(ctx context.Context, html, url string) (p Page, err error) {
	err = c.call(ctx, &p, html, "parse", url)
	return
}
func (c Crawler) Run(ctx context.Context, input, output string, workers int) (s Summary, err error) {
	err = c.call(ctx, &s, "", "run", input, output, strconv.Itoa(workers))
	return
}
