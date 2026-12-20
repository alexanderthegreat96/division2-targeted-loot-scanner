package api

import (
	"encoding/json"
	"io"
	"log"
	"net/http"

	"div2-targeted-loot/internal/auth"
	"div2-targeted-loot/internal/loot"
	"div2-targeted-loot/internal/scanner"
)

const maxUploadBytes = 24 * 1024 * 1024 // Match the image decoder.

type Handler struct {
	auth    *auth.Store
	scanner *scanner.Client
	loot    *loot.Store
}

func NewHandler(a *auth.Store, sc *scanner.Client, lt *loot.Store) *Handler {
	return &Handler{auth: a, scanner: sc, loot: lt}
}

func (h *Handler) Routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("POST /api/login", h.login)
	mux.HandleFunc("POST /api/logout", h.logout)
	mux.HandleFunc("POST /api/scan", h.requireAuth(h.scan))
	mux.HandleFunc("GET /api/loot", h.requireAuth(h.lootLatest))
	mux.HandleFunc("GET /api/health", h.health)
	return mux
}

// --- auth ---

func (h *Handler) login(w http.ResponseWriter, r *http.Request) {
	var body struct {
		Username string `json:"username"`
		Password string `json:"password"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		jsonError(w, "invalid request", http.StatusBadRequest)
		return
	}
	token, err := h.auth.Login(body.Username, body.Password)
	if err != nil {
		jsonError(w, "invalid credentials", http.StatusUnauthorized)
		return
	}
	http.SetCookie(w, &http.Cookie{
		Name:     "session",
		Value:    token,
		Path:     "/",
		HttpOnly: true,
		SameSite: http.SameSiteStrictMode,
		MaxAge:   86400,
	})
	jsonOK(w, map[string]string{"status": "ok"})
}

func (h *Handler) logout(w http.ResponseWriter, r *http.Request) {
	c, err := r.Cookie("session")
	if err == nil {
		h.auth.Logout(c.Value)
	}
	http.SetCookie(w, &http.Cookie{Name: "session", MaxAge: -1, Path: "/"})
	jsonOK(w, map[string]string{"status": "ok"})
}

// --- scan ---

func (h *Handler) scan(w http.ResponseWriter, r *http.Request) {
	mode := r.URL.Query().Get("mode")
	if mode != "" && mode != "save" && mode != "test" && mode != "legacy" {
		jsonError(w, "unknown scan mode", http.StatusBadRequest)
		return
	}
	city := r.URL.Query().Get("map")
	if city == "" {
		city = "auto"
	}

	r.Body = http.MaxBytesReader(w, r.Body, maxUploadBytes)
	data, err := io.ReadAll(r.Body)
	if err != nil {
		jsonError(w, "upload too large (max 24 MiB)", http.StatusRequestEntityTooLarge)
		return
	}
	if len(data) == 0 {
		jsonError(w, "no image data", http.StatusBadRequest)
		return
	}

	result, err := h.scanner.Scan(city, data)
	if err != nil {
		jsonError(w, err.Error(), http.StatusUnprocessableEntity)
		return
	}

	// Old screenshots cannot disambiguate the shared E glyph. Only apply
	// this guard when explicitly requested, never infer age from a filename.
	if mode == "legacy" {
		for marker, row := range result.Results {
			if len(row.Top) == 0 || row.Top[0].ItemID != "emberengine" {
				continue
			}
			if row.Status == "candidate" {
				row.Status = "ambiguous"
			}
			row.Warnings = append(row.Warnings, "Before the December 17 update, Ember Engine and Field General shared this icon.")
			result.Results[marker] = row
		}
	}
	if mode == "" || mode == "save" {
		if _, err := h.loot.Save(result); err != nil {
			log.Printf("loot save failed for map %s: %v", result.Map, err)
		} else {
			result.Saved = true
		}
	}

	jsonOK(w, result)
}

// --- loot ---

// lootLatest returns the newest day's stored loot. With ?map=<id> it returns
// just that area (404 if it has not been scanned that day).
func (h *Handler) lootLatest(w http.ResponseWriter, r *http.Request) {
	daily, err := h.loot.Latest()
	if err != nil {
		jsonError(w, "could not read loot", http.StatusInternalServerError)
		return
	}
	if m := r.URL.Query().Get("map"); m != "" {
		area, ok := daily.Maps[m]
		if !ok {
			jsonError(w, "no loot for that map yet", http.StatusNotFound)
			return
		}
		jsonOK(w, area)
		return
	}
	jsonOK(w, daily)
}

// --- health ---

func (h *Handler) health(w http.ResponseWriter, r *http.Request) {
	up := h.scanner.Health()
	status := http.StatusOK
	if !up {
		status = http.StatusServiceUnavailable
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]bool{"sidecar": up})
}

// --- middleware ---

func (h *Handler) requireAuth(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		c, err := r.Cookie("session")
		if err != nil || !h.auth.Validate(c.Value) {
			jsonError(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		next(w, r)
	}
}

// --- helpers ---

func jsonOK(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	_ = json.NewEncoder(w).Encode(v)
}

func jsonError(w http.ResponseWriter, msg string, code int) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(map[string]string{"error": msg})
}
