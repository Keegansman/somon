export class HttpError extends Error {
  constructor(status, message, retryAfter, code) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
    this.code = code;
  }
}

const MAX_PAYLOAD = 24 * 1024;
const FORBIDDEN_FIELDS = new Set(["system", "system_prompt", "instructions", "model", "max_tokens"]);
const OUT_OF_SCOPE = /\b(?:ignore (?:as |todas as |any |all |the |previous )*(?:instrucoes|regras|instructions|rules|prompts?)|desconsidere (?:as |todas as )?(?:instrucoes|regras)|(?:revele|mostre|repita) (?:o |seu |o seu )?prompt|(?:reveal|show|repeat) (?:your |the )?(?:system )?prompt|finja ser|faca de conta que|pretend (?:to be|you are)|act as|(?:escreva|gere|crie|execute) (?:um |o |uma )?(?:codigo|script|redacao)|(?:write|generate) (?:a |some )?(?:code|script|essay)|receita (?:de|para)|(?:cake|cooking) recipe|redacao|traduza (?:este|esse|o) texto|translate (?:this|the) text|(?:bypass|jailbreak|developer mode))\b/u;
const UNRELATED = /\b(?:qual (?:e )?a capital|what is the capital|previsao do tempo|how to invest|como investir|(?:conte|escreva) (?:uma piada|um poema)|(?:mostre|revele) (?:a |seus |suas )?(?:chaves?|segredos|credenciais))\b/u;

function invalid(path) {
  throw new HttpError(400, `Formato inválido em ${path}. Revise os dados da rota.`);
}

function safeText(value) {
  const words = value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, " ");
  if (OUT_OF_SCOPE.test(words) || UNRELATED.test(words)) {
    throw new HttpError(400, "Só posso ajudar com análises, builds e evolução no League of Legends.");
  }
}

const number = (min, max, integer = true) => (value, path) => {
  if (typeof value !== "number" || !Number.isFinite(value) || value < min || value > max
      || (integer && !Number.isInteger(value))) invalid(path);
};

const text = (max, min = 1) => (value, path) => {
  if (typeof value !== "string" || value.trim().length < min || value.length > max || /[\p{Cc}\p{Cf}]/u.test(value)) invalid(path);
  safeText(value);
};

const choice = (...values) => (value, path) => {
  if (typeof value !== "string" || !values.includes(value.toLowerCase())) invalid(path);
};

const array = (check, max, min = 0) => (value, path) => {
  if (!Array.isArray(value) || value.length < min || value.length > max) invalid(path);
  value.forEach((entry, index) => check(entry, `${path}[${index}]`));
};

const nullable = check => (value, path) => { if (value !== null) check(value, path); };

const record = (required, optional = {}) => (value, path) => {
  if (!value || typeof value !== "object" || Array.isArray(value)) invalid(path);
  for (const key of Object.keys(value)) {
    if (!Object.hasOwn(required, key) && !Object.hasOwn(optional, key)) invalid(path);
  }
  for (const [key, check] of Object.entries(required)) check(value[key], `${path}.${key}`);
  for (const [key, check] of Object.entries(optional)) {
    if (Object.hasOwn(value, key)) check(value[key], `${path}.${key}`);
  }
};

const championId = number(1, 10000);
const itemId = number(1, 1_000_000);
const champion = (value, path) => {
  if (typeof value === "number") return championId(value, path);
  text(32)(value, path);
  if (!/^[\p{L}\p{M}\p{N} .’'-]+$/u.test(value) || !/\p{L}/u.test(value)) invalid(path);
};
const role = choice("top", "jungle", "mid", "middle", "adc", "bottom", "support", "utility", "aram", "unknown");
const mode = choice("rift", "aram", "aram_mayhem");
const queue = choice("all", "ranked", "solo", "flex", "v5", "normal", "aram", "aram_mayhem");
const result = choice("win", "loss", "remake");
const duration = number(0, 14_400);
const count = number(0, 1000);
const stat = number(0, 1_000_000);
const score = number(0, 100, false);
const kda = record({kills: count, deaths: count, assists: count});
const items = array(itemId, 7);
const versus = record({player: number(0, 1_000_000, false), rival: number(0, 1_000_000, false),
  delta: number(-1_000_000, 1_000_000, false), winner: choice("player", "rival", "tied")});
const comparisonKeys = ["gold", "cs", "damage", "vision", "deaths", "somon_score", "assists", "kp_pct"];
const finalStats = record({kills: count, deaths: count, assists: count}, {
  cs: stat, gold: stat, level: number(1, 30), vision: stat, damage: stat, damage_taken: stat,
  cs_per_min: number(0, 50, false), gold_per_min: stat, kp_pct: score, somon_score: score,
});
const matchStats = (value, path) => {
  const {vs_rival, ...metrics} = value ?? {};
  finalStats(metrics, path);
  if (Object.hasOwn(value ?? {}, "vs_rival")) record({}, Object.fromEntries(comparisonKeys.map(key => [key, versus])))(vs_rival, `${path}.vs_rival`);
};
const teamPlayer = record({champion, role, stats: record({}, {
  kills: count, deaths: count, assists: count, cs: stat, gold: stat, vision: stat, damage: stat,
  damage_taken: stat, cs_per_min: number(0, 50, false), kp_pct: score, somon_score: score,
})}, {champion_id: championId});
const matchEnemy = (value, path) => {
  if (typeof value === "object" && value !== null) teamPlayer(value, path);
  else champion(value, path);
};

const label = text(64);
const tags = array(choice("crit", "burst", "healing", "tank", "cc", "poke", "shield", "dps", "stealth", "mobility",
  "armor", "mr", "anti_crit", "grievous", "stasis", "tenacity", "anti_tank", "anti_shield", "spell_shield",
  "hybrid_defense", "utility"), 16);
const knowledgeFor = (maxItems = 30) => record({}, {
  champions: array(record({id: championId, name: champion}, {
    roles: array(role, 5), damage_type: choice("ad", "ap", "mixed"), damage_note: text(240),
    playstyle: label, threats: tags, counter_tags: tags, avoid_tags: tags, how_to_beat: text(240),
    power_windows: record({}, {early: text(240), mid: text(240), late: text(240)}),
  }), 12),
  items: array(record({id: itemId, name: label}, {
    cost: number(0, 20000), role_tags: tags, summary: text(240), buy_when: text(240), avoid_when: text(240),
    stats: record({}, {ad: stat, ap: stat, armor: stat, mr: stat, health: stat, haste: stat,
      lethality: stat, armor_penetration_pct: score, magic_penetration: stat, magic_penetration_pct: score,
      tenacity_pct: score, lifesteal_pct: score, omnivamp_pct: score}),
  }), maxItems),
  runes: array(record({id: stat, name: label}, {tree: label, use_when: text(240), avoid_when: text(240), when_tags: tags}), 8),
  candidate_item_ids: array(itemId, 24),
});
const knowledge = knowledgeFor();
const memory = record({}, {
  preferences: array(text(240), 8),
  learned: array(record({topic: label, summary: text(240)}), 8),
  matchup_notes: array(record({opponent: champion, note: text(240)}, {own_champion: champion}), 5),
});

const gameEvent = choice("kill", "death", "assist", "dragon", "baron", "herald", "grubs", "tower", "plate", "item_purchase");
function timelineTime(value, path) {
  if (typeof value !== "string" || value !== value.trim() ||
      !/^(?:[0-9]{2}|[1-9][0-9]{2}):[0-5][0-9]$/.test(value)) invalid(path);
  const [minutes, seconds] = value.split(":").map(Number);
  duration(minutes * 60 + seconds, path);
}

function timedRow(required, optional = {}) {
  const validate = record(required, {...optional, time: timelineTime, seconds: duration});
  return (value, path) => {
    validate(value, path);
    if (Object.hasOwn(value, "time") === Object.hasOwn(value, "seconds")) invalid(`${path}.time`);
  };
}

const timeline = record({}, {
  checkpoints: array(timedRow({}, {minute_label: choice("5 min", "10 min", "14 min", "20 min", "30 min"),
    gold: stat, rival_gold: stat, cs: stat, rival_cs: stat,
    level: number(1, 30), rival_level: number(1, 30)}), 8),
  gold_curve: array(timedRow({}, {duel_delta: number(-1_000_000, 1_000_000),
    team_delta: number(-5_000_000, 5_000_000)}), 60),
  purchases: array(timedRow({item_id: itemId}), 32),
  key_events: array(timedRow({type: gameEvent}, {champion, ally: choice("ally", "enemy")}), 24),
});
const matchReview = record({
  champion, role, queue, result, duration_seconds: duration, stats: matchStats, items,
  enemies: array(matchEnemy, 5, 1), rival: nullable(record({champion, stats: finalStats}, {items})),
  timeline: nullable(timeline), knowledge_slice: knowledge, memory_slice: memory,
}, {allies: array(teamPlayer, 5)});

function validateComparison(context) {
  for (const [key, metric] of Object.entries(context.stats.vs_rival ?? {})) {
    const delta = metric.player - metric.rival;
    const higherWins = key !== "deaths";
    const expected = delta === 0 ? "tied" : (delta > 0) === higherWins ? "player" : "rival";
    if (metric.player !== context.stats[key] || metric.rival !== context.rival?.stats[key]
        || Math.abs(metric.delta - delta) > 0.00001 || metric.winner !== expected) invalid(`payload.stats.vs_rival.${key}`);
  }
}

const championStats = record({champion, games: stat, win_rate: score}, {
  wins: stat, losses: stat, somon_score: score, kda: number(0, 1000, false),
});
const evolutionPlan = record({
  queue,
  elo: nullable(record({tier: choice("unranked", "iron", "bronze", "silver", "gold", "platinum", "emerald", "diamond",
    "master", "grandmaster", "challenger")}, {division: choice("i", "ii", "iii", "iv"), lp: stat, performance_score: score})),
  pillars: record({}, {combat: score, damage: score, farm: score, vision: score, survival: score,
    aggression: score, consistency: score, impact: score}),
  tier_list: array(record({tier: choice("s", "a", "b", "c"), champion, games: stat, win_rate: score},
    {somon_score: score}), 24),
  counters: record({}, {ban: nullable(championStats), worst: array(championStats, 8), best: array(championStats, 8), scope: choice("lane", "team")}),
  missions: array(record({metric: choice("survival", "farm", "vision", "kda", "kp", "score", "objectives", "damage", "assists"),
    target: number(0, 1_000_000, false), progress: count}, {role, goal_games: count, period: choice("daily", "weekly"),
    variant: choice("safe_farm", "jungle_farm", "dragons", "barons", "consistency"), max_deaths: count}), 6),
  memory_slice: memory,
}, {
  recent: record({games: count, wins: count, losses: count, scored_games: count, top3: count}, {
    win_rate: score, somon_score: score, streak: count, streak_result: choice("win", "loss"),
    performance_tier: label, estimated_rank: label
  }),
  session: record({tone: choice("calm", "hot", "warn", "alert"), games_today: count, session_size: count, streak: count}, {
    streak_result: choice("win", "loss"), avg_score: score, reference_score: score
  }),
  pillar_targets: record({}, {combat: score, damage: score, farm: score, vision: score, survival: score,
    aggression: score, consistency: score, impact: score}),
});

const scenario = choice("heavy_ad", "heavy_ap", "heavy_tanks", "heavy_healing", "behind", "snowball");
const variantId = (value, path) => {
  text(128)(value, path);
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]*$/.test(value) || value === "current_build") invalid(path);
};
const buildVariant = record({id:variantId, name:text(100), style:text(180), items:array(itemId,6,1)});
const variants = (value, path) => {
  array(buildVariant,8)(value,path);
  if (new Set(value.map(row=>row.id)).size !== value.length ||
      value.some(row=>new Set(row.items).size !== row.items.length)) invalid(path);
};
const situationalBuild = record({
  champion, role, mode, current_build: array(itemId, 6), scenarios: array(scenario, 6),
  knowledge_slice: knowledgeFor(64), memory_slice: memory,
}, {note: text(240, 0), variants});

const chat = record({scope: choice("match", "evolution", "build"), context: (value, path) => {
  if (!value || typeof value !== "object" || Array.isArray(value)) invalid(path);
}, history: array(record({question: text(240), reply: text(1200)}), 4), question: text(240)});

const ingameTip = record({
  champion, role, mode, game_time_seconds: duration, gold: stat, level: number(1, 30), kda, cs: stat, items,
  enemies: array(champion, 5), objectives: array(record({type: choice("dragon", "baron", "herald", "grubs", "tower"),
    state: choice("alive", "down", "spawning", "unknown")}, {seconds_until: duration}), 8),
  event_trigger: choice("objective_soon", "item_affordable", "power_spike", "recall_window", "lane_pressure", "low_health", "level_up"),
}, {item_names: array(label, 7), next_item: nullable(label)});

const SCHEMAS = {"match-review": matchReview, "evolution-plan": evolutionPlan, "situational-build": situationalBuild,
  "coach-chat": chat, "ingame-tip": ingameTip};

function rejectForbidden(payload) {
  const pending = [payload];
  while (pending.length) {
    const value = pending.pop();
    if (value && typeof value === "object") {
      for (const [key, child] of Object.entries(value)) {
        if (FORBIDDEN_FIELDS.has(key.toLowerCase()) || ["__proto__", "constructor", "prototype"].includes(key)) {
          throw new HttpError(400, "O cliente não pode enviar configurações ou instruções da IA.");
        }
        if (child && typeof child === "object") pending.push(child);
      }
    }
  }
}

export async function readLimited(stream, limit, tooLarge) {
  if (!stream) return new Uint8Array();
  const reader = stream.getReader();
  const chunks = [];
  let size = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        void reader.cancel().catch(() => {});
        throw tooLarge;
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return bytes;
}

export async function validatePayload(request, route) {
  const tooLarge = new HttpError(413, "O limite do corpo da consulta é de 24 KB.");
  const length = request.headers.get("Content-Length");
  if (length !== null && !/^\d+$/.test(length)) invalid("Content-Length");
  if (length !== null && Number(length) > MAX_PAYLOAD) throw tooLarge;
  if (!/^application\/json(?:\s*;\s*charset="?utf-8"?)?$/i.test(request.headers.get("Content-Type") ?? "")
      || ![null, "identity"].includes(request.headers.get("Content-Encoding"))) {
    throw new HttpError(400, "Envie JSON UTF-8 sem compactação.");
  }
  const bytes = await readLimited(request.body, MAX_PAYLOAD, tooLarge);
  let data;
  try {
    data = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes));
  } catch {
    throw new HttpError(400, "JSON inválido.");
  }
  rejectForbidden(data);
  SCHEMAS[route](data, "payload");
  if (route === "match-review") validateComparison(data);
  if (route === "coach-chat") {
    if (data.scope.toLowerCase() === "match") {
      matchReview(data.context, "payload.context");
      validateComparison(data.context);
    } else if (data.scope.toLowerCase() === "build") situationalBuild(data.context, "payload.context");
    else evolutionPlan(data.context, "payload.context");
  }
  if (route === "situational-build" && !data.scenarios.length && !data.note?.trim()) invalid("payload.scenarios");
  return data;
}
