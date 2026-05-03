"""
export_linear_svc_onnx.py

Uso:
    pip install skl2onnx onnx
    python export_linear_svc_onnx.py
"""

from pathlib import Path

import joblib
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import StringTensorType

MODEL_PATH = Path("vizbot_linear_svc_model.joblib")
ONNX_PATH = Path("vizbot_linear_svc_model.onnx")


def main() -> int:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Modelo nao encontrado: {MODEL_PATH}. Rode train_linear_svc_vizbot.py primeiro."
        )

    model = joblib.load(MODEL_PATH)
    initial_type = [("text", StringTensorType([None]))]
    onnx_model = convert_sklearn(model, initial_types=initial_type)

    ONNX_PATH.write_bytes(onnx_model.SerializeToString())
    print(f"ONNX salvo em {ONNX_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
