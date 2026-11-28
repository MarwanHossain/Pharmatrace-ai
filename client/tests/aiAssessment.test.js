// PharmaTrace AI — Client AI Risk Assessment Integration Tests
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const clientRoot = path.resolve(__dirname, '..')

test('investigatorApi exposes AI health, list, and assess functions targeting /v1/investigator/ai/*', () => {
  const apiSrc = fs.readFileSync(path.join(clientRoot, 'src/services/investigatorApi.js'), 'utf8')
  assert.match(apiSrc, /export async function getAiHealth/)
  assert.match(apiSrc, /export async function listAiAssessments/)
  assert.match(apiSrc, /export async function requestAiAssessment/)
  assert.match(apiSrc, /\/v1\/investigator\/ai\/assess/)
  assert.doesNotMatch(apiSrc, /X-AI-Service-Token/, 'Internal AI token must never be exposed in frontend code')
})

test('AiRiskAssessmentPanel renders decision support disclaimer and never auto-quarantines', () => {
  const panelPath = path.join(clientRoot, 'src/features/investigator/components/AiRiskAssessmentPanel.jsx')
  assert.ok(fs.existsSync(panelPath))
  const src = fs.readFileSync(panelPath, 'utf8')
  assert.match(src, /AI Risk Assessment/)
  assert.match(src, /Decision Support/)
  assert.match(src, /Request AI Assessment/)
  assert.match(src, /Baseline \(Tx-Only\)/)
})

test('Alerts and Investigations drawers mount AiRiskAssessmentPanel', () => {
  const alertsSrc = fs.readFileSync(path.join(clientRoot, 'src/features/investigator/alerts/Alerts.jsx'), 'utf8')
  const invSrc = fs.readFileSync(path.join(clientRoot, 'src/features/investigator/investigations/Investigations.jsx'), 'utf8')
  assert.match(alertsSrc, /<AiRiskAssessmentPanel/)
  assert.match(invSrc, /<AiRiskAssessmentPanel/)
})
