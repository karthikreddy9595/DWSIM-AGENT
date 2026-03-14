# DWSIM Simulation Agent - Backend

AI-powered simulation agent for DWSIM chemical process simulation.

## Features

- Natural language to simulation building
- Multi-provider LLM support (Claude, OpenAI, Ollama)
- RAG-based Q&A with vector search
- Sensitivity analysis
- WebSocket streaming
- File management

## Installation

### Using uv (Recommended)

```bash
# Install dependencies
uv sync

# Install with dev dependencies
uv sync --all-extras

# If you have dwsimpy locally:
uv pip install /path/to/dwsimpy
```

### Using pip

```bash
pip install -e .

# With dev dependencies
pip install -e ".[dev]"
```

## Configuration

Copy and configure the environment:

```bash
cp ../.env.example ../.env
# Edit .env with your API keys
```

Configuration is managed via `config/config.yaml`.

## Running

### Development

```bash
uv run uvicorn app.main:app --reload
```

### Production

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Docker

```bash
docker-compose up -d
```

## API Endpoints

- `GET /api/health/` - Health check
- `POST /api/chat/` - Send chat message
- `WS /ws/{session_id}` - WebSocket streaming
- `POST /api/simulation/create` - Create simulation
- `POST /api/rag/query` - Query knowledge base

See the OpenAPI docs at `/docs` when running.

## Project Structure

```
app/
├── main.py              # FastAPI entry point
├── config.py            # Configuration loader
├── api/
│   ├── routes/          # REST endpoints
│   └── websocket.py     # WebSocket handler
├── core/
│   ├── llm/             # LLM providers
│   ├── agent/           # Agent orchestration
│   ├── rag/             # RAG pipeline
│   └── simulation/      # DWSIM executor
├── models/              # Database models
└── services/            # Business logic
```

## Requirements

- Python 3.12+
- DWSIM (for simulation execution)
- Qdrant (for vector storage)
