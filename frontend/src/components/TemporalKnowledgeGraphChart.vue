<template>
  <div class="temporal-kg">
    <div class="temporal-kg__toolbar">
      <span>完整候选节点已加载，拖拽节点 / 滚轮缩放 / 悬停查看关系</span>
      <button @click="showCandidates = !showCandidates">{{ showCandidates ? '隐藏候选关系' : '显示候选关系' }}</button>
    </div>
    <div ref="chart" class="temporal-kg__chart"></div>
  </div>
</template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'TemporalKnowledgeGraphChart',
  props: {
    graph: { type: Object, default: () => ({ nodes: [], links: [], categories: [] }) },
    selectedStep: { type: String, default: '' }
  },
  data () {
    return { chart: null, showCandidates: false }
  },
  mounted () {
    this.chart = echarts.init(this.$refs.chart)
    this.chart.on('click', item => {
      if (item.dataType === 'node' && item.data.id.indexOf('Step:') === 0) {
        this.$emit('select-step', item.data.id.slice(5))
      }
    })
    this.render()
    window.addEventListener('resize', this.resize)
  },
  beforeDestroy () {
    window.removeEventListener('resize', this.resize)
    if (this.chart) this.chart.dispose()
  },
  watch: {
    graph: { handler: 'render', deep: true },
    selectedStep: 'highlightSelectedStep',
    showCandidates: 'render'
  },
  methods: {
    resize () {
      if (this.chart) this.chart.resize()
    },
    highlightSelectedStep () {
      if (!this.chart) return
      const visibleNodes = this.visibleNodes()
      const dataIndex = visibleNodes.findIndex(node => node.id === `Step:${this.selectedStep}`)
      this.chart.dispatchAction({ type: 'downplay', seriesIndex: 0 })
      if (dataIndex >= 0) this.chart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex })
    },
    visibleNodes () {
      return this.showCandidates ? this.graph.nodes : this.graph.nodes.filter(node => !node.candidate || node.selected)
    },
    render () {
      if (!this.chart) return
      const colors = ['#ffe26a', '#69efae', '#8e9dff', '#55dcff', '#ff9f6a', '#da8cff', '#ffcd68', '#537a96', '#65b8ff', '#7fe2cf', '#c89cff']
      const categories = this.graph.categories.map((category, index) => ({
        ...category,
        itemStyle: { color: colors[index] }
      }))
      const visibleNodes = this.visibleNodes()
      const visibleIds = new Set(visibleNodes.map(node => node.id))
      const links = this.graph.links.filter(link => visibleIds.has(link.source) && visibleIds.has(link.target) && (this.showCandidates || !link.candidate))
      this.chart.setOption({
        animationDuration: 650,
        tooltip: {
          formatter: item => item.dataType === 'edge'
            ? `${item.data.source}<br/>${item.data.relation}<br/>${item.data.target}`
            : `${item.name}<br/>${this.graph.categories[item.data.category].name}`
        },
        legend: [{ bottom: 0, type: 'scroll', textStyle: { color: '#8ebbd3' }, data: this.graph.categories.map(item => item.name) }],
        series: [{
          type: 'graph',
          layout: 'force',
          roam: true,
          draggable: true,
          categories,
          data: visibleNodes.map(node => ({
            ...node,
            label: { show: !node.candidate || node.selected },
            itemStyle: {
              color: colors[node.category],
              opacity: node.candidate && !node.selected ? 0.58 : 1,
              borderColor: colors[node.category],
              borderWidth: 1,
              shadowBlur: 8,
              shadowColor: colors[node.category]
            }
          })),
          links: links.map(link => ({
            ...link,
            lineStyle: {
              color: link.candidate ? '#436f8d' : 'source',
              opacity: link.candidate ? 0.16 : 0.62,
              width: link.candidate ? 1 : 1.6,
              curveness: link.candidate ? 0.16 : 0.08
            }
          })),
          force: { repulsion: 145, edgeLength: [58, 145], gravity: 0.08, layoutAnimation: true },
          label: { color: '#caefff', fontSize: 11, position: 'right', distance: 5 },
          edgeSymbol: ['none', 'arrow'],
          edgeSymbolSize: 6,
          edgeLabel: { show: false, color: '#72b8d5', fontSize: 9, formatter: item => item.data.relation },
          emphasis: {
            focus: 'adjacency',
            label: { show: true },
            itemStyle: { borderColor: '#ffcd68', borderWidth: 4, shadowBlur: 20, shadowColor: '#ffcd68' },
            lineStyle: { opacity: 1, width: 2 },
            edgeLabel: { show: true }
          }
        }]
      }, true)
      this.$nextTick(this.highlightSelectedStep)
    }
  }
}
</script>
