// Package loot persists the targeted loot discovered by scanning, one file
// per day. Each successful scan updates its map's entry in that day's file, so
// over a day the file accumulates the loot for every area (ny, bk, dc, cp).
//
// Files are named daily_loot_YYYY_MM_DD.json so the newest is always the
// lexicographically largest — "latest loot" is just the last filename.
package loot

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	"div2-targeted-loot/internal/scanner"
)

const (
	resetOffset = 8 * time.Hour // Game rotation starts at 08:00 UTC.
	filePrefix  = "daily_loot_"
	fileSuffix  = ".json"
	fileDate    = "2006_01_02" // used in filenames
	isoDate     = "2006-01-02" // used in the JSON body
)

var mapNames = map[string]string{
	"dc": "Washington, D.C.",
	"ny": "New York",
	"bk": "Brooklyn",
	"cp": "Central Park",
}

// LocationLoot is the distilled result for one map marker.
type LocationLoot struct {
	Marker     string             `json:"marker"` // in-game map marker (keyed by place name)
	Status     string             `json:"status"`
	Loot       string             `json:"loot"` // empty for unconfirmed rows
	ItemID     string             `json:"itemId,omitempty"`
	Group      string             `json:"group,omitempty"`
	Asset      string             `json:"asset,omitempty"` // icon URL, e.g. /assets/division2/...
	Score      float64            `json:"score"`
	Margin     float64            `json:"margin"`
	Warnings   []string           `json:"warnings,omitempty"`
	Suggestion *scanner.IconMatch `json:"suggestion,omitempty"`
}

// MapLoot is the loot for one area on a given day.
type MapLoot struct {
	Map       string                  `json:"map"`
	Name      string                  `json:"name"`
	ScannedAt time.Time               `json:"scannedAt"`
	ImageHash string                  `json:"imageHash"`
	Locations map[string]LocationLoot `json:"locations"`
}

// DailyLoot is one day's loot across every scanned area.
type DailyLoot struct {
	Date    string             `json:"date"`
	Updated time.Time          `json:"updated"`
	Maps    map[string]MapLoot `json:"maps"`
}

// Store reads and writes daily loot files under a directory.
type Store struct {
	dir string
	mu  sync.Mutex
	now func() time.Time // injectable clock, for tests
}

func NewStore(dir string) (*Store, error) {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return nil, fmt.Errorf("create loot dir: %w", err)
	}
	return &Store{dir: dir, now: func() time.Time { return time.Now().UTC() }}, nil
}

// Save records a scan result under its map key in today's file and returns the
// updated day. Scanning the same map again the same day overwrites its entry.
func (s *Store) Save(res *scanner.ScanResult) (DailyLoot, error) {
	if res == nil || res.Map == "" {
		return DailyLoot{}, fmt.Errorf("empty scan result")
	}
	s.mu.Lock()
	defer s.mu.Unlock()

	now := s.now().UTC()
	rotation := now.Add(-resetOffset)
	name := filePrefix + rotation.Format(fileDate) + fileSuffix

	daily, err := s.read(name)
	if err != nil && !os.IsNotExist(err) {
		return DailyLoot{}, err
	}
	if daily.Maps == nil {
		daily.Maps = map[string]MapLoot{}
	}
	daily.Date = rotation.Format(isoDate)
	daily.Updated = now
	daily.Maps[res.Map] = distill(res, now)

	if err := s.write(name, daily); err != nil {
		return DailyLoot{}, err
	}
	return daily, nil
}

// Latest returns the most recent day's loot, or an empty set if none exists.
func (s *Store) Latest() (DailyLoot, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	entries, err := os.ReadDir(s.dir)
	if err != nil {
		return DailyLoot{}, fmt.Errorf("read loot dir: %w", err)
	}
	var names []string
	for _, e := range entries {
		n := e.Name()
		if !e.IsDir() && strings.HasPrefix(n, filePrefix) && strings.HasSuffix(n, fileSuffix) {
			names = append(names, n)
		}
	}
	if len(names) == 0 {
		return DailyLoot{Date: "", Maps: map[string]MapLoot{}}, nil
	}
	sort.Strings(names) // zero-padded dates sort chronologically
	return s.read(names[len(names)-1])
}

func (s *Store) read(name string) (DailyLoot, error) {
	data, err := os.ReadFile(filepath.Join(s.dir, name))
	if err != nil {
		return DailyLoot{}, err
	}
	var d DailyLoot
	if err := json.Unmarshal(data, &d); err != nil {
		return DailyLoot{}, fmt.Errorf("parse %s: %w", name, err)
	}
	return d, nil
}

func (s *Store) write(name string, d DailyLoot) error {
	data, err := json.MarshalIndent(d, "", "  ")
	if err != nil {
		return err
	}
	// Write to a temp file then rename, so a reader never sees a half-written file.
	tmp := filepath.Join(s.dir, name+".tmp")
	if err := os.WriteFile(tmp, data, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, filepath.Join(s.dir, name))
}

// distill reduces a full scan result to the stored loot, keyed by the
// human-readable location name (falling back to the marker when a location has
// no catalogued name). Only clean candidates populate the loot fields.
func distill(res *scanner.ScanResult, scannedAt time.Time) MapLoot {
	locs := make(map[string]LocationLoot, len(res.Results))
	for marker, r := range res.Results {
		key := strings.TrimSpace(r.Location)
		if key == "" {
			key = marker
		}
		row := LocationLoot{
			Marker: marker, Status: r.Status, Score: r.Score,
			Margin: r.Margin, Warnings: r.Warnings,
		}
		if len(r.Top) > 0 {
			best := r.Top[0]
			if r.Status == "candidate" && len(r.Warnings) == 0 {
				row.Loot, row.ItemID = best.Name, best.ItemID
				row.Group, row.Asset = best.Group, best.Asset
			} else {
				row.Suggestion = &best
			}
		}
		locs[key] = row
	}
	return MapLoot{
		Map:       res.Map,
		Name:      displayName(res.Map),
		ScannedAt: scannedAt,
		ImageHash: res.ImageHash,
		Locations: locs,
	}
}

func displayName(m string) string {
	if n, ok := mapNames[m]; ok {
		return n
	}
	return strings.ToUpper(m)
}
