// PharmaTrace AI — Internal Client for FastAPI AI Microservice
// Browser clients never call FastAPI directly; all requests are proxied and authenticated server-side.
import { aiConfig } from '../config/ai.js'
import { logger } from '../utils/logger.js'

async function fetchWithTimeout(url, options = {}, timeoutMs = aiConfig.timeoutMs) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    return await fetch(url, {
      ...options,
      signal: controller.signal
    })
  } finally {
    clearTimeout(timer)
  }
}

export async function checkAiHealth(fetchImpl = fetchWithTimeout) {
  if (!aiConfig.enabled) {
    return { ok: false, status: 'disabled', model_loaded: false }
  }
  try {
    const res = await fetchImpl(`${aiConfig.baseUrl}/api/v1/health`, { method: 'GET' })
    if (!res.ok) {
      return { ok: false, status: 'unhealthy', httpStatus: res.status, model_loaded: false }
    }
    const body = await res.json()
    return {
      ok: body.status === 'ok',
      status: body.status || 'unknown',
      service: body.service,
      version: body.version,
      model_loaded: Boolean(body.model_loaded)
    }
  } catch (err) {
    logger.warn('AI service health check failed', { error: err.message })
    return {
      ok: false,
      status: 'unreachable',
      model_loaded: false,
      message: 'AI microservice is currently unreachable.'
    }
  }
}

export async function scorePackageWithAi(payload, fetchImpl = fetchWithTimeout) {
  if (!aiConfig.enabled) {
    const err = new Error('AI_SERVICE_DISABLED: AI scoring is disabled by configuration.')
    err.code = 'AI_SERVICE_UNAVAILABLE'
    throw err
  }

  let res
  try {
    res = await fetchImpl(`${aiConfig.baseUrl}/api/v1/score`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-AI-Service-Token': aiConfig.token
      },
      body: JSON.stringify(payload)
    })
  } catch (err) {
    logger.error('Failed to reach AI scoring microservice', { error: err.message })
    const unavailable = new Error('AI_SERVICE_UNAVAILABLE: Could not connect to internal AI scoring service.')
    unavailable.code = 'AI_SERVICE_UNAVAILABLE'
    throw unavailable
  }

  if (!res.ok) {
    const text = await res.text().catch(() => '')
    logger.error('AI scoring microservice returned error', { status: res.status, body: text })
    const err = new Error(`AI_SERVICE_ERROR: AI service returned HTTP ${res.status}`)
    err.code = res.status === 401 ? 'AI_SERVICE_AUTH_ERROR' : 'AI_SERVICE_UNAVAILABLE'
    throw err
  }

  return res.json()
}

export async function scoreBatchWithAi(items, fetchImpl = fetchWithTimeout) {
  if (!aiConfig.enabled) {
    const err = new Error('AI_SERVICE_DISABLED: AI scoring is disabled by configuration.')
    err.code = 'AI_SERVICE_UNAVAILABLE'
    throw err
  }

  let res
  try {
    res = await fetchImpl(`${aiConfig.baseUrl}/api/v1/score/batch`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-AI-Service-Token': aiConfig.token
      },
      body: JSON.stringify({ items })
    })
  } catch (err) {
    const unavailable = new Error('AI_SERVICE_UNAVAILABLE: Could not connect to internal AI scoring service.')
    unavailable.code = 'AI_SERVICE_UNAVAILABLE'
    throw unavailable
  }

  if (!res.ok) {
    const err = new Error(`AI_SERVICE_ERROR: AI service returned HTTP ${res.status}`)
    err.code = 'AI_SERVICE_UNAVAILABLE'
    throw err
  }

  return res.json()
}
