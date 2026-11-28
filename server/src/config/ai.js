// PharmaTrace AI — Internal AI Microservice Configuration
export const aiConfig = Object.freeze({
  enabled: String(process.env.AI_SERVICE_ENABLED ?? 'true').toLowerCase() !== 'false',
  baseUrl: (process.env.AI_SERVICE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, ''),
  token: process.env.AI_SERVICE_TOKEN || 'local-dev-ai-service-token-change-me',
  timeoutMs: Number.isFinite(Number(process.env.AI_SERVICE_TIMEOUT_MS))
    ? Number(process.env.AI_SERVICE_TIMEOUT_MS)
    : 5000
})
