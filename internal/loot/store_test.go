package loot

import (
	"testing"
	"time"

	"div2-targeted-loot/internal/scanner"
)

func fixedClock(t time.Time) func() time.Time { return func() time.Time { return t } }

func keys(m map[string]LocationLoot) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	return out
}

func sampleResult(mapID string) *scanner.ScanResult {
	return &scanner.ScanResult{
		Map:       mapID,
		ImageHash: "abc123",
		Results: map[string]scanner.LocationResult{
			"A": {Location: "Civic Center", Status: "candidate", Score: 0.92, Top: []scanner.IconMatch{
				{ItemID: "striker", Name: "Striker's Battlegear", Group: "gearsets", Asset: "/assets/division2/gearsets/striker.png", Score: 0.92},
			}},
			// No location name -> falls back to the marker as the key.
			"1": {Location: "", Status: "unknown", Score: 0.4, Top: []scanner.IconMatch{
				{ItemID: "x", Name: "Guess", Group: "gear", Asset: "/assets/division2/gear/x.png", Score: 0.4},
			}},
		},
	}
}

func TestSaveAndLatest(t *testing.T) {
	dir := t.TempDir()
	s, err := NewStore(dir)
	if err != nil {
		t.Fatal(err)
	}
	s.now = fixedClock(time.Date(2026, 12, 18, 21, 0, 0, 0, time.UTC))

	if _, err := s.Save(sampleResult("ny")); err != nil {
		t.Fatal(err)
	}
	daily, err := s.Save(sampleResult("dc"))
	if err != nil {
		t.Fatal(err)
	}
	// Both maps accumulate in the same day's file.
	if len(daily.Maps) != 2 {
		t.Fatalf("want 2 maps, got %d", len(daily.Maps))
	}
	if daily.Date != "2026-12-18" {
		t.Fatalf("date = %q", daily.Date)
	}
	ny := daily.Maps["ny"]
	if ny.Name != "New York" {
		t.Fatalf("display name = %q", ny.Name)
	}
	// Keyed by the human-readable location name, with the marker preserved.
	got, ok := ny.Locations["Civic Center"]
	if !ok {
		t.Fatalf("expected location keyed by name; got keys %v", keys(ny.Locations))
	}
	if got.Marker != "A" || got.Loot != "Striker's Battlegear" || got.Asset != "/assets/division2/gearsets/striker.png" {
		t.Fatalf("distilled loot wrong: %+v", got)
	}
	// An unnamed location falls back to its marker as the key.
	if _, ok := ny.Locations["1"]; !ok {
		t.Fatalf("expected marker-key fallback; got keys %v", keys(ny.Locations))
	}

	latest, err := s.Latest()
	if err != nil {
		t.Fatal(err)
	}
	if len(latest.Maps) != 2 || latest.Maps["dc"].Name != "Washington, D.C." {
		t.Fatalf("latest wrong: %+v", latest)
	}
}

func TestLatestPicksNewestDate(t *testing.T) {
	dir := t.TempDir()
	s, _ := NewStore(dir)

	s.now = fixedClock(time.Date(2026, 12, 17, 10, 0, 0, 0, time.UTC))
	s.Save(sampleResult("ny"))
	s.now = fixedClock(time.Date(2026, 12, 18, 10, 0, 0, 0, time.UTC))
	s.Save(sampleResult("dc"))

	latest, err := s.Latest()
	if err != nil {
		t.Fatal(err)
	}
	if latest.Date != "2026-12-18" {
		t.Fatalf("latest date = %q, want 2026-12-18", latest.Date)
	}
	if _, ok := latest.Maps["dc"]; !ok {
		t.Fatalf("expected dc in newest day, got %+v", latest.Maps)
	}
}

func TestLatestEmpty(t *testing.T) {
	s, _ := NewStore(t.TempDir())
	latest, err := s.Latest()
	if err != nil {
		t.Fatal(err)
	}
	if len(latest.Maps) != 0 {
		t.Fatalf("expected empty, got %+v", latest.Maps)
	}
}

func TestUnconfirmedMatchesStaySuggestions(t *testing.T) {
	for _, status := range []string{"unknown", "ambiguous", "review"} {
		t.Run(status, func(t *testing.T) {
			store, err := NewStore(t.TempDir())
			if err != nil {
				t.Fatal(err)
			}
			res := sampleResult("ny")
			row := res.Results["A"]
			row.Status, row.Warnings, row.Margin = status, []string{"Check in game"}, 0.02
			res.Results["A"] = row
			if _, err := store.Save(res); err != nil {
				t.Fatal(err)
			}
			daily, err := store.Latest()
			if err != nil {
				t.Fatal(err)
			}
			got := daily.Maps["ny"].Locations["Civic Center"]
			if got.Loot != "" || got.ItemID != "" || got.Asset != "" || got.Group != "" ||
				got.Suggestion == nil || got.Suggestion.ItemID != "striker" ||
				got.Margin != 0.02 || len(got.Warnings) != 1 || got.Status != status {
				t.Fatalf("unconfirmed suggestion did not round-trip: %+v", got)
			}
		})
	}
}

func TestRotationBoundary(t *testing.T) {
	store, err := NewStore(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	reset := time.Date(2026, 12, 19, 8, 0, 0, 0, time.UTC)
	store.now = fixedClock(reset.Add(-time.Second))
	prev, err := store.Save(sampleResult("dc"))
	if err != nil {
		t.Fatal(err)
	}
	if prev.Date != "2026-12-18" || !prev.Maps["dc"].ScannedAt.Equal(reset.Add(-time.Second)) {
		t.Fatalf("wrong pre-reset rotation or scan time: %+v", prev)
	}
	store.now = fixedClock(reset)
	today, err := store.Save(sampleResult("ny"))
	if err != nil {
		t.Fatal(err)
	}
	if today.Date != "2026-12-19" || len(today.Maps) != 1 || today.Maps["ny"].Map != "ny" {
		t.Fatalf("mixed rotations at reset: %+v", today)
	}
}
