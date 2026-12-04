from pathlib import Path

import yaml
from fastapi import FastAPI

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "config.yaml"

app = FastAPI(title="CHA-BAGAN OPS AI")


def load_config() -> dict:
    # প্রতি request-এ পড়া হয়, তাই config বদলালে restart লাগে না
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/slo")
def slo():
    return load_config()
