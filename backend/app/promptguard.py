"""Prompt-injection scoring with Meta's Llama Prompt Guard 2 (22M).

A small DeBERTa classifier (not a generative model) that returns the
probability that a piece of text is a prompt-injection / jailbreak attempt.
It runs locally on CPU, so it is free and documents never leave the server.

The model is gated on Hugging Face: accept its licence on the model page and
put a read token in backend/.env as HF_TOKEN. Without it, DocShield runs its
other checks and reports Prompt Guard as unavailable.

Built with Llama.
"""
from __future__ import annotations

import logging
import os
import threading
import time

RETRY_AFTER_SECONDS = 300
DEFAULT_MODEL = "meta-llama/Llama-Prompt-Guard-2-22M"
MAX_TOKENS = 512
STRIDE = 64
MALICIOUS_LABELS = {"MALICIOUS", "INJECTION", "JAILBREAK", "UNSAFE"}

_log = logging.getLogger("uvicorn.error")
_lock = threading.Lock()
_state: dict = {"model": None, "tokenizer": None, "index": 1, "failed": None, "failed_at": 0.0}


def model_id() -> str:
    return os.getenv("DOCSHIELD_PROMPT_GUARD_MODEL", DEFAULT_MODEL)


def _token() -> str | None:
    return os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_HUB_TOKEN") or None


def enabled() -> bool:
    if os.getenv("DOCSHIELD_PROMPT_GUARD", "1") == "0":
        return False
    # Meta's model is gated and needs a token; a public alternative does not.
    return bool(_token()) or not model_id().startswith("meta-llama/")


def status() -> str:
    if _state["model"] is not None:
        return "ready"
    if _state["failed"]:
        return f"unavailable: {_state['failed']}"
    if not enabled():
        return "off: add HF_TOKEN to backend/.env (see README)"
    return "loading"


def _load() -> bool:
    with _lock:
        if _state["model"] is not None:
            return True
        if not enabled():
            return False
        if _state["failed"]:
            # Retry now and then, e.g. once Meta approves a pending access request.
            if time.monotonic() - _state["failed_at"] < RETRY_AFTER_SECONDS:
                return False
            _state["failed"] = None
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            tok = AutoTokenizer.from_pretrained(model_id(), token=_token())
            model = AutoModelForSequenceClassification.from_pretrained(model_id(), token=_token())
            model.eval()
            torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
        except Exception as e:  # missing packages, no access, offline, ...
            msg = str(e).splitlines()[0][:160] if str(e) else type(e).__name__
            full = str(e).lower()
            if "awaiting a review" in full:
                msg = "access request is waiting for Meta's approval (retrying every 5 minutes)"
            elif "gated" in full or "401" in msg or "403" in msg:
                msg = "no access to the gated model - accept the licence on Hugging Face and check HF_TOKEN"
            _state["failed"] = msg
            _state["failed_at"] = time.monotonic()
            _log.warning("Prompt Guard unavailable: %s", msg)
            return False
        labels = {i: str(l).upper() for i, l in (model.config.id2label or {}).items()}
        _state["index"] = next((i for i, l in labels.items() if l in MALICIOUS_LABELS), 1)
        _state.update(model=model, tokenizer=tok)
        _log.info("Prompt Guard ready (%s)", model_id())
        return True


def warm_up() -> None:
    """Load the model in the background so the first scan isn't slow."""
    if enabled():
        threading.Thread(target=_load, name="prompt-guard-load", daemon=True).start()


def score(texts: list[str]) -> list[float] | None:
    """Injection probability (0-1) per text, or None if the model is unavailable.

    Texts longer than the model's 512-token window are split into overlapping
    windows; a text's score is its highest-scoring window.
    """
    if not texts:
        return []
    if _state["model"] is None and _state["failed"]:
        # Previously failed: retry in the background so this scan isn't held up.
        due = time.monotonic() - _state["failed_at"] >= RETRY_AFTER_SECONDS
        if due and enabled() and not _lock.locked():
            threading.Thread(target=_load, name="prompt-guard-retry", daemon=True).start()
        return None
    if not _load():
        return None
    import torch

    tok, model, idx = _state["tokenizer"], _state["model"], _state["index"]
    scores: list[float] = []
    with torch.no_grad():
        for text in texts:
            enc = tok(text, truncation=True, max_length=MAX_TOKENS, stride=STRIDE,
                      return_overflowing_tokens=True, padding=True, return_tensors="pt")
            inputs = {k: v for k, v in enc.items()
                      if k in ("input_ids", "attention_mask", "token_type_ids")}
            probs = torch.softmax(model(**inputs).logits, dim=-1)
            scores.append(round(float(probs[:, idx].max()), 4))
    return scores
