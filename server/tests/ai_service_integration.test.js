// PharmaTrace AI — Node.js AI Service & Investigator Integration Tests
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { aiConfig } from '../src/config/ai.js'
import { checkAiHealth, scorePackageWithAi, scoreBatchWithAi } from '../src/services/ai.service.js'
import { env } from '../src/config/env.js'
import mysql from 'mysql2/promise'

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

test('migration 029 and 030 enforce schema and immutability triggers on pharmatrace_ai_test', async () => {
  const mig029 = path.resolve(__dirname, '../src/database/migrations/029_create_ai_risk_assessments.sql')
  const mig030 = path.resolve(__dirname, '../src/database/migrations/030_protect_ai_risk_assessments.sql')
  assert.ok(fs.existsSync(mig029), 'Migration 029 SQL file must exist')
  assert.ok(fs.existsSync(mig030), 'Migration 030 SQL file must exist')
  assert.equal(env.MIGRATION_DB_NAME, 'pharmatrace_ai_test')

  const conn = await mysql.createConnection({
    host: env.MIGRATION_DB_HOST,
    port: env.MIGRATION_DB_PORT,
    user: env.MIGRATION_DB_USER,
    password: env.MIGRATION_DB_PASSWORD,
    database: env.MIGRATION_DB_NAME
  })

  try {
    const [dbRow] = await conn.query('SELECT DATABASE() AS db_name, VERSION() AS db_version')
    assert.equal(dbRow[0].db_name, 'pharmatrace_ai_test')

    const testId = `ai-trig-test-${Date.now()}`
    await conn.execute(
      `INSERT INTO ai_risk_assessments (
        id, entity_type, entity_id, package_serial,
        risk_score, raw_probability, baseline_risk_score, risk_level,
        is_anomalous_pattern, model_name, model_version
      ) VALUES (?, 'package', ?, ?, 42, 0.4200, 15, 'MEDIUM', 0, 'graph_enhanced_hybrid', '1.0.0')`,
      [testId, 'SN-TRIG-TEST', 'SN-TRIG-TEST']
    )

    await assert.rejects(
      () => conn.execute('UPDATE ai_risk_assessments SET risk_score = 99 WHERE id = ?', [testId]),
      err => /immutable and cannot be updated/i.test(err.message)
    )

    await assert.rejects(
      () => conn.execute('DELETE FROM ai_risk_assessments WHERE id = ?', [testId]),
      err => /immutable and cannot be deleted/i.test(err.message)
    )
  } finally {
    await conn.end()
  }
})
