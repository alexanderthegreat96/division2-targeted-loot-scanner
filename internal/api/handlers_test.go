package api

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"div2-targeted-loot/internal/loot"
	"div2-targeted-loot/internal/scanner"
)

func TestScanModes(t *testing.T) {
	sidecar := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/scan/auto" {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		_, _ = w.Write([]byte(`{"map":"dc","results":{"32":{"location":"Lincoln Memorial","status":"candidate","top":[{"item_id":"emberengine","name":"Ember Engine"}]}}}`))
	}))
	defer sidecar.Close()
	client := scanner.NewClient(strings.TrimPrefix(sidecar.URL, "http://"))
	for _, tc := range []struct {
		mode, status string
		saved        bool
	}{
		{"", "candidate", true},
		{"save", "candidate", true},
		{"test", "candidate", false},
		{"legacy", "ambiguous", false},
		{"invalid", "", false},
	} {
		t.Run(tc.mode, func(t *testing.T) {
			store, err := loot.NewStore(t.TempDir())
			if err != nil {
				t.Fatal(err)
			}
			h := NewHandler(nil, client, store)
			rr := httptest.NewRecorder()
			h.scan(rr, httptest.NewRequest(http.MethodPost, "/api/scan?mode="+tc.mode, strings.NewReader("screenshot")))
			daily, err := store.Latest()
			if err != nil {
				t.Fatal(err)
			}
			if (len(daily.Maps) > 0) != tc.saved {
				t.Fatalf("unexpected daily state: %+v", daily)
			}
			if tc.status == "" {
				if rr.Code != 400 {
					t.Fatalf("invalid mode returned %d", rr.Code)
				}
				return
			}
			var result scanner.ScanResult
			if err := json.Unmarshal(rr.Body.Bytes(), &result); err != nil {
				t.Fatal(err)
			}
			row := result.Results["32"]
			if rr.Code != 200 || result.Saved != tc.saved || row.Status != tc.status ||
				(tc.mode == "legacy" && len(row.Warnings) == 0) {
				t.Fatalf("unexpected result: %s", rr.Body.String())
			}
		})
	}
}
