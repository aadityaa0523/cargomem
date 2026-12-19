"""Serve a built console and its API on one loopback port."""
import argparse
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi.staticfiles import StaticFiles

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--port", type=int, default=8174)
    args = parser.parse_args()
    if args.env_file:
        if not args.env_file.is_file():
            parser.error("Missing environment file")
        load_dotenv(args.env_file)
    from backend.main import app
    dist = Path(__file__).parent / "frontend" / "dist"
    if not dist.exists():
        parser.error("Run npm --prefix frontend ci and npm --prefix frontend run build first.")
    app.mount("/", StaticFiles(directory=dist, html=True))
    uvicorn.run(app, host="127.0.0.1", port=args.port)
