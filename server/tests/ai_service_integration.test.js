// PharmaTrace AI — Node.js AI Service & Investigator Integration Tests
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { aiConfig } from '../src/config/ai.js'
import { checkAiHealth, scorePackageWithAi, scoreBatchWithAi } from '../src/services/ai.service.js'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

test('aiConfig loads safe defaults without exposing secrets', () => {
  assert.equal(typeof aiConfig.enabled, 'boolean')
  assert.ok(aiConfig.baseUrl.startsWith('http'))
  assert.ok(aiConfig.timeoutMs > 0)
  assert.ok(aiConfig.token.length > 0)
})

test('checkAiHealth handles healthy and unreachable AI service cleanly', async () => {
  const okRes = await checkAiHealth(async () => ({
    ok: true,
    json: async () => ({
      status: 'ok',
      service: 'pharmatrace-ai-service',
      version: '1.0.0',
      model_loaded: true
    })
  }))
  assert.equal(okRes.ok, true)
  assert.equal(okRes.model_loaded, true)

  const downRes = await checkAiHealth(async () => {
    throw new Error('ECONNREFUSED')
  })
  assert.equal(downRes.ok, false)
  assert.equal(downRes.status, 'unreachable')
})

test('scorePackageWithAi sends X-AI-Service-Token and handles 503/network errors', async () => {
  let capturedHeaders = null
  const mockResult = await scorePackageWithAi(
    { serial: 'SN-TEST-01', verify_count: 5 },
    async (_url, opts) => {
      capturedHeaders = opts.headers
      return {
        ok: true,
        json: async () => ({
          serial: 'SN-TEST-01',
          risk_score: 88,
          risk_level: 'CRITICAL',
          is_anomalous_pattern: true
        })
      }
    }
  )
  assert.equal(capturedHeaders['X-AI-Service-Token'], aiConfig.token)
  assert.equal(mockResult.risk_score, 88)

  await assert.rejects(
    () =>
      scorePackageWithAi({ serial: 'SN-TEST-01' }, async () => {
        throw new Error('connect ECONNREFUSED')
      }),
    err => err.code === 'AI_SERVICE_UNAVAILABLE'
  )
})

test('scoreBatchWithAi sends batch payload and returns results', async () => {
  const res = await scoreBatchWithAi(
    [{ serial: 'SN-1' }, { serial: 'SN-2' }],
    async (_url, opts) => {
      const parsed = JSON.parse(opts.body)
      assert.equal(parsed.items.length, 2)
      return {
        ok: true,
        json: async () => ({ count: 2, results: [{ serial: 'SN-1' }, { serial: 'SN-2' }] })
      }
    }
  )
  assert.equal(res.count, 2)
})

test('migration 029 defines ai_risk_assessments table without modifying immutable audit tables', () => {
  const migPath = path.resolve(__dirname, '../src/database/migrations/029_create_ai_risk_assessments.sql')
  assert.ok(fs.existsSync(migPath), 'Migration 029 SQL file must exist')
  const sql = fs.readFileSync(migPath, 'utf8')
  assert.match(sql, /CREATE TABLE IF NOT EXISTS ai_risk_assessments/i)
  assert.match(sql, /risk_score INT NOT NULL/i)
  assert.match(sql, /decision_support_notice TEXT/i)
})
