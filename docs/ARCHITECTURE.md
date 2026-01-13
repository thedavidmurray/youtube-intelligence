# Architecture

System architecture and design decisions for YouTube Intelligence Pipeline.

---

## Table of Contents

- [High-Level Overview](#high-level-overview)
- [Component Architecture](#component-architecture)
- [Data Flow](#data-flow)
- [Multi-Tenancy](#multi-tenancy)
- [Storage Architecture](#storage-architecture)
- [API Architecture](#api-architecture)
- [Security Model](#security-model)
- [Design Decisions](#design-decisions)

---

## High-Level Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         YOUTUBE INTELLIGENCE PIPELINE                        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐ │
│   │   FastAPI   │    │  Pipeline   │    │   Storage   │    │   Output    │ │
│   │   REST API  │───▶│   Engine    │───▶│   Layer     │───▶│   Writers   │ │
│   └─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘ │
│         │                  │                  │                  │         │
│         │            ┌─────┴─────┐      ┌─────┴─────┐      ┌─────┴─────┐   │
│         │            │           │      │           │      │           │   │
│         ▼            ▼           ▼      ▼           ▼      ▼           ▼   │
│   ┌──────────┐  ┌────────┐ ┌────────┐ ┌──────┐ ┌───────┐ ┌────────┐ ┌────┐│
│   │ Tenants  │  │Fetchers│ │ Stages │ │SQLite│ │ChromaDB│ │Obsidian│ │Email││
│   └──────────┘  └────────┘ └────────┘ └──────┘ └───────┘ └────────┘ └────┘│
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Component Architecture

### Core Modules

```
src/youtube_intelligence/
├── api/                    # REST API Layer
│   ├── main.py            # FastAPI application
│   ├── auth.py            # API key authentication
│   ├── schemas.py         # Pydantic models
│   └── routes/            # Endpoint handlers
│       ├── tenants.py     # Tenant CRUD
│       ├── pipeline.py    # Pipeline operations
│       ├── videos.py      # Video queries
│       └── credentials.py # Credential management
│
├── fetchers/              # Video Discovery
│   ├── base.py           # Abstract base fetcher
│   ├── channel.py        # RSS feed fetcher
│   ├── likes.py          # YouTube API likes fetcher
│   └── unified.py        # Unified fetcher interface
│
├── stages/               # Processing Pipeline
│   ├── transcript.py     # Transcript extraction (yt-dlp)
│   ├── chunk.py          # Text chunking
│   ├── summarize.py      # AI summarization (Claude)
│   └── entities.py       # Entity extraction
│
├── storage/              # Persistence Layer
│   ├── chromadb.py       # Vector database
│   └── obsidian.py       # Markdown notes
│
├── config.py             # Configuration management
├── models.py             # Domain models
├── pipeline.py           # Orchestration
├── registry.py           # Video registry (SQLite)
├── tenant.py             # Multi-tenancy
├── credentials.py        # Credential handling
└── prompts.py            # Prompt templates
```

### Module Dependencies

```
                    ┌──────────┐
                    │   API    │
                    └────┬─────┘
                         │
         ┌───────────────┼───────────────┐
         │               │               │
         ▼               ▼               ▼
    ┌────────┐     ┌──────────┐    ┌──────────┐
    │ Tenant │     │ Pipeline │    │ Registry │
    └────┬───┘     └────┬─────┘    └────┬─────┘
         │              │               │
         │         ┌────┴────┐          │
         │         │         │          │
         ▼         ▼         ▼          ▼
    ┌────────┐ ┌────────┐ ┌──────┐ ┌────────┐
    │ Config │ │Fetchers│ │Stages│ │ Models │
    └────────┘ └────────┘ └──────┘ └────────┘
                              │
                              ▼
                        ┌──────────┐
                        │ Storage  │
                        └──────────┘
```

---

## Data Flow

### Video Processing Pipeline

```
1. FETCH
   ┌──────────────────────────────────────────────────────────────┐
   │  RSS Feed  ───┐                                               │
   │               ├──▶  UnifiedFetcher  ──▶  Registry (dedupe)   │
   │  Likes API ───┘                                               │
   └──────────────────────────────────────────────────────────────┘
                                │
                                ▼
2. EXTRACT
   ┌──────────────────────────────────────────────────────────────┐
   │  yt-dlp  ──▶  VTT Parse  ──▶  Clean  ──▶  Transcript Cache   │
   │                                                               │
   │  Priority: Manual captions > Auto captions > Description      │
   └──────────────────────────────────────────────────────────────┘
                                │
                                ▼
3. CHUNK
   ┌──────────────────────────────────────────────────────────────┐
   │  Transcript  ──▶  Sentence Split  ──▶  ~500 token chunks     │
   │                                                               │
   │  Preserves: timestamps, overlap for context                   │
   └──────────────────────────────────────────────────────────────┘
                                │
                                ▼
4. SUMMARIZE
   ┌──────────────────────────────────────────────────────────────┐
   │  Claude API  ──▶  Summary + Takeaways + Topics + Entities    │
   │                                                               │
   │  Model: claude-sonnet-4-20250514 (configurable)               │
   │  Prompts: Customizable per-tenant                             │
   └──────────────────────────────────────────────────────────────┘
                                │
                                ▼
5. STORE
   ┌──────────────────────────────────────────────────────────────┐
   │  ┌─────────┐    ┌──────────┐    ┌──────────┐                 │
   │  │ SQLite  │    │ ChromaDB │    │ Obsidian │                 │
   │  │Registry │    │ Vectors  │    │ Markdown │                 │
   │  └─────────┘    └──────────┘    └──────────┘                 │
   └──────────────────────────────────────────────────────────────┘
```

### Request Flow

```
HTTP Request
     │
     ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   FastAPI   │────▶│  Auth       │────▶│   Router    │
│   Uvicorn   │     │  Middleware │     │   Handler   │
└─────────────┘     └─────────────┘     └─────────────┘
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    │                         │                         │
                    ▼                         ▼                         ▼
             ┌───────────┐            ┌───────────┐            ┌───────────┐
             │  Tenant   │            │  Pipeline │            │  Storage  │
             │  Manager  │            │  Engine   │            │  Query    │
             └───────────┘            └───────────┘            └───────────┘
                    │                         │                         │
                    ▼                         ▼                         ▼
             ┌───────────┐            ┌───────────┐            ┌───────────┐
             │Filesystem │            │  External │            │  ChromaDB │
             │   I/O     │            │   APIs    │            │  SQLite   │
             └───────────┘            └───────────┘            └───────────┘
```

---

## Multi-Tenancy

### Isolation Model

Each tenant has completely isolated:
- Configuration files
- Credentials
- Database (SQLite)
- Vector store (ChromaDB)
- Transcript cache
- Logs

### Directory Structure

```
/data/tenants/
├── tenant-a/
│   ├── config/
│   │   ├── settings.yaml      # Channel subscriptions
│   │   └── prompts.yaml       # Custom prompts (optional)
│   ├── credentials/
│   │   ├── credentials.json   # GCP client secrets (0600)
│   │   └── youtube_token.json # OAuth token (0600)
│   ├── storage/
│   │   ├── registry.db        # SQLite database
│   │   └── chroma/            # Vector store
│   ├── transcripts/           # Cached transcripts
│   └── logs/                  # Pipeline logs
│
├── tenant-b/
│   └── ... (identical structure)
│
└── shared/
    └── default_prompts.yaml   # Fallback prompts
```

### Tenant Lifecycle

```
CREATE                    USE                      DELETE
  │                        │                         │
  ▼                        ▼                         ▼
┌──────────┐         ┌──────────┐            ┌──────────┐
│ Validate │         │   Set    │            │  Check   │
│ tenant_id│         │ Env Vars │            │  Force   │
└────┬─────┘         └────┬─────┘            └────┬─────┘
     │                    │                       │
     ▼                    ▼                       ▼
┌──────────┐         ┌──────────┐            ┌──────────┐
│  Create  │         │ Load     │            │  Remove  │
│  Dirs    │         │ Config   │            │  Tree    │
└────┬─────┘         └────┬─────┘            └──────────┘
     │                    │
     ▼                    ▼
┌──────────┐         ┌──────────┐
│  Write   │         │  Run     │
│ Metadata │         │ Pipeline │
└──────────┘         └──────────┘
```

---

## Storage Architecture

### SQLite Registry

**Purpose**: Track video metadata and processing status.

**Schema**:
```sql
CREATE TABLE videos (
    video_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    channel_name TEXT,
    channel_url TEXT,
    published_at DATETIME,
    duration_seconds INTEGER,
    url TEXT,
    thumbnail_url TEXT,
    sources TEXT,  -- JSON array
    status TEXT DEFAULT 'pending',
    transcript_source TEXT,
    processed_at DATETIME,
    error_message TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE channel_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    priority INTEGER DEFAULT 5,
    enabled BOOLEAN DEFAULT 1,
    categories TEXT,  -- JSON array
    last_fetched DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### ChromaDB Collections

**youtube_transcripts**: Chunked transcript segments for RAG.

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | `yt_{video_id}_chunk_{index}` |
| `document` | string | Chunk text |
| `video_id` | metadata | Source video |
| `chunk_index` | metadata | Chunk position |
| `start_seconds` | metadata | Timestamp start |
| `end_seconds` | metadata | Timestamp end |

**youtube_summaries**: Video summaries for semantic search.

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | `yt_summary_{video_id}` |
| `document` | string | Summary + takeaways |
| `video_id` | metadata | Source video |
| `topics` | metadata | Comma-separated topics |
| `channel` | metadata | Channel name |

---

## API Architecture

### FastAPI Application Structure

```python
# main.py
app = FastAPI(
    title="YouTube Intelligence API",
    version="1.0.0"
)

# Middleware
app.add_middleware(CORSMiddleware, ...)

# Routes
app.include_router(tenants.router)      # /api/v1/tenants
app.include_router(pipeline.router)     # /api/v1/tenants/{id}/pipeline
app.include_router(videos.router)       # /api/v1/tenants/{id}/videos
app.include_router(credentials.router)  # /api/v1/tenants/{id}/credentials
```

### Authentication Flow

```
Request ──▶ X-API-Key Header ──▶ verify_api_key() ──▶ Route Handler
                                       │
                                  ┌────┴────┐
                                  │ Match?  │
                                  └────┬────┘
                               Yes     │     No
                                ▼      │      ▼
                           Continue    │   401 Error
```

### Dependency Injection

```python
# Shared dependencies
def get_tenant_manager() -> TenantManager:
    return TenantManager()

def verify_api_key(x_api_key: str = Header(...)) -> str:
    if x_api_key != os.environ.get("API_KEY", "dev-key-123"):
        raise HTTPException(401)
    return x_api_key

# Usage in routes
@router.get("/tenants")
async def list_tenants(
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    ...
```

---

## Security Model

### Authentication

- **API Keys**: Simple header-based authentication
- **No user accounts**: Tenant-level isolation only
- **Key management**: Single key per deployment (for MVP)

### Credential Security

```
┌─────────────────────────────────────────────────────────────┐
│                    CREDENTIAL SECURITY                       │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   Upload ──▶ Validate ──▶ Write (0600) ──▶ Never Return     │
│                                                             │
│   • File permissions: Owner read/write only                 │
│   • API responses: Only status flags, never contents        │
│   • Logging: Credentials never logged                       │
│   • Memory: Loaded only when needed, not cached             │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Tenant Isolation

- **Filesystem**: Separate directory trees
- **Database**: Separate SQLite files
- **Vectors**: Separate ChromaDB directories
- **No cross-tenant access**: Enforced at application layer

---

## Design Decisions

### ADR-001: RSS-First Fetching

**Decision**: Use RSS feeds as primary video discovery mechanism.

**Context**: YouTube Data API has strict quotas (10,000 units/day).

**Rationale**:
- RSS feeds have no quota limits
- Covers most use cases (channel subscriptions)
- API reserved for liked videos (user-specific data)

**Consequences**:
- ✅ Unlimited channel subscriptions
- ✅ No quota exhaustion for common operations
- ⚠️ RSS may have slight delay vs API
- ⚠️ No access to private/unlisted videos

---

### ADR-002: Per-Tenant Directories

**Decision**: Use filesystem directories for tenant isolation.

**Alternatives Considered**:
1. Shared database with tenant_id column
2. Separate database per tenant
3. Container per tenant

**Rationale**:
- Simple to implement and debug
- Easy backup/restore per tenant
- No complex query filtering
- Works with SQLite limitations

**Consequences**:
- ✅ Complete data isolation
- ✅ Easy tenant migration/deletion
- ⚠️ More disk I/O for multi-tenant queries
- ⚠️ ChromaDB instance per tenant

---

### ADR-003: Synchronous API with Background Tasks

**Decision**: API endpoints return immediately, heavy work runs in background.

**Context**: Pipeline runs can take minutes (transcript extraction, API calls).

**Rationale**:
- Better UX (fast API responses)
- Prevents timeout issues
- Allows progress tracking

**Implementation**:
- FastAPI BackgroundTasks for simple cases
- Task ID returned for status polling
- Future: Celery for distributed processing

---

### ADR-004: Claude for Summarization

**Decision**: Use Anthropic Claude API for all AI summarization.

**Alternatives Considered**:
1. OpenAI GPT-4
2. Local LLM (Ollama)
3. Multiple providers

**Rationale**:
- High quality summaries
- Good structured output support
- Reasonable pricing for volume
- Single provider simplifies maintenance

**Future Consideration**:
- Add provider abstraction for flexibility
- Support local models for cost-sensitive deployments

---

*Generated by dev-docs skill • YouTube Intelligence Pipeline v1.0.0*
