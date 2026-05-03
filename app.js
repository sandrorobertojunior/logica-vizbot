const CSV_FILES = [
  "tb_call_patterns.csv",
  "tb_question_patterns.csv",
  "tb_command_patterns.csv",
  "tb_yes_patterns.csv",
  "tb_no_patterns.csv",
  "tb_action_priority.csv",
  "tb_validation_cases.csv",
];

const BACKEND_URL = "";

const PATTERN_FILES = CSV_FILES.filter((name) => name.includes("_patterns"));
const ACTION_PRIORITY_FILE = "tb_action_priority.csv";

const dbState = {
  db: null,
  patterns: [],
  actionPriority: [],
};

const dom = {
  loadCsvBtn: document.getElementById("loadCsvBtn"),
  dbStatus: document.getElementById("dbStatus"),
  loadModelBtn: document.getElementById("loadModelBtn"),
  modelStatus: document.getElementById("modelStatus"),
  metricsBtn: document.getElementById("metricsBtn"),
  metricsStatus: document.getElementById("metricsStatus"),
  startBtn: document.getElementById("startBtn"),
  stopBtn: document.getElementById("stopBtn"),
  recStatus: document.getElementById("recStatus"),
  transcript: document.getElementById("transcript"),
  classifyBtn: document.getElementById("classifyBtn"),
  result: document.getElementById("result"),
};

function normalizeText(text) {
  if (text === null || text === undefined) {
    return "";
  }
  let value = String(text).toLowerCase().trim();
  value = value.normalize("NFD").replace(/\p{Diacritic}/gu, "");
  value = value.replace(/[^a-z0-9\s]/g, " ");
  value = value.replace(/\s+/g, " ").trim();
  return value;
}

function normalizeCsvIdentifier(value) {
  if (value === null || value === undefined) {
    return "";
  }
  let text = String(value).toLowerCase().trim();
  text = text.replace(/-/g, "_").replace(/\s+/g, "_");
  text = text.normalize("NFD").replace(/\p{Diacritic}/gu, "");
  text = text.replace(/[^a-z0-9_]/g, "_");
  text = text.replace(/_+/g, "_").replace(/^_+|_+$/g, "");
  return text;
}

function parseCsvLine(line) {
  const result = [];
  let current = "";
  let inQuotes = false;

  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];
    const next = line[i + 1];

    if (char === '"') {
      if (inQuotes && next === '"') {
        current += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
      continue;
    }

    if (char === "," && !inQuotes) {
      result.push(current);
      current = "";
      continue;
    }

    current += char;
  }

  result.push(current);
  return result;
}

function parseCsv(text) {
  const lines = text.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
  const nonEmpty = lines.filter((line) => line.trim().length > 0);
  if (nonEmpty.length === 0) {
    return [];
  }

  const headers = parseCsvLine(nonEmpty[0]).map((h, index) => {
    const trimmed = h.trim();
    if (index === 0 && trimmed && trimmed.charCodeAt(0) === 0xfeff) {
      return trimmed.slice(1);
    }
    return trimmed;
  });
  const rows = [];

  for (let i = 1; i < nonEmpty.length; i += 1) {
    const values = parseCsvLine(nonEmpty[i]);
    const row = {};

    headers.forEach((header, index) => {
      row[header] = values[index] !== undefined ? values[index] : "";
    });

    rows.push(row);
  }

  return rows;
}

function openDb() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("portalogica-db", 1);

    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains("csvFiles")) {
        db.createObjectStore("csvFiles", { keyPath: "name" });
      }
    };

    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function withStore(mode, handler) {
  return new Promise((resolve, reject) => {
    const tx = dbState.db.transaction("csvFiles", mode);
    const store = tx.objectStore("csvFiles");
    const request = handler(store);

    tx.oncomplete = () => resolve(request?.result);
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}

function saveCsv(name, rows) {
  return withStore("readwrite", (store) => store.put({ name, rows }));
}

function loadCsv(name) {
  return withStore("readonly", (store) => store.get(name));
}

async function fetchAndStoreCsv(name) {
  const response = await fetch(`CSVs/${name}`);
  if (!response.ok) {
    throw new Error(`Falha ao carregar ${name}: ${response.status}`);
  }
  const text = await response.text();
  const rows = parseCsv(text);
  await saveCsv(name, rows);
  return rows.length;
}

async function ensureCsvsLoaded() {
  dom.dbStatus.textContent = "DB: carregando...";
  const counts = [];

  for (const file of CSV_FILES) {
    try {
      const rows = await fetchAndStoreCsv(file);
      counts.push(`${file}: ${rows}`);
    } catch (error) {
      if (file === "tb_validation_cases.csv") {
        counts.push(`${file}: ignorado`);
        continue;
      }
      throw error;
    }
  }

  dom.dbStatus.textContent = "DB: pronto";
  return counts;
}

function requireColumns(rows, required, tableName) {
  if (rows.length === 0) {
    throw new Error(`CSV vazio: ${tableName}`);
  }
  const columns = Object.keys(rows[0]);
  const missing = required.filter((col) => !columns.includes(col));
  if (missing.length > 0) {
    throw new Error(`CSV ${tableName} sem colunas: ${missing.join(", ")}`);
  }
}

async function loadDetectionPatterns() {
  const requiredColumns = [
    "id",
    "pattern",
    "match_type",
    "output_flag",
    "scope",
    "priority",
    "enabled",
  ];

  const frames = [];

  for (const file of PATTERN_FILES) {
    const data = await loadCsv(file);
    if (!data) {
      throw new Error(`CSV nao encontrado no DB: ${file}`);
    }
    requireColumns(data.rows, requiredColumns, file);
    const enriched = data.rows.map((row) => ({
      ...row,
      source_table: file,
    }));
    frames.push(enriched);
  }

  const patterns = frames.flat();

  return patterns
    .map((row) => ({
      ...row,
      pattern_norm: normalizeText(row.pattern),
      match_type: normalizeCsvIdentifier(row.match_type),
      output_flag: String(row.output_flag).trim(),
      scope: normalizeCsvIdentifier(row.scope),
      enabled: Number(row.enabled),
      priority: Number(row.priority),
      pattern_len: normalizeText(row.pattern).length,
    }))
    .filter((row) => row.enabled === 1)
    .sort((a, b) => {
      if (a.priority !== b.priority) {
        return a.priority - b.priority;
      }
      return b.pattern_len - a.pattern_len;
    });
}

async function loadActionPriority() {
  const data = await loadCsv(ACTION_PRIORITY_FILE);
  if (!data) {
    throw new Error("CSV nao encontrado no DB: tb_action_priority.csv");
  }
  requireColumns(data.rows, ["priority", "condition_name", "action"], data.name);

  return data.rows
    .map((row) => ({
      ...row,
      priority: Number(row.priority),
      condition_name: String(row.condition_name).trim(),
      action: String(row.action).trim(),
    }))
    .sort((a, b) => a.priority - b.priority);
}

function containsPhrase(text, pattern) {
  const normalizedText = normalizeText(text);
  const normalizedPattern = normalizeText(pattern);
  if (!normalizedPattern) {
    return false;
  }
  const regex = new RegExp(`\\b${escapeRegExp(normalizedPattern)}\\b`, "i");
  return regex.test(normalizedText);
}

function startsWithPhrase(text, pattern) {
  const normalizedText = normalizeText(text);
  const normalizedPattern = normalizeText(pattern);
  if (!normalizedPattern) {
    return false;
  }
  return (
    normalizedText === normalizedPattern ||
    normalizedText.startsWith(`${normalizedPattern} `)
  );
}

function exactMatch(text, pattern) {
  return normalizeText(text) === normalizeText(pattern);
}

function prefixMatch(text, pattern) {
  const normalizedText = normalizeText(text);
  const normalizedPattern = normalizeText(pattern);
  if (!normalizedPattern) {
    return false;
  }
  return normalizedText.split(" ").some((word) => word.startsWith(normalizedPattern));
}

function matchPattern(text, pattern, matchType) {
  const normalizedType = normalizeCsvIdentifier(matchType);

  if (normalizedType === "exact") {
    return exactMatch(text, pattern);
  }
  if (normalizedType === "contains") {
    return containsPhrase(text, pattern);
  }
  if (normalizedType === "starts_with" || normalizedType === "starts_with_or_exact") {
    return startsWithPhrase(text, pattern);
  }
  if (normalizedType === "starts_with_or_contains") {
    return startsWithPhrase(text, pattern) || containsPhrase(text, pattern);
  }
  if (normalizedType === "prefix") {
    return prefixMatch(text, pattern);
  }

  throw new Error(`match_type desconhecido no CSV: ${matchType}`);
}

function chooseTextByScope(scope, rawText, intentText) {
  const normalizedScope = normalizeCsvIdentifier(scope);
  if (normalizedScope === "raw_text") {
    return rawText;
  }
  if (normalizedScope === "intent_text") {
    return intentText;
  }
  throw new Error(`scope desconhecido no CSV: ${scope}`);
}

function applyPatternsByFlag(patterns, outputFlag, rawText, intentText) {
  const matches = [];
  const subset = patterns.filter((row) => row.output_flag === outputFlag);

  subset.forEach((row) => {
    const textToCheck = chooseTextByScope(row.scope, rawText, intentText);
    const matched = matchPattern(textToCheck, row.pattern_norm, row.match_type);
    if (matched) {
      matches.push({
        flag: outputFlag,
        pattern: row.pattern,
        match_type: row.match_type,
        scope: row.scope,
        source_table: row.source_table,
      });
    }
  });

  return [matches.length > 0, matches];
}

function detectAndRemoveCall(rawText, patterns) {
  const callPatterns = patterns
    .filter((row) => row.output_flag === "IsCall")
    .slice()
    .sort((a, b) => b.pattern_len - a.pattern_len);

  for (const row of callPatterns) {
    const pattern = row.pattern_norm;
    if (rawText === pattern) {
      return [true, "", [
        {
          flag: "IsCall",
          pattern: row.pattern,
          match_type: "call_remove_exact",
          scope: "raw_text",
          source_table: row.source_table,
        },
      ]];
    }

    if (rawText.startsWith(`${pattern} `)) {
      const intentText = rawText.slice(pattern.length).trim();
      return [true, intentText, [
        {
          flag: "IsCall",
          pattern: row.pattern,
          match_type: "call_remove_start",
          scope: "raw_text",
          source_table: row.source_table,
        },
      ]];
    }
  }

  if (rawText.endsWith(" vizbot")) {
    const intentText = rawText.slice(0, -" vizbot".length).trim();
    return [true, intentText, [
      {
        flag: "IsCall",
        pattern: "vizbot",
        match_type: "call_remove_end",
        scope: "raw_text",
        source_table: "manual_end_rule",
      },
    ]];
  }

  return [false, rawText, []];
}

function extractBooleanSignals(phrase, patterns) {
  const rawText = normalizeText(phrase);
  const allMatches = [];

  const [isCall, intentText, callMatches] = detectAndRemoveCall(rawText, patterns);
  allMatches.push(...callMatches);

  const [isQuestion, questionMatches] = applyPatternsByFlag(
    patterns,
    "IsQuestion",
    rawText,
    intentText
  );
  allMatches.push(...questionMatches);

  const [isCommand, commandMatches] = applyPatternsByFlag(
    patterns,
    "IsCommand",
    rawText,
    intentText
  );
  allMatches.push(...commandMatches);

  const [isYes, yesMatches] = applyPatternsByFlag(
    patterns,
    "IsYes",
    rawText,
    intentText
  );
  allMatches.push(...yesMatches);

  const [isNo, noMatches] = applyPatternsByFlag(
    patterns,
    "IsNo",
    rawText,
    intentText
  );
  allMatches.push(...noMatches);

  return {
    Phrase: phrase,
    NormalizedText: rawText,
    IntentText: intentText,
    IsCall: Number(isCall),
    IsQuestion: Number(isQuestion),
    IsCommand: Number(isCommand),
    IsYes: Number(isYes),
    IsNo: Number(isNo),
    Matches: allMatches,
  };
}

function computeDerivedBooleans(signals) {
  const IsCall = Boolean(signals.IsCall);
  const IsQuestion = Boolean(signals.IsQuestion);
  const IsCommand = Boolean(signals.IsCommand);
  const IsYes = Boolean(signals.IsYes);
  const IsNo = Boolean(signals.IsNo);

  const IsBlocked = IsNo;
  const IsConfirmation = IsYes && !IsBlocked;
  const IsValidQuestion = IsQuestion;
  const IsValidCommand = IsCall && IsCommand && !IsBlocked;
  const IsOnlyCall = IsCall && !IsQuestion && !IsCommand && !IsYes && !IsBlocked;

  return {
    IsBlocked: Number(IsBlocked),
    IsConfirmation: Number(IsConfirmation),
    IsValidQuestion: Number(IsValidQuestion),
    IsValidCommand: Number(IsValidCommand),
    IsOnlyCall: Number(IsOnlyCall),
  };
}

function buildConditionFunctions() {
  return {
    HasNegation: (c) => Boolean(c.IsNo),
    HasConfirmation: (c) => Boolean(c.IsConfirmation),
    HasValidCommand: (c) => Boolean(c.IsValidCommand),
    HasValidQuestion: (c) => Boolean(c.IsValidQuestion),
    OnlyCall: (c) => Boolean(c.IsOnlyCall),
    Fallback: () => true,
    HasMention: () => false,
    HasAmbient: () => false,
    QuestionWithoutGeologyTerm: () => false,
    QuestionNotDirected: () => false,
  };
}

function decideAction(context, actionPriority) {
  const conditionFunctions = buildConditionFunctions();
  for (const row of actionPriority) {
    const conditionName = row.condition_name;
    const action = row.action;

    if (!conditionFunctions[conditionName]) {
      throw new Error(`condition_name sem funcao: ${conditionName}`);
    }

    if (conditionFunctions[conditionName](context)) {
      return action;
    }
  }

  return "unknown";
}

function classifyPhrase(phrase, patterns, actionPriority) {
  const signals = extractBooleanSignals(phrase, patterns);
  const derived = computeDerivedBooleans(signals);
  const context = { ...signals, ...derived };
  const action = decideAction(context, actionPriority);
  return { ...context, Action: action };
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function renderResult(result) {
  if (!result) {
    dom.result.textContent = "Nenhum resultado";
    return;
  }

  const lines = [];
  lines.push(`Frase: ${result.Phrase}`);
  lines.push(`NormalizedText: ${result.NormalizedText}`);
  lines.push(`IntentText: ${result.IntentText}`);
  lines.push("");
  lines.push(`IsCall: ${result.IsCall}`);
  lines.push(`IsQuestion: ${result.IsQuestion}`);
  lines.push(`IsCommand: ${result.IsCommand}`);
  lines.push(`IsYes: ${result.IsYes}`);
  lines.push(`IsNo: ${result.IsNo}`);
  lines.push(`IsBlocked: ${result.IsBlocked}`);
  lines.push(`IsConfirmation: ${result.IsConfirmation}`);
  lines.push(`IsValidQuestion: ${result.IsValidQuestion}`);
  lines.push(`IsValidCommand: ${result.IsValidCommand}`);
  lines.push(`IsOnlyCall: ${result.IsOnlyCall}`);
  lines.push("");
  lines.push(`Action: ${result.Action}`);

  if (result.Matches && result.Matches.length > 0) {
    lines.push("");
    lines.push("Matches:");
    result.Matches.forEach((match) => {
      lines.push(
        `- ${match.flag} <= '${match.pattern}' [${match.match_type}, ${match.scope}, ${match.source_table}]`
      );
    });
  }

  dom.result.textContent = lines.join("\n");
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) {
    return "n/a";
  }
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(2)} ${units[unitIndex]}`;
}

function formatMetric(value, unit) {
  if (!Number.isFinite(value)) {
    return "n/a";
  }
  return `${value.toFixed(2)} ${unit}`;
}

function renderModelResult(text, label, elapsedMs, cpuMs, process) {
  const lines = [];
  lines.push(`Frase: ${text}`);
  lines.push(`Label: ${label}`);
  lines.push(`Tempo: ${formatMetric(elapsedMs, "ms")}`);
  if (Number.isFinite(cpuMs)) {
    lines.push(`CPU (processo): ${formatMetric(cpuMs, "ms")}`);
  }
  if (process) {
    lines.push(`RAM (RSS): ${formatMetric(process.rss_mb, "MB")}`);
    lines.push(`RAM (VMS): ${formatMetric(process.vms_mb, "MB")}`);
    lines.push(`CPU %: ${formatMetric(process.cpu_percent, "%")}`);
  }
  dom.result.textContent = lines.join("\n");
}

function renderMetricsResult(metrics) {
  const lines = [];
  lines.push(`Uptime: ${formatMetric(metrics.uptime_s, "s")}`);
  lines.push(`Modelo: ${metrics.model_path}`);
  lines.push(`Tamanho modelo: ${formatBytes(metrics.model_bytes)}`);
  lines.push(`RAM (RSS): ${formatMetric(metrics.process?.rss_mb, "MB")}`);
  lines.push(`RAM (VMS): ${formatMetric(metrics.process?.vms_mb, "MB")}`);
  lines.push(`CPU %: ${formatMetric(metrics.process?.cpu_percent, "%")}`);
  lines.push(`Psutil: ${metrics.process?.psutil_available ? "sim" : "nao"}`);
  dom.result.textContent = lines.join("\n");
}

async function pingBackend() {
  dom.modelStatus.textContent = "Backend: testando...";
  const response = await fetch(`${BACKEND_URL}/health`);
  if (!response.ok) {
    throw new Error(`Falha no backend: ${response.status}`);
  }
  dom.modelStatus.textContent = "Backend: ok";
}

async function classifyWithModel(text) {
  const response = await fetch(`${BACKEND_URL}/predict`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || `Erro ${response.status}`);
  }

  const data = await response.json();
  renderModelResult(
    text,
    data.label ?? "unknown",
    data.elapsed_ms ?? 0,
    data.cpu_ms,
    data.process
  );
}

async function fetchMetrics() {
  const response = await fetch(`${BACKEND_URL}/metrics`);
  if (!response.ok) {
    throw new Error(`Falha nas metricas: ${response.status}`);
  }
  return response.json();
}

async function refreshClassifier() {
  dbState.patterns = await loadDetectionPatterns();
  dbState.actionPriority = await loadActionPriority();
}

async function ensureReady() {
  if (!dbState.db) {
    dbState.db = await openDb();
  }

  await refreshClassifier();
}

function updateStatus(message) {
  dom.dbStatus.textContent = message;
}

function setRecordingState(active) {
  dom.startBtn.disabled = active;
  dom.stopBtn.disabled = !active;
  dom.recStatus.textContent = active ? "Mic: gravando" : "Mic: parado";
}

function setupSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    dom.recStatus.textContent = "Mic: Speech API indisponivel";
    dom.startBtn.disabled = true;
    return null;
  }

  const recognition = new SpeechRecognition();
  recognition.lang = "pt-BR";
  recognition.continuous = true;
  recognition.interimResults = true;

  recognition.onresult = (event) => {
    let finalTranscript = "";
    let interimTranscript = "";

    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      if (result.isFinal) {
        finalTranscript += result[0].transcript;
      } else {
        interimTranscript += result[0].transcript;
      }
    }

    const combined = `${finalTranscript} ${interimTranscript}`.trim();
    if (combined) {
      dom.transcript.value = combined;
    }

    if (finalTranscript.trim()) {
      handleClassify(finalTranscript.trim());
    }
  };

  recognition.onerror = (event) => {
    dom.recStatus.textContent = `Mic: erro (${event.error})`;
    setRecordingState(false);
  };

  recognition.onend = () => {
    setRecordingState(false);
  };

  return recognition;
}

async function handleClassify(text) {
  try {
    await classifyWithModel(text);
  } catch (error) {
    dom.result.textContent = `Erro: ${error.message}`;
  }
}

let recognition = null;

async function init() {
  dbState.db = await openDb();

  dom.loadCsvBtn.addEventListener("click", async () => {
    try {
      updateStatus("DB: carregando...");
      const counts = await ensureCsvsLoaded();
      await refreshClassifier();
      updateStatus("DB: pronto");
      renderResult({
        Phrase: "CSVs carregados",
        NormalizedText: "",
        IntentText: "",
        IsCall: 0,
        IsQuestion: 0,
        IsCommand: 0,
        IsYes: 0,
        IsNo: 0,
        IsBlocked: 0,
        IsConfirmation: 0,
        IsValidQuestion: 0,
        IsValidCommand: 0,
        IsOnlyCall: 0,
        Action: counts.join(" | "),
        Matches: [],
      });
    } catch (error) {
      updateStatus("DB: erro");
      dom.result.textContent = `Erro ao carregar CSVs: ${error.message}`;
    }
  });

  dom.loadModelBtn.addEventListener("click", async () => {
    try {
      await pingBackend();
    } catch (error) {
      dom.modelStatus.textContent = "Backend: erro";
      dom.result.textContent = `Erro no backend: ${error.message}`;
    }
  });

  dom.metricsBtn.addEventListener("click", async () => {
    try {
      dom.metricsStatus.textContent = "Metricas: carregando...";
      const metrics = await fetchMetrics();
      dom.metricsStatus.textContent = "Metricas: ok";
      renderMetricsResult(metrics);
    } catch (error) {
      dom.metricsStatus.textContent = "Metricas: erro";
      dom.result.textContent = `Erro nas metricas: ${error.message}`;
    }
  });

  recognition = setupSpeechRecognition();

  dom.startBtn.addEventListener("click", () => {
    if (!recognition) {
      return;
    }
    recognition.start();
    setRecordingState(true);
  });

  dom.stopBtn.addEventListener("click", () => {
    if (!recognition) {
      return;
    }
    recognition.stop();
    setRecordingState(false);
  });

  dom.classifyBtn.addEventListener("click", () => {
    const text = dom.transcript.value.trim();
    if (!text) {
      dom.result.textContent = "Digite ou fale algo antes de classificar.";
      return;
    }
    handleClassify(text);
  });
}

init();
