<template>
  <div class="page">
    <div class="page-heading">
      <div><span>POINT 02</span><h2>红蓝无人作战时序知识图谱</h2></div>
      <p>根据任务执行阶段，构建事件顺序、红蓝行动、状态变化和候选节点关系。</p>
    </div>

    <TechPanel title="任务阶段时间轴" subtitle="点击事件查看候选节点">
      <div class="point2-timeline-grid">
        <div class="timeline-scroll">
          <div class="timeline timeline--lanes" :style="{ height: timelineHeight + 'px' }">
            <div v-for="tick in timelineTicks" :key="tick" class="timeline-tick" :style="{ left: tick / timelineScale * 100 + '%' }">
              <i></i><span>{{ tick }} s</span>
            </div>
            <button
              v-for="event in timelineEvents"
              :key="event.step"
              :class="['timeline-bar', { active: event.step === selected.step }]"
              :style="{ left: event.start / timelineScale * 100 + '%', width: Math.max((event.end - event.start) / timelineScale * 100, 7) + '%', top: (event.lane * 106 + 30) + 'px' }"
              @click="selectedStepId = event.step">
              <b>{{ event.stageName }}</b><span>{{ event.label }}</span><small>{{ event.timeMarker }}</small>
            </button>
            <div
              v-for="stage in timelineStageBands"
              :key="stage.name"
              class="timeline-stage-band"
              :style="{ left: stage.start / timelineScale * 100 + '%', width: Math.max((stage.end - stage.start) / timelineScale * 100, 7) + '%' }">
              <b>{{ stage.name }}</b>
              <span>{{ stage.range }}</span>
            </div>
          </div>
        </div>
        <div class="playback-panel timeline-playback-panel">
          <div class="playback-status">
            <span>{{ currentPlaybackStage.label || '阶段未开始' }}</span>
            <h3>{{ currentPlaybackEvent.label || selected.label }}</h3>
            <p>{{ currentPlaybackEvent.timeMarker || selected.timeMarker }} / {{ currentPlaybackEvent.actionType || selected.actionType }}</p>
          </div>
          <div class="playback-controls">
            <button @click="togglePlayback">作战任务开始</button>
            <input
              type="range"
              min="0"
              :max="execution.durationS || 0"
              step="0.1"
              :value="execution.currentTimeS"
              @input="setPlaybackTime($event.target.value)" />
            <b>{{ playbackClock }}</b>
          </div>
          <div class="playback-state">
            <b v-for="item in playbackStateChanges" :key="item.id">{{ item.description }}</b>
            <span v-if="!playbackStateChanges.length">暂无状态变化</span>
          </div>
        </div>
      </div>
    </TechPanel>

    <div class="point2-kg-grid">
      <TechPanel title="无人作战时序知识图谱" subtitle="事件主链 / 执行候选 / 目标候选">
        <TemporalKnowledgeGraphChart :graph="graphStats" :selected-step="selected.step" @select-step="selectedStepId = $event" />
        <div class="kg-stat-grid">
          <span>图谱实体 <b>{{ graphStats.visibleNodeCount }}</b></span>
          <span>图谱关系 <b>{{ graphStats.visibleRelationCount }}</b></span>
          <span>时序四元组 <b>{{ graphStats.quadCount }}</b></span>
          <span>候选节点 <b>{{ graphStats.candidateNodeCount }}</b></span>
          <span>时间 <b>{{ graphStats.timeNodeCount }}</b></span>
          <span>状态节点 <b>{{ graphStats.stateNodeCount }}</b></span>
        </div>
      </TechPanel>
      <TechPanel title="作战行动阶段详情" :subtitle="selected.stageName">
        <div class="detail-card">
          <h3>{{ selected.label }}</h3>
          <p>{{ selected.timeMarker }} / {{ selected.actionType }} / {{ selected.step }}</p>
          <div class="detail-grid">
            <div class="detail-item detail-item--compact"><span>行动类型</span><b>{{ selected.actionType }}</b></div>
            <div class="detail-item detail-item--compact"><span>事件编号</span><b>{{ selected.step }}</b></div>
            <div class="detail-item detail-item--wide"><span>红方行动</span><b>{{ selected.redAction }}</b></div>
            <div class="detail-item detail-item--wide"><span>蓝方行动</span><b>{{ selected.blueAction }}</b></div>
            <div class="detail-item detail-item--wide dependency">
              <span>状态变化</span>
              <b v-if="!selected.stateChanges.length">无显式变化</b>
              <b v-for="item in selected.stateChanges" :key="item.id">{{ item.description }}</b>
            </div>
            <div class="detail-item detail-item--wide dependency">
              <span>影响能力</span>
              <b v-if="!selected.affectedCapabilities.length">无</b>
              <b v-for="item in selected.affectedCapabilities" :key="item">{{ item }}</b>
            </div>
            <div class="detail-item detail-item--wide"><span>执行候选</span><b>{{ selected.executorCandidates.join('、') || '无' }}</b></div>
            <div class="detail-item detail-item--wide"><span>目标候选</span><b>{{ selected.targetCandidates.join('、') || '无' }}</b></div>
            <div class="detail-item detail-item--wide dependency"><span>前置步骤</span><b v-if="!selected.dependsOn.length">任务起点</b><b v-for="item in selected.dependsOn" :key="item">{{ item }}</b></div>
          </div>
        </div>
      </TechPanel>
    </div>
  </div>
</template>

<script>
import store from '@/data/runtimeStore'
import TechPanel from '@/components/TechPanel'
import TemporalKnowledgeGraphChart from '@/components/TemporalKnowledgeGraphChart'

export default {
  name: 'Point2Page',
  components: { TechPanel, TemporalKnowledgeGraphChart },
  data () {
    return { store, selectedStepId: null }
  },
  computed: {
    point2 () { return this.store.state.snapshot.point2 },
    execution () { return this.store.state.execution || this.store.state.snapshot.execution || {} },
    graphStats () {
      const source = this.point2.temporalGraph.visualization || { nodes: [], links: [], categories: [] }
      const hiddenCategories = new Set(['线程', '仿真结果'])
      const indexMap = {}
      const categories = []
      ;(source.categories || []).forEach((category, index) => {
        if (hiddenCategories.has(category.name)) return
        indexMap[index] = categories.length
        categories.push(category)
      })
      const nodes = (source.nodes || []).filter(node => indexMap[node.category] !== undefined).map(node => ({
        ...node,
        category: indexMap[node.category]
      }))
      const visibleIds = new Set(nodes.map(node => node.id))
      const links = (source.links || []).filter(link => visibleIds.has(link.source) && visibleIds.has(link.target))
      const countByCategory = name => nodes.filter(node => categories[node.category] && categories[node.category].name === name).length
      return {
        ...source,
        nodes,
        links,
        categories,
        visibleNodeCount: nodes.length,
        visibleRelationCount: links.length,
        fullEntityCount: nodes.length,
        fullRelationCount: links.length,
        candidateNodeCount: nodes.filter(node => node.candidate).length,
        timeNodeCount: countByCategory('时间'),
        stateNodeCount: countByCategory('作战状态')
      }
    },
    displayEvents () {
      return this.point2.events
    },
    selected () {
      const event = this.displayEvents.find(event => event.step === this.selectedStepId) || this.displayEvents[0]
      return {
        ...event,
        stateChanges: event.stateChanges || [],
        affectedCapabilities: [...new Set((event.stateChanges || []).flatMap(item => item.affectedCapabilities || []))]
      }
    },
    currentPlaybackStage () {
      return this.store.currentStage() || {}
    },
    currentPlaybackStep () {
      return this.store.currentStep() || {}
    },
    currentPlaybackEvent () {
      return this.displayEvents.find(event => event.step === this.currentPlaybackStep.stepId) || this.selected
    },
    playbackStateChanges () {
      return this.currentPlaybackEvent.stateChanges || []
    },
    playbackClock () {
      return this.formatClock(this.execution.currentTimeS || 0)
    },
    timelineEvents () {
      const laneEnds = []
      const scheduleByStep = (this.execution.stepSchedule || []).reduce((result, item) => {
        result[item.stepId] = item
        return result
      }, {})
      return [...this.displayEvents].map(event => {
        const schedule = scheduleByStep[event.step] || {}
        return {
          ...event,
          start: schedule.startSecond === undefined ? event.start : schedule.startSecond,
          end: schedule.endSecond === undefined ? event.end : schedule.endSecond
        }
      }).sort((a, b) => a.start - b.start || a.end - b.end).map(event => {
        let lane = laneEnds.findIndex(end => end <= event.start)
        if (lane < 0) lane = laneEnds.length
        laneEnds[lane] = event.end
        return { ...event, lane }
      })
    },
    timelineScale () {
      return Math.max(this.execution.durationS || 0, ...this.timelineEvents.map(event => event.end), 1)
    },
    laneCount () {
      return Math.max(...this.timelineEvents.map(event => event.lane), 0) + 1
    },
    timelineHeight () {
      return this.laneCount * 106 + 136
    },
    timelineTicks () {
      const step = 3
      const ticks = []
      for (let value = 0; value <= this.timelineScale; value += step) ticks.push(value)
      if (ticks[ticks.length - 1] !== this.timelineScale) ticks.push(this.timelineScale)
      return ticks
    },
    timelineStageBands () {
      const groups = []
      this.timelineEvents.forEach(event => {
        let group = groups.find(item => item.name === event.stageName)
        if (!group) {
          group = { name: event.stageName, start: event.start, end: event.end, markers: [] }
          groups.push(group)
        }
        group.start = Math.min(group.start, event.start)
        group.end = Math.max(group.end, event.end)
        group.markers.push(event.timeMarker)
      })
      return groups.map(group => ({
        ...group,
        range: group.markers.join('、')
      }))
    }
  },
  methods: {
    formatClock (seconds) {
      const totalSeconds = Math.max(0, Math.floor(Number(seconds) || 0))
      const minutes = Math.floor(totalSeconds / 60)
      const remainSeconds = totalSeconds % 60
      return `${String(minutes).padStart(2, '0')}:${String(remainSeconds).padStart(2, '0')}`
    },
    togglePlayback () {
      if (this.execution.playing) this.store.stopExecutionPlayback()
      else this.store.startExecutionPlayback()
    },
    setPlaybackTime (value) {
      this.store.setExecutionSecond(Number(value))
      const event = this.currentPlaybackEvent
      if (event && event.step) this.selectedStepId = event.step
    }
  },
  watch: {
    'execution.currentSecond' () {
      const event = this.currentPlaybackEvent
      if (event && event.step) this.selectedStepId = event.step
    }
  }
}
</script>
