# YouTube Intelligence Pipeline

> **Semantic search for your YouTube watch history.**

Turn 100 hours of videos into a searchable knowledge base. A self-hosted RAG pipeline for YouTube content — it's like Readwise, but for videos. Stop re-watching to find that one tip.

A multi-tenant pipeline that automatically extracts transcripts from YouTube videos, generates AI summaries, and stores everything in a searchable vector database. Perfect for researchers, developers, and lifelong learners who consume educational YouTube content.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/docker-ready-blue.svg)](https://www.docker.com/)

---

## The Problem

You watch technical YouTube videos. Lots of them. But:

- 📝 You can't remember that one tip from a video 3 weeks ago
- 🔍 YouTube search only finds videos, not *what's in them*
- ⏰ Re-watching a 45-minute video to find one insight wastes time
- 📚 Your "Watch Later" playlist is a graveyard of good intentions

## The Solution

YouTube Intelligence Pipeline watches videos *for you*:

```
Subscribe to channels → Auto-fetch new videos → Extract transcripts
     → AI summarization → Searchable vector database → Obsidian notes
```

**Ask questions like:**
- "What did IndyDevDan say about Claude Code hooks?"
- "Which videos mentioned LangChain vs LlamaIndex?"
- "Show me all videos about RAG architecture"

---

## Features

| Feature | Description |
|---------|-------------|
| 🎯 **Channel Subscriptions** | Subscribe to YouTube channels via RSS (no API quota used) |
| 📝 **Transcript Extraction** | Automatic caption extraction with fallback chain |
| 🤖 **AI Summaries** | Claude-powered summaries with key takeaways & entities |
| 🔍 **Semantic Search** | Find videos by concept, not just keywords |
| 📓 **Obsidian Integration** | Auto-generate markdown notes for your vault |
| 👥 **Multi-Tenant** | Host for yourself, your team, or multiple clients |
| 🔒 **Self-Hosted** | Your data stays on your machine |
| 🐳 **Docker Ready** | One command to deploy |

---

## Quick Start

### Simplified Setup (Recommended)

```bash
cp .env.example .env
bash scripts/bootstrap.sh --interactive
make dev
```

### Option 1: Docker (Recommended)

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/youtube-intelligence.git
cd youtube-intelligence

# Configure environment
cp .env.example .env
# Edit .env with your keys and paths

# Start the stack
docker-compose up -d

# Check it's running
curl http://localhost:8000/health
```

### Option 2: Local Development

```bash
# Clone and setup
git clone https://github.com/YOUR_USERNAME/youtube-intelligence.git
cd youtube-intelligence
cp .env.example .env
# Edit .env with your keys and paths
make dev

# Open the docs
open http://localhost:8000/docs
```

---

## First-Time Setup (New Users)

### 1) Choose Your Local Paths

Defaults are safe for local use, but you can override them:

- `DATA_ROOT`: where tenant data lives (defaults to `./data`)
- `VAULT_ROOT`: where Obsidian notes are written (defaults to `./vault`)

Example:

```bash
export DATA_ROOT="$HOME/youtube-intel-data"
export VAULT_ROOT="$HOME/vaults/youtube-intelligence"
```

Tip: Put these in `.env` instead of exporting each time.

### 2) Configure API Access

Set your API key(s) and Anthropic key:

```bash
export YOUTUBE_API_KEYS="your-api-key"
export ANTHROPIC_API_KEY="sk-ant-..."
```

Tip: Set `YOUTUBE_API_KEYS` and `ANTHROPIC_API_KEY` in `.env` for local development.

### 3) Create a Tenant

Tenants isolate data and configuration:

```bash
curl -X POST http://localhost:8000/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"tenant_id": "my-workspace"}'
```

### 4) Add 1–2 Channels (Lightweight Defaults)

Use a small, focused set of channels to start:

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-workspace/channels \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "name": "PBS Space Time",
    "url": "https://www.youtube.com/@pbsspacetime",
    "priority": 8
  }'
```

### 5) Run the Pipeline

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-workspace/pipeline/run \
  -H "X-API-Key: your-api-key"
```

### Makefile Shortcuts

```bash
make tenant
make channel
make run
```

---

## Where To Put Your Configs

- **Per-tenant settings**: `DATA_ROOT/tenants/<tenant_id>/config/settings.yaml`
- **Per-tenant prompt overrides**: `DATA_ROOT/tenants/<tenant_id>/config/prompts.yaml`
- **OAuth credentials**: `DATA_ROOT/tenants/<tenant_id>/credentials/`

If you want different local naming conventions:

- Use a custom `tenant_id` for each workspace (e.g., `research-lab`, `personal`).
- Set `DATA_ROOT` and `VAULT_ROOT` to match your folder structure.
- Keep channel lists small and specific for faster, cheaper runs.

---

## Troubleshooting

### API doesn't start (port in use)
```bash
export API_PORT=8002
make dev
```

### `401 Invalid API key`
- Ensure `YOUTUBE_API_KEYS` is set (in `.env` or your shell).
- Use the same key in the `X-API-Key` header.

### `ANTHROPIC_API_KEY` missing
- Set it in `.env` or your shell.
- The pipeline will fail on summarization without it.

### Docker container exits immediately
- Check logs: `docker logs youtube-intelligence-api`
- Ensure `.env` includes required keys.

### Obsidian notes not written
- Set `VAULT_ROOT` to your preferred folder (default is `./vault`).
- Ensure the path is writable.

---

## Usage

### 1. Create a Tenant

```bash
curl -X POST http://localhost:8000/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"tenant_id": "my-workspace"}'
```

### 2. Subscribe to Channels

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-workspace/channels \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "name": "IndyDevDan",
    "url": "https://www.youtube.com/@indydevdan",
    "priority": 10
  }'
```

### 3. Run the Pipeline

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-workspace/pipeline/run \
  -H "X-API-Key: your-api-key"
```

### 4. Search Your Knowledge Base

```bash
curl "http://localhost:8000/api/v1/tenants/my-workspace/search?query=Claude+Code+hooks" \
  -H "X-API-Key: your-api-key"
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     YOUR INFRASTRUCTURE                      │
│                                                             │
│   ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    │
│   │   FastAPI   │    │   yt-dlp    │    │  ChromaDB   │    │
│   │   REST API  │───▶│ Transcripts │───▶│  Vectors    │    │
│   └─────────────┘    └─────────────┘    └─────────────┘    │
│          │                                     │            │
│          ▼                                     ▼            │
│   ┌─────────────┐                      ┌─────────────┐     │
│   │   SQLite    │                      │  Obsidian   │     │
│   │  Registry   │                      │   Vault     │     │
│   └─────────────┘                      └─────────────┘     │
│                                                             │
└─────────────────────────────────────────────────────────────┘
                            │
                    External APIs
                            │
            ┌───────────────┼───────────────┐
            ▼               ▼               ▼
      ┌──────────┐   ┌──────────┐   ┌──────────┐
      │ YouTube  │   │ Anthropic│   │  Gmail   │
      │   RSS    │   │  Claude  │   │ (digest) │
      └──────────┘   └──────────┘   └──────────┘
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/tenants` | Create tenant |
| `GET` | `/api/v1/tenants/{id}` | Get tenant info |
| `POST` | `/api/v1/tenants/{id}/channels` | Add channel subscription |
| `GET` | `/api/v1/tenants/{id}/channels` | List channels |
| `POST` | `/api/v1/tenants/{id}/credentials` | Upload YouTube API creds |
| `POST` | `/api/v1/tenants/{id}/pipeline/run` | Run pipeline |
| `GET` | `/api/v1/tenants/{id}/videos` | List processed videos |
| `GET` | `/api/v1/tenants/{id}/search` | Semantic search |
| `PUT` | `/api/v1/tenants/{id}/prompts` | Customize AI prompts |

Full API documentation available at `/docs` when running.

---

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATA_ROOT` | Base directory for tenant data | `/data` |
| `ANTHROPIC_API_KEY` | Claude API key for summaries | Required |
| `YOUTUBE_API_KEYS` | API authentication keys (comma-separated) | Required |
| `EMAIL_BACKEND` | Optional email sender (`module:function`) | Unset |
| `EMAIL_RECIPIENT` | Digest recipient email | Unset |
| `EXPOSE_CREDENTIAL_PATHS` | Include credential file paths in API responses | `false` |
| `CORS_ALLOW_ORIGINS` | Comma-separated allowed origins for the API | `http://localhost,http://localhost:8000,http://localhost:3000` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |

Email sending is optional. Configure `EMAIL_BACKEND` with a callable path like
`my_package.mailer:send_email` that accepts `subject`, `html`, and `use_html=True`.

### Custom Prompts

Customize how videos are summarized:

```bash
curl -X PUT http://localhost:8000/api/v1/tenants/my-workspace/prompts \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "summary_prompt": "Summarize this video in 5 bullet points for a senior developer.",
    "fact_extraction_prompt": "Extract only: tools mentioned, GitHub repos, and paper citations."
  }'
```

---

## Costs

| Component | Cost |
|-----------|------|
| Self-hosting | **$0** |
| YouTube RSS | **$0** (no API quota) |
| Claude API | **~$0.03/video** |
| Storage | **$0** (local SQLite + ChromaDB) |

**Example**: Processing 100 videos/month costs approximately **$3** in Claude API fees.

---

## Roadmap

- [x] Multi-tenant isolation
- [x] REST API with authentication
- [x] Docker deployment
- [x] Custom prompt templates
- [x] Obsidian vault integration
- [ ] Slack/Discord notifications
- [ ] Scheduled pipeline runs (cron)
- [ ] Web UI dashboard
- [ ] Podcast support (audio-only)
- [ ] Playlist bulk import

---

## Documentation

- **[API Reference](docs/API_REFERENCE.md)** - Complete REST API documentation
- **[Architecture](docs/ARCHITECTURE.md)** - System design and ADRs
- **[Development Guide](docs/DEVELOPMENT.md)** - Contributing and local setup
- **[Testing Guide](TESTING_GUIDE.md)** - How to test all features

Interactive API docs available at `/docs` when running.

---

## Contributing

Contributions welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

```bash
# Setup development environment
git clone https://github.com/YOUR_USERNAME/youtube-intelligence.git
cd youtube-intelligence
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# Run tests
pytest

# Run linting
ruff check .
```

---

## License

MIT License - see [LICENSE](LICENSE) for details.

---

## Acknowledgments

Built with:
- [FastAPI](https://fastapi.tiangolo.com/) - Modern Python web framework
- [ChromaDB](https://www.trychroma.com/) - Vector database
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - YouTube downloader
- [Claude](https://anthropic.com/) - AI summarization

---

<p align="center">
  <b>Stop re-watching videos. Start searching your knowledge.</b>
  <br><br>
  <a href="http://localhost:8000/docs">View API Docs</a> •
  <a href="#quick-start">Get Started</a> •
  <a href="https://github.com/YOUR_USERNAME/youtube-intelligence/issues">Report Bug</a>
</p>
