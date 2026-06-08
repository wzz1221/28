<template>
  <div class="page">
    <div class="page-heading">
      <div><span>POINT 02</span><h2>任务线程-网络参数时序知识图谱</h2></div>
      <p>进行任务线程实例化，并绑定主发送节点、链路类型、时间区间与 QoS。</p>
    </div>

    <TechPanel title="任务线程时间轴" subtitle="点击步骤查看详细信息">
      <div class="point2-timeline-grid">
        <div class="timeline-scroll">
          <div class="timeline timeline--lanes" :style="{ height: timelineHeight + 'px' }">
            <div v-for="tick in timelineTicks" :key="tick" class="timeline-tick" :style="{ left: tick / timelineScale * 100 + '%' }">
              <i></i><span>{{ tick }} ms</span>
            </div>
            <button
              v-for="event in timelineEvents"
              :key="event.step"
              :class="['timeline-bar', event.link, { active: event.step === selected.step }]"
              :style="{ left: event.start / timelineScale * 100 + '%', width: Math.max((event.end - event.start) / timelineScale * 100, 7) + '%', top: (event.lane * 72 + 28) + 'px' }"
              @click="selectedStepId = event.step">
              <b>{{ event.stageName }}</b><span>{{ event.label }}</span><small>{{ event.start }} - {{ event.end }} ms</small>
            </button>
          </div>
        </div>
        <div class="timeline-summary">
          <MetricCard label="流程阶段" :value="point2.stages.length" note="任务线程阶段" />
          <MetricCard label="时序步骤" :value="displayEvents.length" note="全部已绑定" tone="green" />
          <MetricCard label="计划跨度" :value="durationSeconds + ' s'" :note="timelineModeNote" />
        </div>
      </div>
    </TechPanel>

    <div class="point2-kg-grid">
      <TechPanel title="任务线程-网络参数时序知识图谱" subtitle="主链高亮 / 候选关系降权 / 图例筛选">
        <TemporalKnowledgeGraphChart :graph="point2.temporalGraph.visualization" :selected-step="selected.step" @select-step="selectedStepId = $event" />
        <div class="kg-stat-grid">
          <span>完整实体 <b>{{ graphStats.fullEntityCount }}</b></span>
          <span>关系事实 <b>{{ graphStats.fullRelationCount }}</b></span>
          <span>时序四元组 <b>{{ graphStats.quadCount }}</b></span>
          <span>候选节点 <b>{{ graphStats.candidateNodeCount }}</b></span>
        </div>
      </TechPanel>
      <div class="stack">
        <TechPanel title="时序事件清单" subtitle="扩展四元组的事件视图">
          <div class="event-list">
            <button v-for="(event, index) in displayEvents" :key="event.step" :class="{ active: event.step === selected.step }" @click="selectedStepId = event.step">
              <span>{{ String(index + 1).padStart(2, '0') }}</span><div><b>{{ event.label }}</b><small>{{ event.step }}</small></div><em :class="event.link">{{ event.link }}</em>
            </button>
          </div>
        </TechPanel>
        <TechPanel title="步骤绑定详情" :subtitle="selected.stageName + ' 阶段'">
          <div class="detail-card">
            <h3>{{ selected.label }}</h3>
            <p>{{ selected.step }}</p>
            <div class="detail-grid">
              <div><span>消息标识</span><b>{{ selected.message }}</b></div>
              <div><span>链路类型</span><b>{{ selected.link }}</b></div>
              <div><span>主发送节点</span><b>{{ selected.sender }}</b></div>
              <div><span>相对时间窗</span><b>{{ selected.start }} - {{ selected.end }} ms</b></div>
              <div><span>QoS 名义基线</span><b>{{ selected.qos }}</b></div>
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
      return (this.timelineScale / 1000).toFixed(1)
    },
    timelineModeNote () {
      return '模板相对任务时钟'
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
      const step = this.timelineScale <= 12000 ? 1500 : Math.ceil(this.timelineScale / 7 / 1000) * 1000
      const ticks = []
      for (let value = 0; value <= this.timelineScale; value += step) ticks.push(value)
      if (ticks[ticks.length - 1] !== this.timelineScale) ticks.push(this.timelineScale)
      return ticks
    }
  }
}
</script>
