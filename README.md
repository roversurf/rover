<<<<<<< HEAD
# Rover Search Engine

Rover is a high-performance, privacy-first search engine architecture integrated with deep web crawling, generative AI, and a multi-dimensional search interface.

Building on a robust stack of Next.js for the frontend and FastAPI for the backend, Rover delivers lightning-fast search results, intelligent "People Also Ask" (PAA) generation powered by Cortex AI, and rich knowledge panels.

## Core Features

- **Omni-Search Interface:** Specialized search tabs for Web, Images, Videos, News, and Shopping.
- **Generative AI (Cortex):** Direct AI queries, PAA (People Also Ask) answers, and rich conversational search fallbacks.
- **Polyglot Dictionary:** Integrated translation and dictionary subsystem supporting 19 languages with intelligent rarity-based triggers.
- **Autonomous Spider:** A highly concurrent, proxy-ready web crawler (`rover_bot`) dynamically populating the PostgreSQL and Elasticsearch indices.
- **Privacy First:** Zero user tracking without consent.

## Tech Stack

- **Frontend:** TypeScript, Next.js, React, Tailwind CSS, Framer Motion, Lucide React.
- **Backend:** Python, FastAPI, Uvicorn, Aiohttp, BeautifulSoup4, NLTK, SpaCy.
- **Database & Search:** PostgreSQL (Asyncpg) and Elasticsearch (Async).

## Getting Started (Local Development)

### Prerequisites
- Node.js 18+
- Python 3.10+
- PostgreSQL
- Elasticsearch

### 1. Environment Setup
Configure your environment variables and database connections.
Create `.env` using `.env.example` as a template and set the required API keys (Database, Elasticsearch, and AI Models).

### 2. Backend Setup
```bash
# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start the API server
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup
```bash
cd web
npm install
npm run dev
```

## Production Deployment

For a standard production deployment, run the services directly in the background or use your preferred supervisor:

```bash
# 1. Build and Start the Web Frontend
cd web
npm install
npm run build
npm run start

# 2. Start the API Server
source .venv/bin/activate
uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4

# 3. Start the Autonomous Crawler
python tools/daemon/roverbot.py
```

*Note: The CLI tooling, such as the interactive search interface, can be run locally using `python tools/cli/rover_search.py`.*

## Contributing

We welcome all forms of contribution from the community!
Please read [CONTRIBUTING.md](CONTRIBUTING.md) for details on submitting pull requests. By participating in this project, you agree to abide by the [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License & Legal

Copyright (c) 2026 Vertex Corporation LTD. All rights reserved.

This project is licensed under the **Mozilla Public License 2.0 (MPL-2.0)**. 
See the `LICENSE` file for full terms. Ensure you also review the `NOTICE` file for comprehensive third-party open-source attributions.
=======
# rover
Rover Search Engine Source Code
>>>>>>> 6e16d61d37d594c90e15be55a1357ac07a6928c5
