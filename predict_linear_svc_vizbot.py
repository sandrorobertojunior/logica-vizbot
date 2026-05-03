"""
predict_linear_svc_vizbot.py

Uso:
    python predict_linear_svc_vizbot.py
    python predict_linear_svc_vizbot.py "sua frase aqui"
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import joblib

MODEL_PATH = Path("vizbot_linear_svc_model.joblib")


def load_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Modelo nao encontrado: {MODEL_PATH}. Rode train_linear_svc_vizbot.py primeiro."
        )
    return joblib.load(MODEL_PATH)


def predict_once(model, text: str):
    start = time.perf_counter()
    pred = model.predict([text])[0]
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return pred, elapsed_ms


def main() -> int:
    model = load_model()

    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:]).strip()
        if not text:
            print("Entrada vazia.")
            return 1
        label, elapsed_ms = predict_once(model, text)
        print(f"Label: {label}")
        print(f"Tempo: {elapsed_ms:.2f} ms")
        return 0

    print("Digite uma frase (enter vazio para sair):")
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrado.")
            return 0
        if not text:
            print("Encerrado.")
            return 0
        label, elapsed_ms = predict_once(model, text)
        print(f"Label: {label}")
        print(f"Tempo: {elapsed_ms:.2f} ms")


if __name__ == "__main__":
    raise SystemExit(main())
