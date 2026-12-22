import {outputFor, promptFor} from "./prompts.js";
import {HttpError, readLimited} from "./validators.js";

const GEMINI_ROOT = "https://generativelanguage.googleapis.com/v1beta/models/";
const DEFAULT_MODEL = "gemini-2.5-flash";
const MODEL = /^gemini-[a-z0-9][a-z0-9.-]{0,60}$/;
const RETRYABLE = new Set(["gemini_http_500", "gemini_http_502", "gemini_http_503",
  "gemini_response_parse_error", "gemini_empty_response", "gemini_max_tokens", "json_parse_error", "schema_mismatch"]);
const RETRYABLE_FINISH = new Set(["FINISH_REASON_UNSPECIFIED", "OTHER", "MALFORMED_RESPONSE", "CONTINUATION"]);

export function providerConfig(env) {
  const provider = env.AI_PROVIDER ?? "gemini";
  const model = env.GEMINI_MODEL ?? DEFAULT_MODEL;
  if (provider !== "gemini" || typeof model !== "string" || !MODEL.test(model)) {
    throw new HttpError(503, "O provedor do Coach está indisponível no momento.");
  }
  return {provider, model, configured: typeof env.GEMINI_API_KEY === "string" && Boolean(env.GEMINI_API_KEY.trim())};
}

async function invalidRequestDetail(body) {
  try {
    const bytes = await readLimited(body, 8 * 1024, new Error("Gemini error too large"));
    const message = JSON.parse(new TextDecoder().decode(bytes))?.error?.message;
    if (typeof message === "string") {
      if (/response.?json.?schema|response.?schema|schema|constrained decoding/i.test(message)) return "output_schema";
      if (/thinking/i.test(message)) return "thinking_config";
    }
  } catch {
    // Preserve the upstream status even when its error body is unreadable.
  }
  return "invalid_request";
}

async function generateGemini(route, payload, config, env, fetcher) {
  const request = promptFor(route, payload);
  // Flash-Lite already defaults to minimal or disabled thinking. Use the model default.
  const badGateway = (code, detail = {}, retryable = RETRYABLE.has(code)) => {
    console.error("somon_ai_provider_error", {route, model: config.model, error_code: code, ...detail});
    const error = new HttpError(502, "O Gemini não devolveu uma resposta utilizável. Tente novamente mais tarde.", undefined, code);
    error.retryable = retryable;
    return error;
  };
  const started = performance.now();
  const signal = AbortSignal.timeout(route === "ingame-tip" ? 15_000 : 45_000);
  const singleAttempt = async () => {
    const response = await fetcher(`${GEMINI_ROOT}${config.model}:generateContent`, {
      method: "POST",
      headers: {"Content-Type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY},
      body: JSON.stringify(request),
      signal,
      redirect: "error",
    });
    if (!response.ok) {
      if (response.status === 400) {
        throw badGateway("gemini_http_400", {upstream_status: 400, category: await invalidRequestDetail(response.body)});
      }
      void response.body?.cancel().catch(() => {});
      if (response.status === 429) {
        const retry = Number(response.headers.get("Retry-After"));
        throw new HttpError(429, "A cota do Gemini está ocupada. Tente novamente mais tarde.",
          Number.isInteger(retry) && retry > 0 && retry <= 86_400 ? retry : undefined);
      }
      if (response.status === 408 || response.status === 504) {
        throw new HttpError(504, "O Gemini demorou para responder. Tente novamente em instantes.");
      }
      throw badGateway(`gemini_http_${response.status}`, {upstream_status: response.status});
    }
    let result;
    try {
      const bytes = await readLimited(response.body, 128 * 1024, new Error("AI response too large"));
      result = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes));
    } catch (error) {
      if (signal.aborted) throw error;
      throw badGateway("gemini_response_parse_error");
    }
    const candidate = result?.candidates?.[0];
    const blockReason = result?.promptFeedback?.blockReason;
    if ((blockReason && blockReason !== "BLOCK_REASON_UNSPECIFIED")
        || (Array.isArray(candidate?.safetyRatings) && candidate.safetyRatings.some(rating => rating?.blocked === true))) {
      throw badGateway("gemini_incomplete_response", {category: "content_blocked"});
    }
    const parts = candidate?.content?.parts;
    const text = Array.isArray(parts) ? parts.filter(part => !part?.thought && typeof part?.text === "string")
      .map(part => part.text).join("").trim() : "";
    const reason = candidate?.finishReason;
    // Some responses reach the token budget just after completing the JSON.
    const atTokenLimit = reason === "MAX_TOKENS";
    if (atTokenLimit && (!text || request.generationConfig.responseMimeType !== "application/json")) {
      throw badGateway("gemini_max_tokens");
    }
    if (reason && reason !== "STOP" && !atTokenLimit) {
      throw badGateway("gemini_incomplete_response", {}, RETRYABLE_FINISH.has(reason));
    }
    if (!text) throw badGateway("gemini_empty_response");
    let answer;
    try {
      answer = outputFor(route, text, payload);
    } catch (error) {
      const outputError = error instanceof SyntaxError ? "json_parse_error" : "schema_mismatch";
      throw atTokenLimit ? badGateway("gemini_max_tokens", {output_error: outputError}) : badGateway(outputError);
    }
    const servedModel = typeof result.modelVersion === "string" && MODEL.test(result.modelVersion)
      ? result.modelVersion : config.model;
    return {...answer, elapsed_seconds: Math.round(performance.now() - started) / 1000,
      model: servedModel, provider: config.provider};
  };
  // Quota is reserved by the gateway before generation; both attempts share this deadline.
  for (let attempt = 0; ; attempt++) {
    try {
      signal.throwIfAborted();
      const answer = await singleAttempt();
      signal.throwIfAborted();
      return answer;
    } catch (error) {
      if (signal.aborted || error?.name === "TimeoutError") {
        throw new HttpError(504, "O Gemini demorou para responder. Tente novamente em instantes.");
      }
      if (error instanceof HttpError) {
        if (attempt === 0 && error.retryable === true) continue;
        throw error;
      }
      throw badGateway("gemini_transport_error");
    }
  }
}

const PROVIDERS = {gemini: generateGemini};

export function generate(route, payload, config, env, fetcher) {
  return PROVIDERS[config.provider](route, payload, config, env, fetcher);
}
