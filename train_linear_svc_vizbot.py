"""
train_linear_svc_vizbot.py

Exemplo de treino com TF-IDF + LinearSVC usando o dataset gerado.

Uso:
    pip install scikit-learn pandas joblib
    python train_linear_svc_vizbot.py
"""

from pathlib import Path
import joblib
import pandas as pd

from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.metrics import classification_report, confusion_matrix

DATA_PATHS = [
    Path("vizbot_linear_svc_dataset_50000.csv"),
    Path("linear_svc_50000_geologia_direto_sem_mencao.csv"),
]

dfs = [pd.read_csv(path, encoding="utf-8-sig") for path in DATA_PATHS]
df = pd.concat(dfs, ignore_index=True)

train_df = df[df["split"] == "train"].copy()
val_df = df[df["split"] == "validation"].copy()
test_df = df[df["split"] == "test"].copy()

model = Pipeline([
    ("tfidf", TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=2,
        max_features=20000,
        lowercase=True
    )),
    ("clf", LinearSVC(
        C=1.0,
        class_weight="balanced",
        random_state=42
    ))
])

model.fit(train_df["text"], train_df["label"])

print("\nVALIDATION")
val_pred = model.predict(val_df["text"])
print(classification_report(val_df["label"], val_pred))

print("\nTEST")
test_pred = model.predict(test_df["text"])
print(classification_report(test_df["label"], test_pred))

print("\nConfusion matrix labels:")
labels = sorted(df["label"].unique())
print(labels)

print("\nConfusion matrix:")
print(confusion_matrix(test_df["label"], test_pred, labels=labels))

joblib.dump(model, "vizbot_linear_svc_model.joblib")
print("\nModelo salvo em vizbot_linear_svc_model.joblib")
