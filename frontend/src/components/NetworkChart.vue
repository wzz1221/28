<template><div ref="chart" class="network-chart"></div></template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'NetworkChart',
  props: {
    nodes: { type: Array, default: () => [] },
    focusIds: { type: Array, default: () => [] },
    region: { type: String, default: '' }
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
    nodes: 'render',
    focusIds: 'render',
    region: 'render'
  },
  methods: {
    resize () {
      if (this.chart) this.chart.resize()
    },
    render () {
      if (!this.chart) return
      const focus = new Set(this.focusIds)
      const colors = { air: '#2dd7ff', land: '#71f6b2' }
      const data = this.nodes.map(node => {
        const active = focus.has(node.id)
        const muted = this.region && node.region !== this.region
        return {
          name: node.id,
          value: [node.position.x, node.position.y, node.position.z],
          symbol: node.domain === 'air' ? 'circle' : 'diamond',
          symbolSize: active ? 12 : (node.capable ? 7 : 4),
          itemStyle: {
            color: active ? '#ffe26a' : colors[node.domain],
            opacity: muted ? 0.13 : (node.capable ? 0.88 : 0.32),
            shadowBlur: active ? 24 : (node.capable ? 10 : 2),
            shadowColor: active ? '#ffe26a' : colors[node.domain]
          }
        }
      })
      this.chart.setOption({
        animationDuration: 600,
        grid: { left: 34, right: 18, top: 22, bottom: 28 },
        tooltip: {
          trigger: 'item',
          formatter: item => `${item.name}<br/>坐标: ${item.value.slice(0, 2).join(', ')}<br/>高度: ${item.value[2]}`
        },
        xAxis: { min: 0, max: 100, splitNumber: 5, axisLabel: { color: '#6b9cc5' }, splitLine: { lineStyle: { color: 'rgba(67, 171, 255, .12)' } } },
        yAxis: { min: 0, max: 100, splitNumber: 5, axisLabel: { color: '#6b9cc5' }, splitLine: { lineStyle: { color: 'rgba(67, 171, 255, .12)' } } },
        series: [{ type: 'scatter', data }]
      }, true)
    }
  }
}
</script>
