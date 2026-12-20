package scanner

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

// ScanResult mirrors the JSON returned by the Python sidecar's /scan endpoint.
type ScanResult struct {
	Saved      bool                      `json:"saved"` // Set by the Go API after a successful write.
	Map        string                    `json:"map"`
	ImageHash  string                    `json:"imageHash"`
	Results    map[string]LocationResult `json:"results"`
	Dimensions []int                     `json:"dimensions"`
	Matrix     [][]float64               `json:"matrix"`
	ElapsedMs  int                       `json:"elapsedMs"`
}

type LocationResult struct {
	Location string      `json:"location"` // human-readable place name
	Status   string      `json:"status"`
	Score    float64     `json:"score"`
	Margin   float64     `json:"margin"`
	Top      []IconMatch `json:"top"`
	Warnings []string    `json:"warnings,omitempty"`
}

type IconMatch struct {
	ItemID string  `json:"item_id"`
	Name   string  `json:"name"`
	Group  string  `json:"group"`
	Asset  string  `json:"asset"`
	Score  float64 `json:"score"`
}

type Client struct {
	base string
	http *http.Client
}

func NewClient(sidecarAddr string) *Client {
	return &Client{
		base: "http://" + sidecarAddr,
		http: &http.Client{Timeout: 60 * time.Second},
	}
}

// Scan sends image bytes to the sidecar and returns the parsed result.
// Pass city="auto" to let the sidecar detect the map automatically.
func (c *Client) Scan(city string, imageData []byte) (*ScanResult, error) {
	url := fmt.Sprintf("%s/scan/%s", c.base, city)
	req, err := http.NewRequest(http.MethodPost, url, bytes.NewReader(imageData))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/octet-stream")

	resp, err := c.http.Do(req)
	if err != nil {
		return nil, fmt.Errorf("sidecar unreachable: %w", err)
	}
	defer resp.Body.Close()

	body, _ := io.ReadAll(resp.Body)
	if resp.StatusCode != http.StatusOK {
		var e struct {
			Error string `json:"error"`
		}
		_ = json.Unmarshal(body, &e)
		if e.Error != "" {
			return nil, fmt.Errorf("%s", e.Error)
		}
		return nil, fmt.Errorf("sidecar returned %d", resp.StatusCode)
	}

	var result ScanResult
	if err := json.Unmarshal(body, &result); err != nil {
		return nil, fmt.Errorf("bad sidecar response: %w", err)
	}
	return &result, nil
}

// Health returns true if the sidecar is up.
func (c *Client) Health() bool {
	resp, err := c.http.Get(c.base + "/health")
	if err != nil {
		return false
	}
	resp.Body.Close()
	return resp.StatusCode == http.StatusOK
}
