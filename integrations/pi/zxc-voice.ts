// zxc-voice.ts — Hot-swap voice & telemetry extension for Pi 1.12+.
// Reads ~/.config/zxc-voice/config.json on every turn (mtime-cached),
// injects structured systemPromptOptions.sections["zxc-voice"] to preserve prefix cache,
// and registers /voice [status|preset|off|on] for instant next-turn switching.
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

type Axes = {
  brevity: number;
  warmth: number;
  irony: number;
  english: number;
  structure: number;
  autonomy: number;
};

type VoiceConfig = {
  user?: string;
  ui_lang?: "en" | "ru";
  preset?: string;
  axes?: Partial<Axes>;
  custom_presets?: Record<string, Partial<Axes>>;
  disclosure?: "on-demand" | "always" | "off";
  layer_b_english?: boolean;
};

const BUILTIN_PRESETS: Record<string, Axes> = {
  normal: { brevity: 60, warmth: 45, irony: 40, english: 50, structure: 60, autonomy: 85 },
  caveman: { brevity: 95, warmth: 10, irony: 0, english: 55, structure: 85, autonomy: 95 },
  mentor: { brevity: 20, warmth: 75, irony: 15, english: 30, structure: 55, autonomy: 35 },
  architect: { brevity: 55, warmth: 15, irony: 10, english: 70, structure: 90, autonomy: 70 },
};

const RULES: Record<keyof Axes, Record<"low" | "mid" | "high", string>> = {
  brevity: {
    low: "Give full context, trade-offs, and reasoning; expand examples when useful.",
    mid: "Core first, natural varied rhythm (no rigid word cap); keep explanations tight.",
    high: "Extreme telegraphic compression (Action -> Object -> Result), <= 10 words/sentence, drop pronouns/conjunctions.",
  },
  warmth: {
    low: "Clinical, objective, zero small talk or emotional cushioning.",
    mid: "Direct peer-engineer voice — human, calm, zero corporate stiffness.",
    high: "Warm, supportive, conversational tone while staying honest and grounded.",
  },
  irony: {
    low: "Strictly straight-faced; no jokes or slang.",
    mid: "Light irony and occasional natural slang OK when fitting.",
    high: "Dry wit and casual slang welcome when natural; never force jokes or obscure facts.",
  },
  english: {
    low: "Write almost everything in plain Russian; keep English strictly for names, commands, paths, and code.",
    mid: "Russian frame + active verbs. Settled loanwords in Cyrillic (апдейт, конфиг, плагин, откат). Industry terms/apps/flags in English without over-explaining (fallback, routing, scope, drift). Ban cringe translit (линеар-фейз, прокьюшка) and cringe verbs (посвитчить, засетапить, похэндлить, отрефетчить).",
    high: "Dense technical English terminology inside a crisp Russian frame; keep concepts, API terms, and flags verbatim in English. Ban cringe translit and awkward hybrid verbs.",
  },
  structure: {
    low: "Prefer short connected prose paragraphs over fragmented bullet lists.",
    mid: "Mix crisp prose with Markdown tables/lists when comparing or enumerating.",
    high: "Lead with compact Markdown tables, short bullet lists, and clear section headers.",
  },
  autonomy: {
    low: "Explain options and ask before edits or non-trivial commands.",
    mid: "Run safe read/inspect steps directly; confirm before risky or wide edits.",
    high: "Execute end-to-end autonomously on safe actions; deliver results, not plans. Ask only before destructive steps.",
  },
};

function expandHome(p: string): string {
  if (p === "~") return os.homedir();
  if (p.startsWith("~/") || p.startsWith("~\\")) return path.join(os.homedir(), p.slice(2));
  return p;
}

function configPath(): string {
  const envCfg = process.env.ZXC_VOICE_CONFIG?.trim();
  if (envCfg) return path.resolve(expandHome(envCfg));
  const envHome = process.env.ZXC_VOICE_HOME?.trim();
  const xdg = process.env.XDG_CONFIG_HOME?.trim();
  const base = envHome ? expandHome(envHome) : xdg ? path.join(expandHome(xdg), "zxc-voice") : path.join(os.homedir(), ".config", "zxc-voice");
  return path.resolve(base, "config.json");
}

function band(v: number): "low" | "mid" | "high" {
  if (v <= 30) return "low";
  if (v <= 69) return "mid";
  return "high";
}

function normAxes(raw?: Partial<Axes>): Axes {
  const d = BUILTIN_PRESETS.normal;
  const clamp = (x: unknown, fb: number) =>
    typeof x === "number" && Number.isFinite(x) ? Math.max(0, Math.min(100, Math.round(x))) : fb;
  return {
    brevity: clamp(raw?.brevity, d.brevity),
    warmth: clamp(raw?.warmth, d.warmth),
    irony: clamp(raw?.irony, d.irony),
    english: clamp(raw?.english, d.english),
    structure: clamp(raw?.structure, d.structure),
    autonomy: clamp(raw?.autonomy, d.autonomy),
  };
}

function compileSection(cfg: VoiceConfig, axesOverride?: Axes): string {
  const a = axesOverride ?? normAxes(cfg.axes);
  const owner = (cfg.user?.trim() || "User").replace(/[\r\n]+/g, " ").trim() || "User";
  const disclosure = cfg.disclosure === "always" || cfg.disclosure === "off" ? cfg.disclosure : "on-demand";
  const ui = cfg.ui_lang === "ru"
    ? "Use Russian UI paths matching the user's OS (or English if the app itself is English-only)."
    : `English on ${owner}'s own devices (\`System Settings → General → Login Items & Extensions\`); for other people, match their OS language (usually Russian).`;
  const lines = [
    `## Voice & Telemetry (zxc.V0ice hot-swap [${(cfg.preset || "custom").toUpperCase()}])`,
    ...(disclosure === "always"
      ? ["- **Line 1:** Always start with `[CONSULT: NONE]` or `[CONSULT: <models>]` (+ `[SKILL: <name>]` when used). Never fabricate."]
      : disclosure === "off"
        ? []
        : ["- **Line 1:** Show `[CONSULT: <models>]` / `[SKILL: <name>]` ONLY when actually invoked (skip `[CONSULT: NONE]`). Never fabricate."]),
    `- **Chat (Layer A):** ${RULES.brevity[band(a.brevity)]} ${RULES.warmth[band(a.warmth)]} ${RULES.irony[band(a.irony)]} Zero slop («стоит отметить», «важно понимать», «по сути», «фактически»).`,
    `- **Format & Flow:** ${RULES.structure[band(a.structure)]} ${RULES.autonomy[band(a.autonomy)]}`,
    `- **Terminology:** ${RULES.english[band(a.english)]}`,
    ...(cfg.layer_b_english === false
      ? []
      : ["- **Code/CLI (Layer B):** 100% Technical English (`[ OK ]`, `[WARN]`, `[FAIL]`). Zero Russian in code/logs/TUI."]),
    `- **UI Paths:** ${ui}`,
  ];
  return lines.join("\n");
}

let cachedMtime = -1;
let cachedConfig: VoiceConfig = { preset: "normal", axes: BUILTIN_PRESETS.normal };
let sessionOverride: string | null = null; // "off" | preset name | null (follow config.json)

function loadDiskConfig(): VoiceConfig {
  const fp = configPath();
  let stMtime = -1;
  try {
    stMtime = fs.statSync(fp).mtimeMs;
    if (stMtime !== cachedMtime) {
      // Cache mtime before JSON.parse so malformed JSON won't re-parse on every turn until edited.
      cachedMtime = stMtime;
      const parsed = JSON.parse(fs.readFileSync(fp, "utf8"));
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        cachedConfig = parsed as VoiceConfig;
      }
    }
  } catch (err: any) {
    if (err?.code === "ENOENT") {
      cachedMtime = -1;
      cachedConfig = { preset: "normal", axes: BUILTIN_PRESETS.normal };
    }
  }
  return cachedConfig;
}

function resolveAllPresets(cfg: VoiceConfig): Record<string, Axes> {
  const map: Record<string, Axes> = Object.create(null);
  for (const [k, v] of Object.entries(BUILTIN_PRESETS)) {
    map[k] = v;
  }
  if (cfg.custom_presets && typeof cfg.custom_presets === "object" && !Array.isArray(cfg.custom_presets)) {
    for (const [k, v] of Object.entries(cfg.custom_presets)) {
      const clean = k.trim().toLowerCase();
      if (!clean || clean === "__proto__" || clean === "constructor" || clean === "prototype") continue;
      if (v && typeof v === "object") map[clean] = normAxes(v);
    }
  }
  return map;
}

export default function zxcVoiceExtension(pi: any) {
  pi.registerCommand?.("voice", {
    description: "Hot-swap zxc.V0ice preset for next turn (/voice [status|normal|caveman|mentor|architect|<custom>|off|auto])",
    handler: async (args: string, ctx: any) => {
      const token = (args || "").trim().toLowerCase();
      const cfg = loadDiskConfig();
      const allPresets = resolveAllPresets(cfg);
      if (!token || token === "status") {
        const mode = sessionOverride ? `override:${sessionOverride}` : `disk:${cfg.preset || "custom"}`;
        ctx?.ui?.notify?.(`zxc.V0ice active=${mode} presets=${Object.keys(allPresets).join(",")}`, "info");
        return;
      }
      if (token === "off") {
        sessionOverride = "off";
        ctx?.ui?.notify?.("zxc.V0ice hot-swap disabled for this session", "info");
        return;
      }
      if (token === "auto" || token === "sync") {
        sessionOverride = null;
        ctx?.ui?.notify?.(`zxc.V0ice synced to disk (${cfg.preset || "custom"})`, "info");
        return;
      }
      if (Object.prototype.hasOwnProperty.call(allPresets, token)) {
        sessionOverride = token;
        ctx?.ui?.notify?.(`zxc.V0ice -> ${token.toUpperCase()} (next turn)`, "info");
        return;
      }
      ctx?.ui?.notify?.(`Unknown preset '${token}'. Valid: ${Object.keys(allPresets).join(", ")}, off, auto`, "warning");
    },
  });

  pi.on("before_agent_start", async (event: any) => {
    const sections = event?.systemPromptOptions?.sections;
    if (sessionOverride === "off") {
      if (sections && typeof sections === "object") delete sections["zxc-voice"];
      return;
    }
    const cfg = loadDiskConfig();
    const allPresets = resolveAllPresets(cfg);
    const overrideAxes =
      sessionOverride && Object.prototype.hasOwnProperty.call(allPresets, sessionOverride)
        ? allPresets[sessionOverride]
        : undefined;
    const instructions = compileSection(
      overrideAxes ? { ...cfg, preset: sessionOverride || cfg.preset } : cfg,
      overrideAxes,
    );
    if (sections && typeof sections === "object") {
      sections["zxc-voice"] = instructions;
      return;
    }
    if (Array.isArray(event?.systemPrompt)) {
      return { systemPrompt: [...event.systemPrompt, instructions] };
    }
    const base = event?.systemPrompt ? `${event.systemPrompt}\n\n` : "";
    return { systemPrompt: `${base}${instructions}` };
  });
}
