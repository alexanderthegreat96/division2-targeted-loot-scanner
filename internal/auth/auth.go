package auth

import (
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"errors"
	"sync"
	"time"
)

const sessionTTL = 24 * time.Hour

type Session struct {
	token     string
	expiresAt time.Time
}

type Store struct {
	mu       sync.Mutex
	sessions map[string]Session
	username string
	password string // bcrypt hash or plaintext for now — swap later
}

func NewStore(username, password string) *Store {
	return &Store{
		sessions: make(map[string]Session),
		username: username,
		password: password,
	}
}

func (s *Store) Login(username, password string) (string, error) {
	if subtle.ConstantTimeCompare([]byte(username), []byte(s.username)) == 0 ||
		subtle.ConstantTimeCompare([]byte(password), []byte(s.password)) == 0 {
		return "", errors.New("invalid credentials")
	}
	token := randomHex(32)
	s.mu.Lock()
	s.sessions[token] = Session{token: token, expiresAt: time.Now().Add(sessionTTL)}
	s.mu.Unlock()
	return token, nil
}

func (s *Store) Validate(token string) bool {
	s.mu.Lock()
	sess, ok := s.sessions[token]
	s.mu.Unlock()
	if !ok {
		return false
	}
	if time.Now().After(sess.expiresAt) {
		s.mu.Lock()
		delete(s.sessions, token)
		s.mu.Unlock()
		return false
	}
	return true
}

func (s *Store) Logout(token string) {
	s.mu.Lock()
	delete(s.sessions, token)
	s.mu.Unlock()
}

func randomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}
