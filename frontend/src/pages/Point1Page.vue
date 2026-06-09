<template>
  <div class="page">
    <div class="page-heading">
      <div><span>POINT 01</span><h2>网络场景知识图谱构建</h2></div>
      <p>根据红蓝双方兵力总编成，构建作战单元、平台、武器和能力关系。</p>
    </div>
    <div class="split-grid split-grid--wide">
      <TechPanel title="红蓝作战单元态势" :subtitle="'黄色：红方候选执行单元 / 区域：' + snapshot.metadata.region">
        <NetworkChart :nodes="snapshot.nodes" :focus-ids="capableIds" :region="snapshot.metadata.region" />
      </TechPanel>
      <div class="stack">
        <TechPanel title="文档编成统计">
          <div v-for="row in funnel" :key="row.label" class="funnel-row">
            <span>{{ row.label }}</span>
            <div><i :style="{ width: row.value / point1.summary.total * 100 + '%' }"></i></div>
            <b>{{ row.value }}</b>
          </div>
        </TechPanel>
      </div>
    </div>

    <div class="point1-kg-grid">
      <TechPanel :title="point1.sideTables.red.title" subtitle="红方作战单元 / 平台 / 武器 / 能力">
        <div class="scene-summary">
          <span>作战单元 <b>{{ point1.sideKnowledgeGraphs.red.unitCount }}</b></span>
          <span>图谱实体 <b>{{ point1.sideKnowledgeGraphs.red.entityCount }}</b></span>
          <span>关系事实 <b>{{ point1.sideKnowledgeGraphs.red.relationCount }}</b></span>
          <span>本体类 <b>{{ point1.sideKnowledgeGraphs.red.ontology.classes.length }}</b></span>
        </div>
        <div class="table-wrap scene-table">
          <table>
            <thead><tr><th>作战单元</th><th>类型</th><th>平台</th><th>数量</th><th>武器/载荷</th><th>能力</th></tr></thead>
            <tbody><tr v-for="unit in point1.sideTables.red.rows" :key="unit.id">
              <td><b>{{ unit.name }}</b></td><td>{{ unit.unitType }}</td><td>{{ unit.platform }}</td><td>{{ unit.count }}</td>
              <td>{{ unit.weapons }}</td><td>{{ unit.capabilities }}</td>
            </tr></tbody>
          </table>
        </div>
      </TechPanel>
      <TechPanel :title="point1.sideTables.blue.title" subtitle="蓝方作战单元 / 平台 / 武器 / 能力">
        <div class="scene-summary">
          <span>作战单元 <b>{{ point1.sideKnowledgeGraphs.blue.unitCount }}</b></span>
          <span>图谱实体 <b>{{ point1.sideKnowledgeGraphs.blue.entityCount }}</b></span>
          <span>关系事实 <b>{{ point1.sideKnowledgeGraphs.blue.relationCount }}</b></span>
          <span>本体类 <b>{{ point1.sideKnowledgeGraphs.blue.ontology.classes.length }}</b></span>
        </div>
        <div class="table-wrap scene-table">
          <table>
            <thead><tr><th>作战单元</th><th>类型</th><th>平台</th><th>数量</th><th>武器/载荷</th><th>能力</th></tr></thead>
            <tbody><tr v-for="unit in point1.sideTables.blue.rows" :key="unit.id">
              <td><b>{{ unit.name }}</b></td><td>{{ unit.unitType }}</td><td>{{ unit.platform }}</td><td>{{ unit.count }}</td>
              <td>{{ unit.weapons }}</td><td>{{ unit.capabilities }}</td>
            </tr></tbody>
          </table>
        </div>
      </TechPanel>
    </div>

    <div class="point1-kg-grid">
      <TechPanel title="红方网络场景知识图谱" subtitle="作战单元实例">
        <KnowledgeGraphChart :graph="point1.sideKnowledgeGraphs.red.visualization" />
        <div class="kg-stat-grid">
          <span>完整实体 <b>{{ point1.sideKnowledgeGraphs.red.entityCount }}</b></span>
          <span>关系事实 <b>{{ point1.sideKnowledgeGraphs.red.relationCount }}</b></span>
          <span>可视节点 <b>{{ point1.sideKnowledgeGraphs.red.visualization.visibleNodeCount }}</b></span>
          <span>本体关系 <b>{{ point1.sideKnowledgeGraphs.red.ontology.object_properties.length }}</b></span>
        </div>
      </TechPanel>
      <TechPanel title="蓝方网络场景知识图谱" subtitle="作战单元实例">
        <KnowledgeGraphChart :graph="point1.sideKnowledgeGraphs.blue.visualization" />
        <div class="kg-stat-grid">
          <span>完整实体 <b>{{ point1.sideKnowledgeGraphs.blue.entityCount }}</b></span>
          <span>关系事实 <b>{{ point1.sideKnowledgeGraphs.blue.relationCount }}</b></span>
          <span>可视节点 <b>{{ point1.sideKnowledgeGraphs.blue.visualization.visibleNodeCount }}</b></span>
          <span>本体关系 <b>{{ point1.sideKnowledgeGraphs.blue.ontology.object_properties.length }}</b></span>
        </div>
      </TechPanel>
    </div>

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
        { label: '文档单元', value: this.point1.summary.total },
        { label: '蓝方目标候选池', value: this.point1.sceneConstruction.blueUnitCount },
        { label: '红方执行候选池', value: this.point1.sceneConstruction.redUnitCount },
        { label: '可筛选单元', value: this.point1.summary.eligible },
        { label: '红方候选', value: this.point1.summary.capable }
      ]
    }
  }
}
</script>
