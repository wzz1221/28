<template><div ref="chart" class="knowledge-graph-chart"></div></template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'KnowledgeGraphChart',
  props: {
    graph: { type: Object, default: () => ({ nodes: [], links: [], categories: [] }) }
  },
  data () {
    return { chart: null }
  },
  mounted () {
    this.chart = echarts.init(this.$refs.chart)
    this.render()
    window.addEventListener('resize', this.resize)
  },
  beforeDestroy () {
    window.removeEventListener('resize', this.resize)
    if (this.chart) this.chart.dispose()
  },
  watch: {
    graph: { handler: 'render', deep: true }
  },
  methods: {
    hash (value) {
      return String(value).split('').reduce((result, char) => ((result << 5) - result + char.charCodeAt(0)) | 0, 0)
    },
    position (node) {
      const hash = Math.abs(this.hash(node.id))
      const angle = (hash % 360) * Math.PI / 180
      const radius = node.category === 4 ? 210 + (hash % 155) : 68 + node.category * 48 + (hash % 42)
      return { x: 430 + Math.cos(angle) * radius, y: 285 + Math.sin(angle) * radius }
    },
    resize () {
      if (this.chart) this.chart.resize()
    },
    render () {
      if (!this.chart) return
      const colors = ['#ffe26a', '#55dcff', '#ff9f6a', '#8e9dff', '#69efae', '#da8cff', '#ffcd68', '#7fe2cf', '#c89cff', '#65b8ff']
      const categories = this.graph.categories.map((category, index) => ({
        ...category,
        itemStyle: { color: colors[index] }
      }))
      this.chart.setOption({
        animationDuration: 700,
        tooltip: {
          formatter: item => item.dataType === 'edge'
            ? `${item.data.source}<br/>${item.data.relation}<br/>${item.data.target}`
            : `${item.name}<br/>${this.graph.categories[item.data.category].name}`
        },
        legend: [{ bottom: 0, textStyle: { color: '#8ebbd3' }, data: this.graph.categories.map(item => item.name) }],
        series: [{
          type: 'graph',
          layout: 'none',
          roam: true,
          draggable: true,
          categories,
          data: this.graph.nodes.map(node => ({
            ...node,
            ...this.position(node),
            label: { show: node.category <= 2 || node.category === 8 },
            itemStyle: { color: colors[node.category], shadowBlur: 10, shadowColor: colors[node.category] }
          })),
          links: this.graph.links,
          label: { color: '#caefff', fontSize: 9, position: 'right', distance: 4 },
          edgeSymbol: ['none', 'arrow'],
          edgeSymbolSize: 6,
          lineStyle: { color: 'source', opacity: 0.5, curveness: 0.08 },
          edgeLabel: { show: false, color: '#72b8d5', fontSize: 8, formatter: item => item.data.relation },
          emphasis: {
            focus: 'adjacency',
            label: { show: true },
            lineStyle: { opacity: 1, width: 2 },
            edgeLabel: { show: true }
          }
        }]
      }, true)
    }
  }
}
</script>
