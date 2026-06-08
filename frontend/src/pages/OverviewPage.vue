<template>
  <div class="page overview-page">
    <div class="page-heading">
      <div><span>GLOBAL</span><h2>任务网络计划图谱总览</h2></div>
      <p>串联任务理解、节点能力筛选、任务线程实例化和计划型时序知识图谱构建。</p>
    </div>

    <div class="metric-grid metric-grid--six">
      <MetricCard label="场景节点" :value="point1.summary.total" note="冻结验收快照" />
      <MetricCard label="能力节点" :value="point1.summary.capable" :note="point1.summary.eligible + ' 个候选节点筛选'" />
      <MetricCard label="任务消息" :value="point1.messages.length" note="QoS 名义基线与验收阈值" />
      <MetricCard label="流程阶段" :value="point2.stages.length" note="任务线程阶段" />
      <MetricCard label="线程步骤" :value="point2.events.length" note="全部绑定主发送节点" tone="green" />
      <MetricCard label="时序四元组" :value="temporalQuadCount" note="计划型时序 KG" tone="amber" />
    </div>

    <section class="overview-command">
      <div class="overview-command__mission">
        <span>验收任务</span>
        <h3>{{ snapshot.metadata.task }} / {{ snapshot.metadata.region }} 区</h3>
        <p>{{ snapshot.metadata.taskDescription }}</p>
        <div>
          <b>{{ snapshot.metadata.scenario }}</b>
          <b>{{ snapshot.metadata.thread }}</b>
          <b>{{ snapshot.metadata.plannedStart }}</b>
        </div>
      </div>
      <div class="overview-command__stage">
        <span>当前计划步骤</span>
        <h2>{{ currentStageLabel }}</h2>
        <p>{{ currentStepLabel }} <b>{{ currentStepId }}</b></p>
        <div class="stage-progress">
          <i :style="{ width: stageProgress + '%' }"></i>
        </div>
      </div>
      <div class="overview-command__links">
        <div v-for="link in linkLamps" :key="link.id" class="link-lamp stable">
          <span>{{ link.id }}</span>
          <b>{{ link.count }} 步</b>
          <small>{{ link.messages }}</small>
        </div>
      </div>
    </section>

    <div class="overview-grid overview-grid--mission">
      <TechPanel title="任务网络节点态势" subtitle="黄色：任务能力节点 / 区域外节点降亮">
        <NetworkChart :nodes="snapshot.nodes" :focus-ids="focusIds" :region="snapshot.metadata.region" />
        <div class="chart-legend">
          <span><i class="dot air"></i>空中节点</span>
          <span><i class="dot land"></i>地面节点</span>
          <span><i class="dot focus"></i>能力匹配节点</span>
        </div>
      </TechPanel>

      <div class="overview-side">
        <TechPanel title="节点筛选漏斗" subtitle="任务、区域和消息能力约束">
          <div v-for="row in funnel" :key="row.label" class="funnel-row">
            <span>{{ row.label }}</span>
            <div><i :style="{ width: row.value / point1.summary.total * 100 + '%' }"></i></div>
            <b>{{ row.value }}</b>
          </div>
        </TechPanel>
        <TechPanel title="能力节点构成" subtitle="按平台类型统计">
          <div class="tag-cloud">
            <span v-for="(count, type) in point1.capableTypeCounts" :key="type">{{ type }} <b>{{ count }}</b></span>
          </div>
        </TechPanel>
      </div>
    </div>

    <div class="flow-grid">
      <router-link v-for="flow in flows" :key="flow.to" :to="flow.to" class="flow-card">
        <span class="flow-card__index">{{ flow.index }}</span>
        <div><h3>{{ flow.title }}</h3><p>{{ flow.desc }}</p></div>
        <strong>{{ flow.metric }}</strong>
      </router-link>
    </div>

    <div class="overview-grid">
      <TechPanel title="任务线程时间轴" subtitle="来自 Point2 计划型时序事件">
        <div class="event-list compact-overview-events">
          <button v-for="(event, index) in point2.events" :key="event.step">
            <span>{{ String(index + 1).padStart(2, '0') }}</span>
            <div><b>{{ event.label }}</b><small>{{ event.start }} - {{ event.end }} ms / {{ event.message }}</small></div>
            <em :class="event.link">{{ event.link }}</em>
          </button>
        </div>
      </TechPanel>

      <TechPanel title="阶段与链路覆盖" subtitle="计划流程结构摘要">
        <div class="overview-risk-summary">
          <div>
            <span>阶段序列</span>
            <b>{{ stageText }}</b>
          </div>
          <div>
            <span>主发送节点</span>
            <b>{{ selectedSenderCount }} 个</b>
          </div>
          <div>
            <span>图谱实体</span>
            <b>{{ graphStats.fullEntityCount }} 个</b>
          </div>
        </div>
        <div class="overview-final">
          <p>Point1 已完成任务、区域、节点能力和消息 QoS 需求映射。</p>
          <p>Point2 已完成任务步骤实例化、主发送节点绑定、时间窗生成和时序四元组构建。</p>
          <small>当前视图聚焦计划态任务网络、线程步骤、链路覆盖和时序知识图谱摘要。</small>
        </div>
      </TechPanel>
    </div>
  </div>
</template>

<script>
import store from '@/data/runtimeStore'
import TechPanel from '@/components/TechPanel'
import MetricCard from '@/components/MetricCard'
import NetworkChart from '@/components/NetworkChart'

export default {
  name: 'OverviewPage',
  components: { TechPanel, MetricCard, NetworkChart },
  data () {
    return { store }
  },
  computed: {
    snapshot () { return this.store.state.snapshot },
    point1 () { return this.snapshot.point1 },
    point2 () { return this.snapshot.point2 },
    execution () { return this.store.state.execution },
    currentStage () { return this.store.currentStage() },
    currentStep () { return this.store.currentStep() },
    focusIds () {
      return this.snapshot.nodes.filter(node => node.capable).map(node => node.id)
    },
    currentStageLabel () {
      return this.currentStage ? this.currentStage.label : '等待计划步骤'
    },
    currentStepId () {
      return this.currentStep ? this.currentStep.stepId : '-'
    },
    currentStepLabel () {
      return this.currentStep ? this.currentStep.label : '尚未开始'
    },
    stageProgress () {
      if (!this.currentStage) return 0
      const span = Math.max(this.currentStage.endSecond - this.currentStage.startSecond, 1)
      return Math.max(0, Math.min(100, (this.execution.currentTimeS - this.currentStage.startSecond) / span * 100))
    },
    temporalQuadCount () {
      const graph = this.point2.temporalGraph || {}
      return graph.quadCount || (graph.visualization && graph.visualization.quadCount) || 0
    },
    graphStats () {
      return this.point2.temporalGraph.visualization
    },
    selectedSenderCount () {
      return new Set(this.point2.events.map(event => event.sender).filter(Boolean)).size
    },
    stageText () {
      return this.point2.events.map(event => event.stageName).filter((value, index, array) => array.indexOf(value) === index).join(' -> ')
    },
    funnel () {
      return [
        { label: '场景节点', value: this.point1.summary.total },
        { label: '目标区命中', value: this.point1.summary.strict },
        { label: '扩展范围', value: this.point1.summary.extended },
        { label: '可用节点', value: this.point1.summary.eligible },
        { label: '能力匹配', value: this.point1.summary.capable }
      ]
    },
    linkLamps () {
      const grouped = this.point2.events.reduce((result, event) => {
        if (!result[event.link]) result[event.link] = { count: 0, messages: [] }
        result[event.link].count += 1
        result[event.link].messages.push(event.message)
        return result
      }, {})
      return ['c2_link', 'intel_link', 'weapon_link'].map(link => {
        const item = grouped[link] || { count: 0, messages: [] }
        return {
          id: link,
          count: item.count,
          messages: item.messages.join('、') || '当前任务未使用'
        }
      })
    },
    flows () {
      return [
        { index: '01', to: '/point1', title: '任务理解与需求映射', desc: '筛选区域节点、能力节点，并计算消息 QoS 需求。', metric: `${this.point1.summary.capable} 个能力节点` },
        { index: '02', to: '/point2', title: '任务线程时序图谱', desc: '实例化任务步骤，绑定消息、链路、节点和时间窗。', metric: `${this.temporalQuadCount} 个时序四元组` }
      ]
    }
  }
}
</script>
