<template>
  <div class="page">
    <div class="page-heading">
      <div><span>POINT 02</span><h2>红蓝无人作战时序知识图谱</h2></div>
      <p>根据 28s 文档任务阶段表，构建事件顺序、红蓝行动、仿真结果和候选节点关系。</p>
    </div>

    <TechPanel title="任务阶段时间轴" subtitle="点击事件查看候选节点">
      <div class="point2-timeline-grid">
        <div class="timeline-scroll">
          <div class="timeline timeline--lanes" :style="{ height: timelineHeight + 'px' }">
            <div v-for="tick in timelineTicks" :key="tick" class="timeline-tick" :style="{ left: tick / timelineScale * 100 + '%' }">
              <i></i><span>{{ tick }} ms</span>
            </div>
            <button
              v-for="event in timelineEvents"
              :key="event.step"
              :class="['timeline-bar', { active: event.step === selected.step }]"
              :style="{ left: event.start / timelineScale * 100 + '%', width: Math.max((event.end - event.start) / timelineScale * 100, 7) + '%', top: (event.lane * 72 + 28) + 'px' }"
              @click="selectedStepId = event.step">
              <b>{{ event.stageName }}</b><span>{{ event.label }}</span><small>{{ event.timeMarker }}</small>
            </button>
          </div>
        </div>
        <div class="timeline-summary">
          <MetricCard label="任务阶段" :value="point2.stages.length" note="文档阶段" />
          <MetricCard label="时序事件" :value="displayEvents.length" note="T-K/T+Y 标记" tone="green" />
          <MetricCard label="相对序列" :value="durationSeconds" :note="timelineModeNote" />
        </div>
      </div>
    </TechPanel>

    <div class="point2-kg-grid">
      <TechPanel title="任务阶段-候选节点时序知识图谱" subtitle="事件主链 / 执行候选 / 目标候选">
        <TemporalKnowledgeGraphChart :graph="point2.temporalGraph.visualization" :selected-step="selected.step" @select-step="selectedStepId = $event" />
        <div class="kg-stat-grid">
          <span>完整实体 <b>{{ graphStats.fullEntityCount }}</b></span>
          <span>关系事实 <b>{{ graphStats.fullRelationCount }}</b></span>
          <span>时序四元组 <b>{{ graphStats.quadCount }}</b></span>
          <span>候选节点 <b>{{ graphStats.candidateNodeCount }}</b></span>
        </div>
      </TechPanel>
      <div class="stack">
        <TechPanel title="时序事件清单" subtitle="文档任务阶段表">
          <div class="event-list">
            <button v-for="(event, index) in displayEvents" :key="event.step" :class="{ active: event.step === selected.step }" @click="selectedStepId = event.step">
              <span>{{ String(index + 1).padStart(2, '0') }}</span><div><b>{{ event.label }}</b><small>{{ event.timeMarker }} / {{ event.stageName }}</small></div><em>{{ event.timeMarker }}</em>
            </button>
          </div>
        </TechPanel>
        <TechPanel title="事件候选详情" :subtitle="selected.stageName">
          <div class="detail-card">
            <h3>{{ selected.label }}</h3>
            <p>{{ selected.timeMarker }} / {{ selected.step }}</p>
            <div class="detail-grid">
              <div><span>红方行动</span><b>{{ selected.redAction }}</b></div>
              <div><span>蓝方行动</span><b>{{ selected.blueAction }}</b></div>
              <div><span>仿真结果</span><b>{{ selected.simulation }}</b></div>
              <div><span>执行候选</span><b>{{ selected.executorCandidates.join('、') || '无' }}</b></div>
              <div><span>目标候选</span><b>{{ selected.targetCandidates.join('、') || '无' }}</b></div>
              <div class="dependency"><span>前置步骤</span><b v-if="!selected.dependsOn.length">任务起点</b><b v-for="item in selected.dependsOn" :key="item">{{ item }}</b></div>
            </div>
          </div>
        </TechPanel>
      </div>
    </div>
  </div>
</template>

<script>
import store from '@/data/runtimeStore'
import TechPanel from '@/components/TechPanel'
import MetricCard from '@/components/MetricCard'
import TemporalKnowledgeGraphChart from '@/components/TemporalKnowledgeGraphChart'

export default {
  name: 'Point2Page',
  components: { TechPanel, MetricCard, TemporalKnowledgeGraphChart },
  data () {
    return { store, selectedStepId: null }
  },
  computed: {
    point2 () { return this.store.state.snapshot.point2 },
    execution () { return this.store.state.snapshot.execution || {} },
    graphStats () { return this.point2.temporalGraph.visualization },
    eventByStep () {
      return this.point2.events.reduce((result, event) => {
        result[event.step] = event
        return result
      }, {})
    },
    displayEvents () {
      return this.point2.events
    },
    selected () {
      return this.displayEvents.find(event => event.step === this.selectedStepId) || this.displayEvents[0]
    },
    timelineScale () {
      return Math.max(...this.displayEvents.map(event => event.end), 1)
    },
    durationSeconds () {
      return this.timelineScale + ' 段'
    },
    timelineModeNote () {
      return '文档相对时刻'
    },
    timelineEvents () {
      const laneEnds = []
      return [...this.displayEvents].sort((a, b) => a.start - b.start || a.end - b.end).map(event => {
        let lane = laneEnds.findIndex(end => end <= event.start)
        if (lane < 0) lane = laneEnds.length
        laneEnds[lane] = event.end
        return { ...event, lane }
      })
    },
    laneCount () {
      return Math.max(...this.timelineEvents.map(event => event.lane), 0) + 1
    },
    timelineHeight () {
      return this.laneCount * 72 + 52
    },
    timelineTicks () {
      const step = 1
      const ticks = []
      for (let value = 0; value <= this.timelineScale; value += step) ticks.push(value)
      if (ticks[ticks.length - 1] !== this.timelineScale) ticks.push(this.timelineScale)
      return ticks
    }
  }
}
</script>
