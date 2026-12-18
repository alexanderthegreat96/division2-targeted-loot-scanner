package main

import (
	"log"
	"net/http"

	"div2-targeted-loot/internal/api"
	"div2-targeted-loot/internal/auth"
	"div2-targeted-loot/internal/config"
	"div2-targeted-loot/internal/loot"
	"div2-targeted-loot/internal/scanner"
	"div2-targeted-loot/web"
)

// version is injected at build time via -ldflags "-X main.version=...".
var version = "dev"

func main() {
	cfg, err := config.Load()
	if err != nil {
		log.Fatal(err)
	}

	authStore := auth.NewStore(cfg.Username(), cfg.Password())
	scanClient := scanner.NewClient(cfg.SidecarAddr())
	lootStore, err := loot.NewStore(cfg.DataDir())
	if err != nil {
		log.Fatal(err)
	}
	handler := api.NewHandler(authStore, scanClient, lootStore)

	mux := http.NewServeMux()
	mux.Handle("/api/", handler.Routes())
	// Loot icon images referenced by scan results (asset URLs like
	// /assets/division2/<group>/<icon>.png) are served from the vendored
	// asset library so the URLs resolve without hitting the sidecar.
	mux.Handle("/assets/", http.StripPrefix("/assets/", http.FileServer(http.Dir(cfg.AssetsDir()))))
	mux.Handle("GET /loot-preview", web.Page("loot-preview.html"))
	mux.Handle("/", web.Handler())

	source := "environment"
	if cfg.HasFile() {
		source = ".env + environment"
	}
	log.Printf("div2-targeted-loot %s listening on %s (sidecar %s, data %s, config: %s)",
		version, cfg.ListenAddr(), cfg.SidecarAddr(), cfg.DataDir(), source)
	if err := http.ListenAndServe(cfg.ListenAddr(), mux); err != nil {
		log.Fatal(err)
	}
}
