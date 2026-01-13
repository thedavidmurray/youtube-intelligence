# Contributing to YouTube Intelligence Pipeline

First off, thanks for taking the time to contribute! 🎉

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [How Can I Contribute?](#how-can-i-contribute)
- [Development Setup](#development-setup)
- [Style Guidelines](#style-guidelines)
- [Commit Messages](#commit-messages)
- [Pull Request Process](#pull-request-process)

---

## Code of Conduct

This project follows a simple code of conduct: **be kind, be helpful, be patient**.

We're all here to learn and build something useful together.

---

## Getting Started

### Prerequisites

- Python 3.11+
- Docker (optional, for containerized development)
- An Anthropic API key (for testing summarization)

### Quick Setup

```bash
# Fork and clone
git clone https://github.com/YOUR_USERNAME/youtube-intelligence.git
cd youtube-intelligence

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # or `.venv\Scripts\activate` on Windows

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Run tests to verify setup
pytest
```

---

## How Can I Contribute?

### 🐛 Reporting Bugs

Before creating a bug report, please check existing issues to avoid duplicates.

**Good bug reports include:**
- A clear, descriptive title
- Steps to reproduce the behavior
- Expected vs actual behavior
- Your environment (OS, Python version, Docker version)
- Relevant logs or error messages

### 💡 Suggesting Features

Feature requests are welcome! Please include:
- A clear description of the problem you're trying to solve
- Your proposed solution
- Any alternatives you've considered
- Whether you'd be willing to implement it

### 🔧 Pull Requests

We love PRs! Here's what makes a great one:

1. **Start small** - Smaller PRs are easier to review
2. **One thing at a time** - Each PR should address one feature/fix
3. **Write tests** - New features need tests, bug fixes need regression tests
4. **Update docs** - If you change behavior, update the README

---

## Development Setup

### Project Structure

```
youtube-intelligence/
├── src/youtube_intelligence/
│   ├── api/              # FastAPI REST API
│   │   ├── main.py       # App entry point
│   │   ├── routes/       # API endpoints
│   │   └── schemas.py    # Pydantic models
│   ├── fetchers/         # Video discovery (RSS, likes, etc.)
│   ├── stages/           # Pipeline stages (transcript, summarize)
│   ├── storage/          # ChromaDB, Obsidian writers
│   ├── cli.py            # Command-line interface
│   ├── config.py         # Configuration management
│   ├── models.py         # Core data models
│   ├── pipeline.py       # Main orchestration
│   └── tenant.py         # Multi-tenant management
├── tests/                # Test suite
├── scripts/              # Utility scripts
├── data/shared/          # Default prompts, templates
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

### Running the API Locally

```bash
# Set environment variables
export ANTHROPIC_API_KEY=sk-ant-...
export DATA_ROOT=/tmp/yt-dev

# Start the API
uvicorn src.youtube_intelligence.api.main:app --reload --port 8000

# View docs
open http://localhost:8000/docs
```

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src/youtube_intelligence --cov-report=html

# Run specific test file
pytest tests/test_tenant.py -v

# Run tests matching a pattern
pytest -k "test_api" -v
```

### Running Linters

```bash
# Install dev dependencies
pip install ruff black mypy

# Check code style
ruff check .

# Format code
black .

# Type checking
mypy src/youtube_intelligence
```

---

## Style Guidelines

### Python Style

We follow [PEP 8](https://pep8.org/) with these additions:

- **Line length**: 100 characters max
- **Imports**: Use `isort` ordering (stdlib, third-party, local)
- **Docstrings**: Google style
- **Type hints**: Required for public functions

```python
# Good
def process_video(
    video_id: str,
    options: ProcessOptions | None = None
) -> VideoSummary:
    """
    Process a single video through the pipeline.

    Args:
        video_id: YouTube video ID (11 characters)
        options: Optional processing configuration

    Returns:
        Generated summary with metadata

    Raises:
        VideoNotFoundError: If video doesn't exist
        TranscriptError: If transcript extraction fails
    """
    ...
```

### API Style

- Use RESTful conventions
- Return consistent response shapes
- Include helpful error messages
- Document all endpoints in docstrings (auto-generates OpenAPI)

---

## Commit Messages

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

### Types

| Type | Description |
|------|-------------|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation only |
| `style` | Formatting, no code change |
| `refactor` | Code change that neither fixes nor adds |
| `test` | Adding or updating tests |
| `chore` | Maintenance tasks |

### Examples

```bash
feat(api): add bulk channel import endpoint
fix(transcript): handle videos without captions
docs(readme): add Docker Compose instructions
test(tenant): add isolation verification tests
```

---

## Pull Request Process

### Before Submitting

1. **Update your fork**
   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Run the test suite**
   ```bash
   pytest
   ```

3. **Run linters**
   ```bash
   ruff check .
   black --check .
   ```

4. **Update documentation** if needed

### PR Template

When you open a PR, please include:

```markdown
## Description
Brief description of what this PR does.

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## How Has This Been Tested?
Describe the tests you ran.

## Checklist
- [ ] My code follows the project's style guidelines
- [ ] I have added tests for my changes
- [ ] All new and existing tests pass
- [ ] I have updated the documentation
- [ ] My changes generate no new warnings
```

### Review Process

1. A maintainer will review your PR
2. They may request changes - this is normal!
3. Once approved, a maintainer will merge it
4. Your contribution will be noted in the changelog

---

## Recognition

Contributors are recognized in:
- The README contributors section
- Release notes when their changes ship
- Our eternal gratitude 🙏

---

## Questions?

- Open a [Discussion](https://github.com/YOUR_USERNAME/youtube-intelligence/discussions) for general questions
- Open an [Issue](https://github.com/YOUR_USERNAME/youtube-intelligence/issues) for bugs/features
- Check existing issues/discussions first

---

Thanks again for contributing! Every bit helps make this project better. 🚀
