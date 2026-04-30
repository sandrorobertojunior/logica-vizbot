"""
portalogica_puro_question_sem_ambiente_mencao.py

Versão simplificada do classificador booleano do Vizbot.

Mudanças solicitadas:
- Remove verificação de ambiente.
- Remove verificação de menção.
- Remove verificação de termo geológico.
- Pergunta válida agora só precisa verificar se é pergunta.

Regra principal:
    IsValidQuestion = IsQuestion

Comando continua exigindo chamada:
    IsValidCommand = IsCall AND IsCommand AND NOT IsBlocked

CSVs consumidos: 
    tb_call_patterns.csv
    tb_question_patterns.csv
    tb_command_patterns.csv
    tb_yes_patterns.csv
    tb_no_patterns.csv  ovesbot visgote visbot visgote disbote
    tb_action_priority.csv
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from pathlib import Path
from typing import Callable

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
CSV_DIR = BASE_DIR / "CSVs"

PATTERN_FILES = [
    "tb_call_patterns.csv",
    "tb_question_patterns.csv",
    "tb_command_patterns.csv",
    "tb_yes_patterns.csv",
    "tb_no_patterns.csv",
]

ACTION_PRIORITY_FILE = CSV_DIR / "tb_action_priority.csv"

VALIDATION_FILE_CANDIDATES = [
    BASE_DIR / "tb_validation_cases.csv",
    CSV_DIR / "tb_validation_cases.csv",
]


# ============================================================
# 1. NORMALIZAÇÃO
# ============================================================

def normalize_text(text: str) -> str:
    """Normaliza texto para comparação simples."""
    if text is None:
        return ""

    text = str(text).lower().strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_csv_identifier(value: str) -> str:
    """Normaliza identificadores como match_type, scope e condition_name."""
    if value is None:
        return ""

    value = str(value).lower().strip().replace("-", "_").replace(" ", "_")
    value = unicodedata.normalize("NFD", value)
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    value = re.sub(r"[^a-z0-9_]", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value


# ============================================================
# 2. MATCH DOS PADRÕES
# ============================================================

def contains_phrase(text: str, pattern: str) -> bool:
    text = normalize_text(text)
    pattern = normalize_text(pattern)
    if not pattern:
        return False
    return re.search(r"\b" + re.escape(pattern) + r"\b", text) is not None


def starts_with_phrase(text: str, pattern: str) -> bool:
    text = normalize_text(text)
    pattern = normalize_text(pattern)
    if not pattern:
        return False
    return text == pattern or text.startswith(pattern + " ")


def exact_match(text: str, pattern: str) -> bool:
    return normalize_text(text) == normalize_text(pattern)


def prefix_match(text: str, pattern: str) -> bool:
    text = normalize_text(text)
    pattern = normalize_text(pattern)
    if not pattern:
        return False
    return any(word.startswith(pattern) for word in text.split())


def match_pattern(text: str, pattern: str, match_type: str) -> bool:
    match_type = normalize_csv_identifier(match_type)

    if match_type == "exact":
        return exact_match(text, pattern)

    if match_type == "contains":
        return contains_phrase(text, pattern)

    if match_type == "starts_with":
        return starts_with_phrase(text, pattern)

    if match_type == "starts_with_or_exact":
        return starts_with_phrase(text, pattern)

    if match_type == "starts_with_or_contains":
        return starts_with_phrase(text, pattern) or contains_phrase(text, pattern)

    if match_type == "prefix":
        return prefix_match(text, pattern)

    raise ValueError(f"match_type desconhecido no CSV: {match_type!r}")


# ============================================================
# 3. CARREGAMENTO DOS CSVs
# ============================================================

def read_csv_utf8(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"CSV não encontrado: {path}")
    return pd.read_csv(path, encoding="utf-8-sig")


def require_columns(df: pd.DataFrame, required: list[str], table_name: str) -> None:
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"O CSV {table_name} não possui as colunas obrigatórias: {missing}")


def load_detection_patterns() -> pd.DataFrame:
    """
    Carrega somente os CSVs usados nesta versão.

    Booleanos gerados:
    - IsCall
    - IsQuestion
    - IsCommand
    - IsYes
    - IsNo
    """
    required_columns = [
        "id",
        "pattern",
        "match_type",
        "output_flag",
        "scope",
        "priority",
        "enabled",
    ]

    frames: list[pd.DataFrame] = []

    for filename in PATTERN_FILES:
        path = CSV_DIR / filename
        df = read_csv_utf8(path)
        require_columns(df, required_columns, filename)
        df["source_table"] = filename
        frames.append(df)

    patterns = pd.concat(frames, ignore_index=True)
    patterns["pattern_norm"] = patterns["pattern"].apply(normalize_text)
    patterns["match_type"] = patterns["match_type"].apply(normalize_csv_identifier)
    patterns["output_flag"] = patterns["output_flag"].astype(str).str.strip()
    patterns["scope"] = patterns["scope"].apply(normalize_csv_identifier)
    patterns["enabled"] = patterns["enabled"].astype(int)
    patterns["priority"] = patterns["priority"].astype(int)
    patterns["pattern_len"] = patterns["pattern_norm"].str.len()

    patterns = patterns[patterns["enabled"] == 1].copy()
    patterns = patterns.sort_values(
        by=["priority", "pattern_len"],
        ascending=[True, False],
    ).reset_index(drop=True)

    return patterns


def load_action_priority() -> pd.DataFrame:
    df = read_csv_utf8(ACTION_PRIORITY_FILE)
    require_columns(df, ["priority", "condition_name", "action"], ACTION_PRIORITY_FILE.name)
    df["priority"] = df["priority"].astype(int)
    df["condition_name"] = df["condition_name"].astype(str).str.strip()
    df["action"] = df["action"].astype(str).str.strip()
    return df.sort_values("priority").reset_index(drop=True)


def find_validation_file() -> Path | None:
    for path in VALIDATION_FILE_CANDIDATES:
        if path.exists():
            return path
    return None


def load_validation_cases() -> pd.DataFrame:
    path = find_validation_file()
    if path is None:
        raise FileNotFoundError("Não encontrei tb_validation_cases.csv na raiz nem em CSVs/.")

    df = read_csv_utf8(path)
    require_columns(df, ["phrase", "expected_action", "enabled"], path.name)
    df["enabled"] = df["enabled"].astype(int)
    df["phrase"] = df["phrase"].astype(str)
    df["expected_action"] = df["expected_action"].astype(str).str.strip()

    if "group" not in df.columns:
        df["group"] = ""

    df["group"] = df["group"].astype(str).str.strip()
    return df[df["enabled"] == 1].copy().reset_index(drop=True)


# ============================================================
# 4. APLICAÇÃO DOS PADRÕES
# ============================================================

def choose_text_by_scope(scope: str, raw_text: str, intent_text: str) -> str:
    scope = normalize_csv_identifier(scope)

    if scope == "raw_text":
        return raw_text

    if scope == "intent_text":
        return intent_text

    raise ValueError(f"scope desconhecido no CSV: {scope!r}")


def apply_patterns_by_flag(
    patterns: pd.DataFrame,
    output_flag: str,
    raw_text: str,
    intent_text: str,
) -> tuple[bool, list[dict]]:
    matches: list[dict] = []
    subset = patterns[patterns["output_flag"] == output_flag]

    for _, row in subset.iterrows():
        text_to_check = choose_text_by_scope(row["scope"], raw_text, intent_text)

        matched = match_pattern(
            text=text_to_check,
            pattern=row["pattern_norm"],
            match_type=row["match_type"],
        )

        if matched:
            matches.append({
                "flag": output_flag,
                "pattern": row["pattern"],
                "match_type": row["match_type"],
                "scope": row["scope"],
                "source_table": row["source_table"],
            })

    return len(matches) > 0, matches


# ============================================================
# 5. RAW_TEXT, INTENT_TEXT E CHAMADA AO VIZBOT
# ============================================================

def detect_and_remove_call(
    raw_text: str,
    patterns: pd.DataFrame,
) -> tuple[bool, str, list[dict]]:
    """
    Detecta chamada ao Vizbot e remove o chamado.

    Exemplo:
    raw_text = "ok vizbot qual o nome"
    intent_text = "qual o nome"
    """
    call_patterns = patterns[patterns["output_flag"] == "IsCall"].copy()
    call_patterns = call_patterns.sort_values(by="pattern_len", ascending=False)

    for _, row in call_patterns.iterrows():
        pattern = row["pattern_norm"]

        if raw_text == pattern:
            return True, "", [{
                "flag": "IsCall",
                "pattern": row["pattern"],
                "match_type": "call_remove_exact",
                "scope": "raw_text",
                "source_table": row["source_table"],
            }]

        if raw_text.startswith(pattern + " "):
            intent_text = raw_text[len(pattern):].strip()
            return True, intent_text, [{
                "flag": "IsCall",
                "pattern": row["pattern"],
                "match_type": "call_remove_start",
                "scope": "raw_text",
                "source_table": row["source_table"],
            }]

    if raw_text.endswith(" vizbot"):
        intent_text = raw_text[:-len(" vizbot")].strip()
        return True, intent_text, [{
            "flag": "IsCall",
            "pattern": "vizbot",
            "match_type": "call_remove_end",
            "scope": "raw_text",
            "source_table": "manual_end_rule",
        }]

    return False, raw_text, []


# ============================================================
# 6. EXTRAÇÃO DOS BOOLEANOS
# ============================================================

def extract_boolean_signals(phrase: str, patterns: pd.DataFrame) -> dict:
    """
    Transforma a frase em booleanos.

    Extraídos nesta versão:
    - IsCall
    - IsQuestion
    - IsCommand
    - IsYes
    - IsNo
    """
    raw_text = normalize_text(phrase)
    all_matches: list[dict] = []

    is_call, intent_text, call_matches = detect_and_remove_call(raw_text, patterns)
    all_matches.extend(call_matches)

    is_question, question_matches = apply_patterns_by_flag(
        patterns, "IsQuestion", raw_text, intent_text
    )
    all_matches.extend(question_matches)

    is_command, command_matches = apply_patterns_by_flag(
        patterns, "IsCommand", raw_text, intent_text
    )
    all_matches.extend(command_matches)

    is_yes, yes_matches = apply_patterns_by_flag(
        patterns, "IsYes", raw_text, intent_text
    )
    all_matches.extend(yes_matches)

    is_no, no_matches = apply_patterns_by_flag(
        patterns, "IsNo", raw_text, intent_text
    )
    all_matches.extend(no_matches)

    return {
        "Phrase": phrase,
        "NormalizedText": raw_text,
        "IntentText": intent_text,
        "IsCall": int(is_call),
        "IsQuestion": int(is_question),
        "IsCommand": int(is_command),
        "IsYes": int(is_yes),
        "IsNo": int(is_no),
        "Matches": all_matches,
    }


# ============================================================
# 7. REGRAS BOOLEANAS DERIVADAS
# ============================================================

def compute_derived_booleans(signals: dict) -> dict:
    """
    Regras booleanas centrais.

    Regra atual:
        IsValidQuestion = IsQuestion
    """
    IsCall = bool(signals["IsCall"])
    IsQuestion = bool(signals["IsQuestion"])
    IsCommand = bool(signals["IsCommand"])
    IsYes = bool(signals["IsYes"])
    IsNo = bool(signals["IsNo"])

    # Bloqueio agora só considera negação.
    IsBlocked = IsNo

    IsConfirmation = IsYes and not IsBlocked

    # Pergunta válida agora só precisa ser pergunta.
    IsValidQuestion = IsQuestion

    # Comando continua exigindo chamada ao Vizbot.
    IsValidCommand = IsCall and IsCommand and not IsBlocked

    # Chamada isolada ao Vizbot.
    IsOnlyCall = IsCall and not IsQuestion and not IsCommand and not IsYes and not IsBlocked

    return {
        "IsBlocked": int(IsBlocked),
        "IsConfirmation": int(IsConfirmation),
        "IsValidQuestion": int(IsValidQuestion),
        "IsValidCommand": int(IsValidCommand),
        "IsOnlyCall": int(IsOnlyCall),
    }


# ============================================================
# 8. DECISÃO FINAL POR PRIORIDADE
# ============================================================

def build_condition_functions() -> dict[str, Callable[[dict], bool]]:
    """
    Mapeia condition_name do CSV para funções Python.
    Não usa eval().
    """
    return {
        "HasNegation": lambda c: bool(c["IsNo"]),
        "HasConfirmation": lambda c: bool(c["IsConfirmation"]),
        "HasValidCommand": lambda c: bool(c["IsValidCommand"]),
        "HasValidQuestion": lambda c: bool(c["IsValidQuestion"]),
        "OnlyCall": lambda c: bool(c["IsOnlyCall"]),
        "Fallback": lambda c: True,

        # Compatibilidade com CSVs antigos.
        "HasMention": lambda c: False,
        "HasAmbient": lambda c: False,
        "QuestionWithoutGeologyTerm": lambda c: False,
        "QuestionNotDirected": lambda c: False,
    }


def decide_action(context: dict, action_priority: pd.DataFrame) -> str:
    """A primeira condição verdadeira vence."""
    condition_functions = build_condition_functions()

    for _, row in action_priority.iterrows():
        condition_name = row["condition_name"]
        action = row["action"]

        if condition_name not in condition_functions:
            raise ValueError(f"condition_name sem função associada: {condition_name!r}")

        if condition_functions[condition_name](context):
            return action

    return "unknown"


# ============================================================
# 9. CLASSIFICAÇÃO COMPLETA
# ============================================================

def classify_phrase(
    phrase: str,
    patterns: pd.DataFrame,
    action_priority: pd.DataFrame,
) -> dict:
    signals = extract_boolean_signals(phrase, patterns)
    derived = compute_derived_booleans(signals)
    context = {**signals, **derived}
    action = decide_action(context, action_priority)
    return {**context, "Action": action}


# ============================================================
# 10. RELATÓRIO LEGÍVEL
# ============================================================

def print_classification(result: dict) -> None:
    print("\n" + "=" * 100)
    print("CLASSIFICAÇÃO DA FRASE")
    print("=" * 100)

    print(f"Frase original : {result['Phrase']}")
    print(f"NormalizedText : {result['NormalizedText']}")
    print(f"IntentText     : {result['IntentText']}")

    print("\nEntradas booleanas:")
    for key in ["IsCall", "IsQuestion", "IsCommand", "IsYes", "IsNo"]:
        print(f"  {key:18s} = {result[key]}")

    print("\nRegras derivadas:")
    print(f"  IsBlocked       = IsNo = {result['IsBlocked']}")
    print(f"  IsConfirmation  = IsYes AND NOT IsBlocked = {result['IsConfirmation']}")
    print(f"  IsValidQuestion = IsQuestion = {result['IsValidQuestion']}")
    print(f"  IsValidCommand  = IsCall AND IsCommand AND NOT IsBlocked = {result['IsValidCommand']}")
    print(f"  IsOnlyCall      = IsCall AND NOT IsQuestion AND NOT IsCommand AND NOT IsYes AND NOT IsBlocked = {result['IsOnlyCall']}")

    print("\nPadrões encontrados:")
    if result["Matches"]:
        for match in result["Matches"]:
            print(
                f"  - {match['flag']} <= '{match['pattern']}' "
                f"[{match['match_type']}, {match['scope']}, {match['source_table']}]"
            )
    else:
        print("  Nenhum padrão encontrado.")

    print("\nAção final:")
    print(f"  {result['Action']}")
    print("=" * 100 + "\n")


# ============================================================
# 11. VALIDAÇÃO COM CSV
# ============================================================

def run_validation(patterns: pd.DataFrame, action_priority: pd.DataFrame) -> pd.DataFrame:
    validation = load_validation_cases()
    rows: list[dict] = []

    for _, row in validation.iterrows():
        phrase = row["phrase"]
        expected = row["expected_action"]
        result = classify_phrase(phrase, patterns, action_priority)
        actual = result["Action"]

        rows.append({
            "group": row.get("group", ""),
            "phrase": phrase,
            "expected_action": expected,
            "actual_action": actual,
            "passed": expected == actual,
            "IsCall": result["IsCall"],
            "IsQuestion": result["IsQuestion"],
            "IsCommand": result["IsCommand"],
            "IsYes": result["IsYes"],
            "IsNo": result["IsNo"],
            "IsBlocked": result["IsBlocked"],
            "IsConfirmation": result["IsConfirmation"],
            "IsValidQuestion": result["IsValidQuestion"],
            "IsValidCommand": result["IsValidCommand"],
            "IsOnlyCall": result["IsOnlyCall"],
        })

    results = pd.DataFrame(rows)
    total = len(results)
    passed = int(results["passed"].sum())
    failed = total - passed

    print("\n" + "=" * 100)
    print("VALIDAÇÃO")
    print("=" * 100)
    print(f"Total   : {total}")
    print(f"Passou  : {passed}")
    print(f"Falhou  : {failed}")
    print(f"Acurácia: {(passed / total) * 100:.2f}%")

    print("\nResumo por grupo:")
    summary = (
        results
        .groupby("group")
        .agg(total=("passed", "count"), passed=("passed", "sum"))
        .reset_index()
    )
    summary["failed"] = summary["total"] - summary["passed"]
    summary["accuracy"] = (summary["passed"] / summary["total"] * 100).round(2)
    print(summary.to_string(index=False))

    failures = results[results["passed"] == False]
    if len(failures) > 0:
        print("\nFalhas:")
        print(failures.to_string(index=False))
    else:
        print("\nNenhuma falha encontrada.")

    print("=" * 100 + "\n")
    return results


# ============================================================
# 12. TABELA VERDADE OPCIONAL
# ============================================================

def generate_truth_table(action_priority: pd.DataFrame) -> pd.DataFrame:
    """Gera a tabela verdade completa para as 5 entradas booleanas."""
    variables = ["IsCall", "IsQuestion", "IsCommand", "IsYes", "IsNo"]
    rows: list[dict] = []

    for values in itertools.product([0, 1], repeat=len(variables)):
        signals = dict(zip(variables, values))
        signals["Phrase"] = ""
        signals["NormalizedText"] = ""
        signals["IntentText"] = ""
        signals["Matches"] = []
        derived = compute_derived_booleans(signals)
        context = {**signals, **derived}
        action = decide_action(context, action_priority)
        rows.append({**signals, **derived, "Action": action})

    return pd.DataFrame(rows)


# ============================================================
# 13. PROGRAMA PRINCIPAL
# ============================================================

def main() -> None:
    print("Carregando CSVs...")

    patterns = load_detection_patterns()
    action_priority = load_action_priority()

    print(f"Padrões carregados: {len(patterns)}")
    print(f"Regras de ação carregadas: {len(action_priority)}")

    try:
        run_validation(patterns, action_priority)
    except FileNotFoundError as error:
        print(f"Validação não executada: {error}")

    print("Digite frases para testar. Digite 'sair' para encerrar.\n")

    while True:
        phrase = input("Frase: ")

        if normalize_text(phrase) in {"sair", "exit", "quit"}:
            print("Encerrando...")
            break

        result = classify_phrase(phrase, patterns, action_priority)
        print_classification(result)


if __name__ == "__main__":
    main()
