export const TIERS = Object.freeze({
  normal: {daily: 3, cooldown: 15, ingame: null},
  vip: {daily: 20, cooldown: 10, ingame: 90},
  admin: {daily: 150, cooldown: 3, ingame: 15},
});

const DAY = 86_400_000;

function bounded(value, fallback, minimum, maximum) {
  if (typeof value !== "string" || !/^\d{1,5}$/.test(value)) return fallback;
  return Math.max(minimum, Math.min(maximum, Number(value)));
}

export function tierLimits(env, tier) {
  const {daily, cooldown, ingame} = TIERS[tier];
  const prefix = tier.toUpperCase();
  return {
    daily: bounded(env[`${prefix}_DAILY_LIMIT`], daily, 1, daily),
    cooldown: bounded(env[`${prefix}_COOLDOWN_SECONDS`], cooldown, cooldown, 86_400),
    ingame: ingame === null ? null : bounded(env[`${prefix}_INGAME_COOLDOWN_SECONDS`], ingame, ingame, 86_400),
  };
}

export function globalLimit(env) {
  return bounded(env.GLOBAL_DAILY_LIMIT, 400, 1, 10_000);
}

function resetAt(now) {
  return (Math.floor(now / DAY) + 1) * DAY;
}

export function quotaInfo(now, tier = null, limits = null, route = "status", used = null) {
  return {
    tier,
    used_today: used,
    daily_limit: limits?.daily ?? null,
    remaining_today: used === null ? null : Math.max(0, limits.daily - used),
    cooldown_seconds: route === "ingame-tip" ? limits?.ingame ?? null : limits?.cooldown ?? null,
    reset_utc: new Date(resetAt(now)).toISOString(),
  };
}

export class QuotaLedger {
  constructor(ctx, env, clock = Date.now) {
    this.storage = ctx.storage;
    this.sql = ctx.storage.sql;
    this.env = env;
    this.clock = clock;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS daily (
      identity TEXT PRIMARY KEY, day TEXT NOT NULL, used INTEGER NOT NULL
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS cooldowns (
      identity TEXT NOT NULL, route TEXT NOT NULL, until_ms INTEGER NOT NULL,
      PRIMARY KEY (identity, route)
    )`);
  }

  check({tier, identities, route, reserve}) {
    const now = this.clock();
    const day = new Date(now).toISOString().slice(0, 10);
    const limits = tierLimits(this.env, tier);
    const retrySeconds = until => Math.max(1, Math.ceil((until - now) / 1000));
    const status = this.storage.transactionSync(() => {
      const usedFor = identity => this.sql.exec(
        "SELECT used FROM daily WHERE identity = ? AND day = ?", identity, day,
      ).toArray()[0]?.used ?? 0;
      const global = usedFor("global");
      const used = Math.max(...identities.map(usedFor));
      const quota = quotaInfo(now, tier, limits, route, used);
      if (!reserve) return {quota, global_blocked: global >= globalLimit(this.env)};
      if (global >= globalLimit(this.env)) {
        return {quota, blocked: "global", retry_after_seconds: retrySeconds(resetAt(now))};
      }
      if (used >= limits.daily) return {quota, blocked: "daily", retry_after_seconds: retrySeconds(resetAt(now))};
      const until = Math.max(...identities.map(identity => this.sql.exec(
        "SELECT until_ms FROM cooldowns WHERE identity = ? AND route = ?", identity, route,
      ).toArray()[0]?.until_ms ?? 0));
      if (until > now) return {quota, blocked: "cooldown", retry_after_seconds: retrySeconds(until)};

      this.sql.exec("DELETE FROM daily WHERE day <> ?", day);
      this.sql.exec("DELETE FROM cooldowns WHERE until_ms <= ?", now);
      for (const identity of ["global", ...identities]) {
        this.sql.exec(`INSERT INTO daily VALUES (?, ?, 1)
          ON CONFLICT (identity) DO UPDATE SET used = daily.used + 1`, identity, day);
      }
      for (const identity of identities) {
        this.sql.exec(`INSERT INTO cooldowns VALUES (?, ?, ?)
          ON CONFLICT (identity, route) DO UPDATE SET until_ms = excluded.until_ms`,
        identity, route, now + quota.cooldown_seconds * 1000);
      }
      return {quota: quotaInfo(now, tier, limits, route, used + 1), audit: {day, ordinal: global + 1}};
    });
    return status;
  }
}

export async function checkQuota(env, ctx, tier, identities, route, reserve) {
  if (!env.QUOTA_KV || !env.QUOTA_COORDINATOR) throw new Error("Quota bindings unavailable");
  const coordinator = env.QUOTA_COORDINATOR.getByName("somon-ai-quota-v1", {retry: {maxRetries: 0}});
  const {audit, ...status} = await coordinator.check({tier, identities, route, reserve});
  if (audit) {
    // Immutable per-call records, with no IP, installation, access code or payload.
    ctx.waitUntil(env.QUOTA_KV.put(`quota:${audit.day}:${audit.ordinal}`, JSON.stringify({tier, route}), {
      expirationTtl: 172_800,
    }).catch(() => {}));
  }
  return status;
}
