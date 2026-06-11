import Vue from 'vue'

const apiBase = `${window.location.protocol}//${window.location.hostname}:8000`
const state = new Vue({
  data: {
    snapshot: null,
    mode: 'connecting',
    backendAvailable: false,
    loading: false,
    error: '',
    lastRun: null,
    currentStage: '',
    playbackTimer: null,
    execution: {
      playing: false,
      currentSecond: 0,
      currentTimeS: 0,
      durationS: 0,
      stageSchedule: [],
      stepSchedule: [],
      traceEvents: [],
      currentWindowBySecond: {},
      riskFirstSeenTimeS: {},
      forecastFirstSeenTimeS: {},
      windowStates: [],
      windowRisks: []
    },
    options: {
      tasks: [],
      regions: []
    }
  }
}).$data

async function request (path, options) {
  const response = await fetch(`${apiBase}${path}`, options)
  const payload = await response.json()
  if (!response.ok) {
    const detail = payload.detail || '请求失败'
    if (Array.isArray(detail)) {
      throw new Error(detail.map(item => item.msg || '输入参数不合法').join('；'))
    }
    throw new Error(typeof detail === 'string' ? detail : `${detail.stage || '流水线'}：${detail.message || '执行失败'}`)
  }
  return payload
}

async function refreshSnapshot () {
  state.loading = true
  state.error = ''
  try {
    const payload = await request('/api/snapshot')
    state.snapshot = payload.snapshot
    loadExecution(payload.snapshot)
    state.mode = 'online'
    state.backendAvailable = true
  } catch (error) {
    state.error = error.message
    throw error
  } finally {
    state.loading = false
  }
}

async function refreshHealth () {
  const payload = await request('/api/health')
  state.backendAvailable = true
  state.currentStage = payload.current_stage || ''
  return payload
}

async function refreshOptions () {
  const payload = await request('/api/options')
  state.options = payload
}

async function runPipeline (params) {
  state.loading = true
  state.error = ''
  let healthTimer
  try {
    healthTimer = window.setInterval(() => refreshHealth().catch(() => {}), 600)
    const payload = await request('/api/pipeline/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params)
    })
    state.snapshot = payload.snapshot
    state.lastRun = payload.run
    loadExecution(payload.snapshot)
    startExecutionPlayback()
    state.mode = 'online'
    state.backendAvailable = true
  } catch (error) {
    state.error = error.message
    throw error
  } finally {
    window.clearInterval(healthTimer)
    state.currentStage = ''
    state.loading = false
  }
}

function loadExecution (snapshot) {
  const execution = snapshot && snapshot.execution ? snapshot.execution : {}
  stopExecutionPlayback()
  state.execution.windowStates = execution.windowStates || []
  state.execution.windowRisks = execution.windowRisks || []
  state.execution.durationS = execution.durationS || 0
  state.execution.stageSchedule = execution.stageSchedule || []
  state.execution.stepSchedule = execution.stepSchedule || []
  state.execution.traceEvents = execution.traceEvents || []
  state.execution.currentWindowBySecond = execution.currentWindowBySecond || {}
  state.execution.riskFirstSeenTimeS = execution.riskFirstSeenTimeS || {}
  state.execution.forecastFirstSeenTimeS = execution.forecastFirstSeenTimeS || {}
  state.execution.currentSecond = 0
  state.execution.currentTimeS = 0
  state.execution.playing = false
}

function currentExecutionWindow () {
  const index = currentRiskWindowIndex()
  return index === null ? null : state.execution.windowStates[index] || null
}

function currentExecutionRisk () {
  const index = currentRiskWindowIndex()
  return index === null ? null : state.execution.windowRisks[index] || null
}

function currentRiskWindowIndex () {
  const raw = state.execution.currentWindowBySecond[String(Math.floor(state.execution.currentTimeS || state.execution.currentSecond || 0))]
  return raw === undefined || raw === null ? null : Number(raw)
}

function currentStage () {
  const second = state.execution.currentTimeS || state.execution.currentSecond
  return state.execution.stageSchedule.find(item => second >= item.startSecond && second < item.endSecond) ||
    state.execution.stageSchedule[state.execution.stageSchedule.length - 1] ||
    null
}

function currentStep () {
  const second = state.execution.currentTimeS || state.execution.currentSecond
  return state.execution.stepSchedule.find(item => second >= item.startSecond && second < item.endSecond) ||
    state.execution.stepSchedule[state.execution.stepSchedule.length - 1] ||
    null
}

function stopExecutionPlayback () {
  if (state.playbackTimer) {
    window.clearInterval(state.playbackTimer)
    state.playbackTimer = null
  }
  state.execution.playing = false
}

function startExecutionPlayback () {
  stopExecutionPlayback()
  if (!state.execution.durationS) return
  if (state.execution.currentTimeS >= state.execution.durationS) {
    state.execution.currentSecond = 0
    state.execution.currentTimeS = 0
  }
  state.execution.playing = true
  state.playbackTimer = window.setInterval(() => {
    if (state.execution.currentTimeS >= state.execution.durationS) {
      stopExecutionPlayback()
      return
    }
    const nextTime = Math.min(state.execution.durationS, Number((state.execution.currentTimeS + 0.05).toFixed(2)))
    state.execution.currentTimeS = nextTime
    state.execution.currentSecond = Math.floor(nextTime)
  }, 50)
}

function setExecutionSecond (second) {
  const max = state.execution.durationS || 0
  const nextTime = Math.max(0, Math.min(Number(second) || 0, max))
  state.execution.currentTimeS = nextTime
  state.execution.currentSecond = Math.floor(nextTime)
}

async function initialize () {
  state.mode = 'connecting'
  state.error = ''
  try {
    await refreshHealth()
    await refreshOptions()
  } catch (error) {
    state.backendAvailable = false
    state.mode = 'unavailable'
    state.snapshot = null
    state.error = error.message
    return
  }
  try {
    await refreshSnapshot()
  } catch (error) {
    state.mode = 'online'
    state.snapshot = null
    state.error = error.message
  }
}

export default {
  state,
  initialize,
  refreshSnapshot,
  runPipeline,
  startExecutionPlayback,
  stopExecutionPlayback,
  setExecutionSecond,
  currentExecutionWindow,
  currentExecutionRisk,
  currentRiskWindowIndex,
  currentStage,
  currentStep
}
