// Package config turns the parsed .env into a typed, read-only view of the
// application settings. Every getter keeps a sensible default, so a missing
// key leaves the server runnable.
package config

import (
	"fmt"
	"net"
	"os"
	"strconv"
	"strings"

	envparser "github.com/alexanderthegreat96/envparser/v3"
)

// Config is a typed accessor over an envparser.EnvData.
type Config struct {
	env *envparser.EnvData
}

// Load locates and parses .env.
//
// Three attempts, in order:
//
//  1. envparser's project-root discovery (walks up for go.mod/.git/.project-root).
//     The development case.
//  2. .env beside the working directory — a plain binary with no root markers.
//  3. No file at all — the container case: the image may carry no .env and
//     docker-compose supplies every key through the process environment.
//
// The third case returns an empty parser and no error: configuration simply
// arrives through the environment instead of a file.
func Load() (*Config, error) {
	if env, err := envparser.New(
		envparser.WithFilename(".env"),
		envparser.WithRootPath(true),
	); err == nil {
		return &Config{env: env}, nil
	}
	if _, statErr := os.Stat(".env"); statErr == nil {
		if env, err := envparser.New(
			envparser.WithFilename(".env"),
			envparser.WithRootPath(false),
		); err == nil {
			return &Config{env: env}, nil
		}
	}
	return &Config{env: &envparser.EnvData{EnvContents: map[string]any{}}}, nil
}

// HasFile reports whether any settings came from a file (vs. the environment).
func (c *Config) HasFile() bool {
	return c.env != nil && len(c.env.EnvContents) > 0
}

// resolve returns the raw string for a key, checking the process environment
// first (so docker-compose `environment:`/`env_file:` overrides win), then the
// parsed .env file. Matches compose's own rule that environment beats env_file.
func (c *Config) resolve(key string) (string, bool) {
	if raw, ok := os.LookupEnv(key); ok {
		if v := strings.TrimSpace(raw); v != "" {
			return v, true
		}
	}
	if c.env == nil || c.env.EnvContents == nil {
		return "", false
	}
	raw, ok := c.env.EnvContents[key]
	if !ok || raw == nil {
		return "", false
	}
	v := strings.TrimSpace(fmt.Sprintf("%v", raw))
	if v == "" || v == "<nil>" {
		return "", false
	}
	return v, true
}

func (c *Config) str(key, def string) string {
	if v, ok := c.resolve(key); ok {
		return v
	}
	return def
}

func (c *Config) intVal(key string, def int) int {
	if v, ok := c.resolve(key); ok {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return def
}

// -- typed getters -----------------------------------------------------------

// ListenAddr is the host:port the API binds to.
func (c *Config) ListenAddr() string {
	return net.JoinHostPort(c.str("DIV2_HOST", "0.0.0.0"), strconv.Itoa(c.intVal("DIV2_PORT", 8080)))
}

// SidecarAddr is the stack-internal address of the Python scan sidecar. It is
// not a user-facing setting: it defaults to the compose service name and is
// only overridden (via the environment) for running the two apart in dev.
func (c *Config) SidecarAddr() string {
	return c.str("DIV2_SIDECAR_ADDR", "sidecar:8820")
}

func (c *Config) Username() string { return c.str("DIV2_USERNAME", "admin") }

// Password is the login (master) password. If DIV2_SECRET_KEY is set, the
// value in the .env is treated as an ENC(...) payload and decrypted.
func (c *Config) Password() string {
	pw := c.str("DIV2_PASSWORD", "changeme")
	if key := c.str("DIV2_SECRET_KEY", ""); key != "" {
		if v, err := c.env.GetEncryptedValue("DIV2_PASSWORD", "string", pw, key); err == nil {
			if s, ok := v.(string); ok && s != "" {
				pw = s
			}
		}
	}
	return pw
}

func (c *Config) DataDir() string   { return c.str("DIV2_DATA_DIR", "data") }
func (c *Config) AssetsDir() string { return c.str("DIV2_ASSETS_DIR", "sidecar/assets") }
