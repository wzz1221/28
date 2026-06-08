<template>
  <div class="page">
    <div class="page-heading">
      <div><span>POINT 01</span><h2>任务理解与网络需求映射</h2></div>
      <p>根据任务、区域和节点能力，筛选任务相关节点并计算消息 QoS 需求。</p>
    </div>
    <div class="split-grid split-grid--wide">
      <TechPanel title="200 节点局部坐标态势" :subtitle="'黄色：任务能力节点 / ' + snapshot.metadata.region + ' 区外节点降亮'">
        <NetworkChart :nodes="snapshot.nodes" :focus-ids="capableIds" :region="snapshot.metadata.region" />
      </TechPanel>
      <div class="stack">
        <TechPanel title="节点筛选漏斗">
          <div v-for="row in funnel" :key="row.label" class="funnel-row">
            <span>{{ row.label }}</span>
            <div><i :style="{ width: row.value / point1.summary.total * 100 + '%' }"></i></div>
            <b>{{ row.value }}</b>
          </div>
        </TechPanel>
        <TechPanel title="能力节点构成">
          <div class="tag-cloud">
            <span v-for="(count, type) in point1.capableTypeCounts" :key="type">{{ type }} <b>{{ count }}</b></span>
          </div>
        </TechPanel>
      </div>
    </div>

    <div class="point1-kg-grid">
      <TechPanel title="跨域网络场景构建" subtitle="无人节点类型 / 传感器 / 链路配置">
        <div class="scene-summary">
          <span>节点实例 <b>{{ point1.sceneConstruction.nodeCount }}</b></span>
          <span>平台类型 <b>{{ point1.sceneConstruction.platforms.length }}</b></span>
          <span>传感器 <b>{{ point1.sceneConstruction.sensorCount }}</b></span>
          <span>链路类型 <b>{{ point1.sceneConstruction.linkCount }}</b></span>
        </div>
        <div class="table-wrap scene-table">
          <table>
            <thead><tr><th>无人节点类型</th><th>域</th><th>角色</th><th>实例数</th><th>传感器</th><th>支持链路</th></tr></thead>
            <tbody><tr v-for="platform in point1.sceneConstruction.platforms" :key="platform.id">
              <td><b>{{ platform.name }}</b><small>{{ platform.id }}</small></td><td>{{ platform.domain }}</td><td>{{ platform.role }}</td><td>{{ platform.count }}</td>
              <td>{{ platform.sensors.join('、') }}</td><td>{{ platform.links.join('、') }}</td>
            </tr></tbody>
          </table>
        </div>
      </TechPanel>
      <TechPanel title="任务网络知识图谱" subtitle="拖拽节点 / 滚轮缩放 / 悬停查看关系">
        <KnowledgeGraphChart :graph="point1.knowledgeGraph.visualization" />
        <div class="kg-stat-grid">
          <span>完整实体 <b>{{ point1.knowledgeGraph.visualization.fullEntityCount }}</b></span>
          <span>关系事实 <b>{{ point1.knowledgeGraph.relationCount }}</b></span>
          <span>当前可视节点 <b>{{ point1.knowledgeGraph.visualization.visibleNodeCount }}</b></span>
          <span>能力节点抽样 <b>{{ point1.knowledgeGraph.visualization.sampledCapabilityNodeCount }}</b></span>
        </div>
      </TechPanel>
    </div>

    <TechPanel title="任务消息与 QoS 需求" subtitle="名义基线 / 验收阈值">
      <div class="table-wrap">
        <table>
          <thead><tr><th>代码</th><th>消息类型</th><th>链路</th><th>触发</th><th>封装</th><th>周期</th><th>RRN</th><th>重要度</th><th>带宽基线</th><th>时延基线</th><th>可靠性基线</th><th>验收阈值：带宽 / 时延 / 可靠性</th></tr></thead>
          <tbody>
            <tr v-for="message in point1.messages" :key="message.code">
              <td><b class="code-chip">{{ message.code }}</b></td><td>{{ message.name }}</td><td>{{ message.link }}</td>
              <td>{{ message.trigger }}</td><td>{{ message.encapsulation }}</td><td>{{ message.period }} s</td><td>{{ message.rrn }}</td>
              <td><span :class="['level-chip', message.importance]">{{ message.importance }}</span></td>
              <td>{{ message.bandwidth }} bps</td><td>{{ message.latency }} ms</td><td>{{ message.reliability }}</td><td>{{ message.threshold }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </TechPanel>
  </div>
</template>

<script>
import store from '@/data/runtimeStore'
import TechPanel from '@/components/TechPanel'
import NetworkChart from '@/components/NetworkChart'
import KnowledgeGraphChart from '@/components/KnowledgeGraphChart'

export default {
  name: 'Point1Page',
  components: { TechPanel, NetworkChart, KnowledgeGraphChart },
  data () {
    return { store }
  },
  computed: {
    snapshot () { return this.store.state.snapshot },
    point1 () { return this.snapshot.point1 },
    capableIds () { return this.snapshot.nodes.filter(node => node.capable).map(node => node.id) },
    funnel () {
      return [
        { label: '场景节点', value: this.point1.summary.total },
        { label: '目标区命中', value: this.point1.summary.strict },
        { label: '扩展范围', value: this.point1.summary.extended },
        { label: '可用节点', value: this.point1.summary.eligible },
        { label: '能力匹配', value: this.point1.summary.capable }
      ]
    }
  }
}
</script>
