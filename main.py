import json, os
from pathlib import Path
import tkinter as tk
import requests, yfinance as yf
from tkinter import messagebox, scrolledtext
import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI
from datetime import datetime, date
from dateutil import tz
import threading

APP_DIR = Path(__file__).parent
STORE = APP_DIR / "storage.json"
CFG = APP_DIR / "config.json"

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def load_cfg():
    if CFG.exists():
        return json.loads(CFG.read_text(encoding="utf-8"))
    return {"daily_enabled": True}

def save_cfg(obj):
    CFG.write_text(json.dumps(obj, indent=2), encoding="utf-8")

def read_storage():
    if STORE.exists():
        return json.loads(STORE.read_text(encoding="utf-8"))
    return {"text": "(No data yet. Use Refresh or wait for the daily job.)"}

def write_storage(data):
    STORE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def get_indices_snapshot():
    """Get last close and daily % change for Dow, S&P, Nasdaq via Yahoo Finance."""
    symbols = {"^DJI": "Dow Jones", "^GSPC": "S&P 500", "^IXIC": "Nasdaq"}
    df = yf.download(
        tickers=" ".join(symbols.keys()),
        period="2d", interval="1d", group_by="ticker",
        progress=False, auto_adjust=False
    )
    
    out = {}
    for ticker, name in symbols.items():
        tdf = df[ticker] if isinstance(df.columns, pd.MultiIndex) else df
        closes = tdf["Close"].dropna()
        if closes.empty:
            continue
        last = float(closes.iloc[-1])
        prev = float(closes.iloc[-2]) if len(closes) > 1 else last
        pct = ((last - prev) / prev * 100.0) if prev else 0.0
        out[name] = {"last": round(last, 2), "pct": round(pct, 2)}
    return out

def get_crypto_snapshot():
    """Get BTC/ETH price and 24h change via CoinGecko (no API key)."""
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": "bitcoin,ethereum", "vs_currencies": "usd", "include_24hr_change": "true"}
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    j = r.json()
    def fmt(obj):
        return {"last": round(float(obj["usd"]), 2), "pct_24h": round(float(obj["usd_24h_change"]), 2)}
    return {"Bitcoin": fmt(j["bitcoin"]), "Ethereum": fmt(j["ethereum"])}

def get_now_iso_local():
    tz_local = tz.gettz("America/Halifax")
    return datetime.now(tz_local).strftime("%B %d, %Y %H:%M %Z")

def fetch_now(prompt_text, textbox, btn, save=True):
    def _work():
        try:
            btn.config(state="disabled")

            indices = get_indices_snapshot()
            crypto = get_crypto_snapshot()
            timestamp = get_now_iso_local()

            context = {
                "timestamp_local": timestamp,
                "indices": indices,
                "crypto": crypto
            }

            system_instructions = (
                "You are a market summarizer. Use ONLY the provided numbers. "
                "Do not invent events or dates. Be concise."
            )

            market_instruction = (
                "Summarize this live snapshot in 5-7 short bullets. "
                "Keep numbers consistent with the input. "
                "Mention likely drivers only if they are generic (rates, earnings season), "
                "and avoid fabrications."
            )

            full_market_input = (
                f"{system_instructions}\n\n"
                f"USER REQUEST: {market_instruction}\n\n"
                f"DATA:\n{json.dumps(context, ensure_ascii=False, indent=2)}"
            )

            resp_market = client.responses.create(model="gpt-4o-mini", input=full_market_input)
            market_body = resp_market.output_text.strip()
            market_text = f"**Market Brief - {timestamp}**\n\n{market_body}"

            resp_news = client.responses.create(model="gpt-4o-mini", input=prompt_text)
            news_body = resp_news.output_text.strip()

            if save:
                write_storage({
                    "market": market_text,
                    "daily_news": news_body
                })

            combined_display = f"{market_text}\n\n---\n\n**Daily News Prompt Output:**\n\n{news_body}"
            textbox.config(state="normal")
            textbox.delete("1.0", tk.END)
            textbox.insert(tk.END, combined_display if save else f"[Quick Check]\n{combined_display}")
            textbox.config(state="disabled")

        except Exception as e:
            messagebox.showerror("Error", str(e))
        finally:
            btn.config(state="normal")
    threading.Thread(target=_work, daemon=True).start()

def build_ui():
    root = tk.Tk()
    root.title("Daily Economy News")
    cfg = load_cfg()

    daily_var = tk.BooleanVar(value=cfg.get("daily_enabled", True))

    def on_toggle():
        cfg["daily_enabled"] = bool(daily_var.get())
        save_cfg(cfg)

    tk.Checkbutton(root, text="Enable daily fetch", variable=daily_var, command=on_toggle)\
        .pack(anchor="w", padx=10, pady=(10, 0))

    prompt_var = tk.StringVar(value="Give me a concise market brief for stocks and crypto as of today with upcoming news. Use the current date in the title. plain text.")

    tk.Label(root, text="Prompt").pack(anchor="w", padx=10, pady=(10, 0))
    prompt_entry = tk.Entry(root, textvariable=prompt_var, width=30)
    prompt_entry.pack(fill="x", padx=10)

    tk.Label(root, text="Latest").pack(anchor="w", padx=10, pady=(10, 0))
    box = scrolledtext.ScrolledText(root, wrap="word", height=18, width=30)
    box.pack(fill="both", expand=True, padx=10, pady=10)

    data = read_storage()
    box.insert(tk.END, data.get("text", ""))
    box.config(state="disabled")

    refresh_btn = tk.Button(
        root, text="Refresh & Save",
        command=lambda: fetch_now(prompt_var.get(), box, refresh_btn, save=True)
    )
    refresh_btn.pack(pady=(0,6))

    quick_btn = tk.Button(
        root, text="Quick Check",
        command=lambda: fetch_now(prompt_var.get(), box, quick_btn, save=False)
    )
    quick_btn.pack(pady=(0,10))

    root.minsize(700, 500)
    return root

if __name__ == "__main__":
    build_ui().mainloop()
    