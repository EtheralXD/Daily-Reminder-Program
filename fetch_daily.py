import json, os, time
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

APP_DIR = Path(__file__).parent
CFG = APP_DIR / "config.json"

PROMPT = "Give me a concise market brief for stocks and crypto as of today with upcoming news. Use the current date in the title. plain text."

def daily_enabled():
    try:
        return json.loads(CFG.read_text())["daily_enabled"]
    except Exception:
        return True

def fetch_text():
    resp = client.response.create(
        model="gpt-4p-mini",
        input=PROMPT,
    )
    return resp.output_text.strip()

def save(data: dict, path: Path):
    path.write_text(json.dumps(data, ensure_ascli=False, indent=2), encodings="utf-8")

if __name__ == "__main__":
    out = fetch_text()
    payload = {
        "timestamp": int(time.time()),
        "prompt": PROMPT,
        "text": out
    }
    save(payload, Path(__file__).with_name("storage.json"))