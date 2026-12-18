# Makefile for div2-targeted-loot (Go API + Python scan sidecar)

GO              ?= go
BIN_DIR         ?= bin
API_BIN         ?= $(BIN_DIR)/div2-api
CONTAINER_NAME  ?= div2-api
COMPOSE_PROJECT ?= div2-targeted-loot
DOCKER_COMMAND  ?= /bin/sh
# The Python interpreter with the scanner deps (local dev, outside Docker).
PY              ?= D:/development/div2-targeted-loot-scanner-py/global-target-loot/V18/.venv/Scripts/python.exe
VERSION         ?= $(shell git describe --tags --always --dirty 2>/dev/null || echo dev)
LDFLAGS         := -s -w -X main.version=$(VERSION)

.PHONY: help build run tidy fmt vet test test-cover check clean \
        docker-build up down restart logs logs-api logs-sidecar ps console \
        docker-scope docker-clean docker-purge sidecar-run

help:
	@echo "div2-targeted-loot - Available Commands"
	@echo "======================================="
	@echo "  make build           - Build the api binary into $(BIN_DIR)/"
	@echo "  make run             - Run the API from source (needs a local sidecar)"
	@echo "  make sidecar-run     - Run the Python scan sidecar on 127.0.0.1:8820"
	@echo ""
	@echo "  make fmt             - gofmt every package"
	@echo "  make vet             - go vet every package"
	@echo "  make test            - Run the test suite"
	@echo "  make test-cover      - Run tests and write coverage.html"
	@echo "  make check           - fmt + vet + test"
	@echo "  make tidy            - go mod tidy"
	@echo "  make clean           - Remove build output"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-build    - Build both images"
	@echo "  make up              - Start the stack in the background"
	@echo "  make down            - Stop and remove containers (keeps images/volumes)"
	@echo "  make restart         - Restart the stack"
	@echo "  make docker-scope    - List what belongs to this project (safe, read-only)"
	@echo "  make docker-clean    - down + remove images this project built"
	@echo "  make docker-purge    - docker-clean + the loot-data volume (destructive)"
	@echo "  make logs            - Follow both service logs"
	@echo "  make ps              - Show container status"
	@echo "  make console         - Shell into the api container"

## -------- local (no containers) --------

build:
	@mkdir -p $(BIN_DIR)
	$(GO) build -trimpath -ldflags="$(LDFLAGS)" -o $(API_BIN) ./cmd/server
	@echo "Built $(API_BIN) (version $(VERSION))"

run:
	DIV2_SIDECAR_ADDR=127.0.0.1:8820 $(GO) run ./cmd/server

sidecar-run:
	"$(PY)" sidecar/server.py --host 127.0.0.1 --port 8820

tidy:
	$(GO) mod tidy

fmt:
	$(GO) fmt ./...

vet:
	$(GO) vet ./...

test:
	$(GO) test ./...

test-cover:
	$(GO) test -coverprofile=coverage.out ./...
	$(GO) tool cover -html=coverage.out -o coverage.html
	@echo "Coverage report written to coverage.html"

check: fmt vet test

clean:
	@rm -rf $(BIN_DIR) coverage.out coverage.html
	@echo "Build output removed"

## -------- docker --------

docker-build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

restart:
	docker compose restart

# Read-only: shows exactly what this compose project owns before any teardown.
docker-scope:
	@echo "== containers =="
	@docker ps -a --filter label=com.docker.compose.project=$(COMPOSE_PROJECT) \
		--format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
	@echo ""
	@echo "== images =="
	@docker compose images
	@echo ""
	@echo "== volumes =="
	@docker volume ls --filter label=com.docker.compose.project=$(COMPOSE_PROJECT)

# As down, plus the images this project built. Use after a Dockerfile change.
docker-clean:
	docker compose down --rmi local --remove-orphans

# As docker-clean, plus the loot-data volume. This DELETES stored daily loot.
docker-purge:
	docker compose down --rmi local --remove-orphans --volumes

logs:
	docker compose logs -f --tail=100

logs-api:
	docker compose logs -f --tail=100 api

logs-sidecar:
	docker compose logs -f --tail=100 sidecar

ps:
	docker compose ps

console:
	docker exec -it $(CONTAINER_NAME) $(DOCKER_COMMAND)

.DEFAULT_GOAL := help
