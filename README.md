# CargoMem — Multimodal B2B Freight-Damage & Carrier Dispute Engine

![CargoMem Architecture](architecture_diagram.png)

CargoMem is a 3-panel Operations Console + Adversarial Multi-Agent Adjudication Engine built with **Hindsight Multi-Bank Memory** (`carrier-contracts-kb`, `claims-day1`, `claims-day30`), **Groq** (`qwen/qwen3-32b` + `openai/gpt-oss-120b`), **FastAPI**, and **React/TypeScript**.

## Setup & Run

1. Configure `.env` (copy from `.env.example` and add your `HINDSIGHT_API_KEY` and `GROQ_API_KEY`):
   ```bash
   cp .env.example .env
   ```
2. Install Python dependencies and seed Hindsight Multi-Bank stack:
   ```bash
   pip install -r requirements.txt
   python -m backend.memory.seed_hindsight --smoke-test
   ```
3. Run the evaluation benchmark (20 cases across 3 architectures):
   ```bash
   python -m backend.eval.run_benchmark
   ```
4. Start the FastAPI backend:
   ```bash
   uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
5. Install and run the React frontend:
   ```bash
   cd frontend
   npm install
   npm run build
   npm run dev
   ```
6. Run backend tests:
   ```bash
   pytest backend/tests/test_cargomem.py -v
   ```
