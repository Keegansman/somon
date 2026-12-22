import {checkQuota, globalLimit, quotaInfo, tierLimits} from "./limits.js";
import {generate, providerConfig} from "./provider.js";
import {HttpError, validatePayload} from "./validators.js";

const ROUTES = new Set(["status", "match-review", "evolution-plan", "situational-build", "coach-chat", "ingame-tip"]);
const HASH = /^[a-f0-9]{64}$/i;
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[1-8][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
const VERSION = /^(?:0|[1-9]\d{0,5})\.(?:0|[1-9]\d{0,5})\.(?:0|[1-9]\d{0,5})$/;
const encoder = new TextEncoder();

async function digest(value) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value)));
}

function hex(bytes) {
  return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
}

function equalDigest(a, b) {
  let different = 0;
  for (let index = 0; index < 32; index++) different |= a[index] ^ b[index];
  return Number(different === 0);
}

async function access(env, code) {
  if (code === null) return {tier: "normal"};
  const invalid = new HttpError(401, "Código de acesso inválido ou revogado.");
  if (!/^[!-+\x2d-~]{1,256}$/.test(code)) throw invalid;
  const presented = await digest(code);
  const entries = [env.ADMIN_CODES, env.VIP_CODES].map(list => typeof list === "string"
    ? list.split(",").map(value => value.trim()).filter(Boolean) : []);
  const hashes = await Promise.all(entries.map(list => Promise.all(list.map(digest))));
  const [admin, vip] = hashes.map(list => list.reduce((matched, candidate) => matched | equalDigest(presented, candidate), 0));
  if (!admin && !vip) throw invalid;
  return {tier: admin ? "admin" : "vip", codeHash: hex(presented)};
}

function ipIdentity(ip) {
  if (typeof ip !== "string" || ip.length > 45) return null;
  if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(ip)) {
    const octets = ip.split(".").map(Number);
    return octets.every(value => value <= 255) ? octets.join(".") : null;
  }
  if (!ip.includes(":") || !/^[\da-f:.]+$/i.test(ip)) return null;
  try {
    const canonical = new URL(`https://[${ip}]/`).hostname.slice(1, -1);
    const [left, right] = canonical.split("::");
    const start = left ? left.split(":") : [];
    const end = right ? right.split(":") : [];
    const words = [...start, ...Array(8 - start.length - end.length).fill("0"), ...end].map(word => parseInt(word, 16));
    if (words.slice(0, 5).every(word => word === 0) && words[5] === 0xffff) {
      return [words[6] >> 8, words[6] & 255, words[7] >> 8, words[7] & 255].join(".");
    }
    return `${words.slice(0, 4).map(word => word.toString(16)).join(":")}::/64`;
  } catch {
    return null;
  }
}

async function quotaIdentities(request, install, codeHash) {
  if (codeHash) return [`code:${codeHash}`, `device:${hex(await digest(`${codeHash}:${install}`))}`];
  const ip = ipIdentity(request.headers.get("CF-Connecting-IP"));
  if (!ip) throw new HttpError(400, "Não foi possível confirmar a origem de rede da consulta.");
  const [installHash, ipHash] = await Promise.all([digest(`install:${install}`), digest(`ip:${ip}`)]);
  return [`install:${hex(installHash)}`, `ip:${hex(ipHash)}`];
}

function json(status, value, headers = {}) {
  return Response.json(value, {status, headers: {
    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin",
    ...headers,
  }});
}

const QUOTA_ERRORS = {
  global: [503, "Limite diário global atingido; volta à meia-noite UTC."],
  daily: [429, "Você atingiu seu limite diário. As consultas voltam à meia-noite UTC."],
  cooldown: [429, "Aguarde alguns segundos antes de pedir outra consulta nesta opção."],
};

export function createWorker({fetcher = (...args) => fetch(...args), clock = Date.now} = {}) {
  return {
    async fetch(request, env, ctx) {
      let quota = quotaInfo(clock());
      const headers = {};
      try {
        if (request.headers.has("Origin") || request.headers.has("Sec-Fetch-Site")) {
          throw new HttpError(403, "Abra o SOMON para acessar o Coach IA.");
        }
        const url = new URL(request.url);
        const route = url.pathname.slice(4);
        if (!url.pathname.startsWith("/v1/") || !ROUTES.has(route)) {
          throw new HttpError(404, "Opção do Coach IA não encontrada.");
        }
        const method = route === "status" ? "GET" : "POST";
        if (request.method !== method) {
          headers.Allow = method;
          throw new HttpError(405, "Método inválido para esta opção do Coach IA.");
        }
        if (url.search) throw new HttpError(400, "Envie os dados e o código apenas nos campos esperados.");
        if (request.headers.get("X-Somon-Client") !== "SOMON") {
          throw new HttpError(400, "Cliente SOMON não identificado.");
        }
        const install = request.headers.get("X-Somon-Install-Id") ?? "";
        if (!VERSION.test(request.headers.get("X-Somon-Version") ?? "") || (!HASH.test(install) && !UUID.test(install))) {
          throw new HttpError(400, "Versão ou identificador da instalação inválido.");
        }

        const {tier, codeHash} = await access(env, request.headers.get("X-Somon-Access-Code"));
        const limits = tierLimits(env, tier);
        quota = quotaInfo(clock(), tier, limits, route);
        const enabled = env.AI_ENABLED === "true";
        if (route !== "status" && !enabled) {
          throw new HttpError(503, "O Coach IA está pausado no momento. Tente novamente mais tarde.");
        }
        if (route === "ingame-tip" && limits.ingame === null) {
          throw new HttpError(403, "Dicas durante a partida estão disponíveis para VIP e administrador.");
        }

        const config = providerConfig(env);
        const statusOnly = route === "status";
        const data = statusOnly ? null : await validatePayload(request, route);
        if (!statusOnly && !config.configured) throw new HttpError(503, "O provedor do Coach ainda não foi configurado.");
        const identities = await quotaIdentities(request, install.toLowerCase(), codeHash);
        const status = await checkQuota(env, ctx, tier, identities, route, !statusOnly);
        quota = status.quota;
        if (statusOnly) {
          return json(200, {ok: true, enabled, provider: config.provider, model: config.model, quota,
            available: enabled && config.configured && !status.global_blocked && quota.remaining_today > 0,
            limits: {daily: limits.daily, cooldown_seconds: limits.cooldown,
              ingame_tip: limits.ingame !== null, ingame_cooldown_seconds: limits.ingame, global_daily: globalLimit(env)},
          });
        }
        if (status.blocked) throw new HttpError(...QUOTA_ERRORS[status.blocked], status.retry_after_seconds);
        const response = await generate(route, data, config, env, fetcher);
        return json(200, {ok: true, ...response, quota});
      } catch (reason) {
        const error = reason instanceof HttpError ? reason : new HttpError(503, "O Coach IA está indisponível. Tente novamente em instantes.");
        const response = {ok: false, error: error.message, quota};
        if (error.code !== undefined) response.error_code = error.code;
        if (error.retryAfter !== undefined) {
          response.retry_after_seconds = error.retryAfter;
          headers["Retry-After"] = String(error.retryAfter);
        }
        return json(error.status, response, headers);
      }
    },
  };
}

export default createWorker();
