<template>
  <div class="page">
    <div class="page-heading">
      <div><span>POINT 01</span><h2>网络场景知识图谱构建</h2></div>
      <p>根据红蓝双方兵力总编成，构建作战单元、平台、武器和能力关系。</p>
    </div>
    <div class="split-grid split-grid--wide">
      <TechPanel title="红蓝作战单元态势" :subtitle="'初始部署态势 / 区域：' + snapshot.metadata.region">
        <NetworkChart :nodes="situationNodes" :focus-ids="capableIds" :region="snapshot.metadata.region" situation-mode />
      </TechPanel>
      <div class="stack">
        <TechPanel title="战场环境约束" subtitle="由战情段落抽取">
          <div class="constraint-list">
            <div v-for="item in point1.sceneConstruction.environmentConstraints" :key="item.constraint_id">
              <b>{{ item.label }}</b>
              <span>{{ item.effects.join('；') }}</span>
              <small>影响：{{ item.affected_capabilities.join('、') }}</small>
            </div>
          </div>
        </TechPanel>
      </div>
    </div>

    <div class="point1-kg-grid">
      <TechPanel :title="point1.sideTables.red.title" subtitle="红方作战单元 / 平台 / 武器 / 能力">
        <div class="scene-summary">
          <span>作战单元 <b>{{ point1.sideKnowledgeGraphs.red.unitCount }}</b></span>
          <span>单元类型 <b>{{ point1.sideKnowledgeGraphs.red.typeCount }}</b></span>
          <span>图谱实体 <b>{{ point1.sideKnowledgeGraphs.red.entityCount }}</b></span>
          <span>关系事实 <b>{{ point1.sideKnowledgeGraphs.red.relationCount }}</b></span>
          <span>本体类 <b>{{ point1.sideKnowledgeGraphs.red.ontology.classes.length }}</b></span>
          <span>环境约束 <b>{{ point1.sceneConstruction.environmentConstraintCount }}</b></span>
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
          <span>单元类型 <b>{{ point1.sideKnowledgeGraphs.blue.typeCount }}</b></span>
          <span>图谱实体 <b>{{ point1.sideKnowledgeGraphs.blue.entityCount }}</b></span>
          <span>关系事实 <b>{{ point1.sideKnowledgeGraphs.blue.relationCount }}</b></span>
          <span>本体类 <b>{{ point1.sideKnowledgeGraphs.blue.ontology.classes.length }}</b></span>
          <span>部署关系 <b>{{ point1.sceneConstruction.deploymentCount }}</b></span>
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
    situationNodes () {
      const toNodes = (side, rows) => rows.flatMap(row => {
        const quantity = Math.max(1, Number(row.quantity) || 1)
        const domain = /无人机|卫星|飞机/.test(`${row.name}${row.platform}`) ? 'air' : 'land'
        return Array.from({ length: quantity }, (_, index) => ({
          id: `${row.id}_${String(index + 1).padStart(2, '0')}`,
          sourceId: row.id,
          role: side,
          domain,
          region: this.snapshot.metadata.region,
          type: row.name,
          unitType: row.unitType,
          platform: row.platform,
          weapons: row.weapons,
          capabilities: row.capabilities,
          quantity,
          instanceIndex: index,
          instanceNo: index + 1,
          capable: side === 'red',
          position: { x: 0, y: 0, z: 0 }
        }))
      })
      return [
        ...toNodes('red', this.point1.sideTables.red.rows),
        ...toNodes('blue', this.point1.sideTables.blue.rows)
      ]
    },
    capableIds () {
      return this.situationNodes.filter(node => node.capable).map(node => node.id)
    }
  }
}
</script>
