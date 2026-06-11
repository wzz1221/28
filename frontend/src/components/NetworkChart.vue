<template><div ref="chart" class="network-chart"></div></template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'NetworkChart',
  props: {
    nodes: { type: Array, default: () => [] },
    focusIds: { type: Array, default: () => [] },
    region: { type: String, default: '' },
    situationMode: { type: Boolean, default: false }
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
    region: 'render',
    situationMode: 'render'
  },
  methods: {
    resize () {
      if (this.chart) this.chart.resize()
    },
    sideOf (node) {
      if (node.role === 'red' || String(node.id).indexOf('red_') === 0) return 'red'
      if (node.role === 'blue' || String(node.id).indexOf('blue_') === 0) return 'blue'
      return 'neutral'
    },
    textOf (node) {
      return [node.type, node.name, node.id].filter(Boolean).join(' ')
    },
    zoneOf (node) {
      const side = this.sideOf(node)
      const text = this.textOf(node)
      if (side === 'blue') {
        if (/山地步兵/.test(text)) return node.instanceIndex < 3 ? 'blue_forward' : 'blue_rear'
        if (/装甲车输送/.test(text)) return node.instanceIndex < 9 ? 'blue_forward' : 'blue_rear'
        if (/连级指挥车/.test(text)) return node.instanceIndex < 3 ? 'blue_forward' : 'blue_rear'
        if (/机械化营|预备队/.test(text)) return 'blue_reserve'
        return 'blue_rear'
      }
      if (side === 'red') {
        if (/卫星/.test(text)) return 'red_space'
        if (/巡飞弹|察打|连级|分队指挥|旋翼|电子干扰|网电/.test(text)) return 'red_forward'
        if (/集群指挥|固定翼无人机运载|固定翼无人侦察|无人值守火箭炮|天空卫士|高炮|通信节点/.test(text)) return 'red_second'
        return 'red_camp'
      }
      return 'neutral'
    },
    deploymentBasis (node) {
      const zone = this.zoneOf(node)
      const text = this.textOf(node)
      if (zone === 'red_forward') return '红方一线距敌前沿5-7km，含连级指挥车、巡飞弹、旋翼无人机、察打无人车、网电对抗系统。'
      if (zone === 'red_second') return '红方二线距敌前沿15-25km，含集群指挥、固定翼无人机发射、无人值守火箭炮、高炮防空、网电对抗系统。'
      if (zone === 'red_space') return '卫星属于航天资源，作为初始侦察与态势形成资源显示在战场上方。'
      if (zone === 'blue_forward') return '蓝方3个步兵连部署在前沿高地和关键要点，依托轻武器、步战车和电子对抗力量防御。'
      if (zone === 'blue_rear' && /山地步兵|装甲车输送|连级指挥车/.test(text)) return '蓝方另以1个连作为机动支援力量，与营指挥所部署在后方隐蔽地域。'
      if (zone === 'blue_rear') return '蓝方营指挥所部署在后方隐蔽地域，并配属无人侦察、火炮、防空、机动指挥和电子对抗力量。'
      if (zone === 'blue_reserve') return '蓝方另有1个机械化营作为预备队，部署于控制线蓝方一侧。'
      return '依据作战单元初始编成和部署描述。'
    },
    deploymentPosition (node, index, zoneCounts) {
      const zone = this.zoneOf(node)
      const zoneIndex = zoneCounts[zone] || 0
      zoneCounts[zone] = zoneIndex + 1
      const zones = {
        red_space: { y: 10, minX: 28, maxX: 74 },
        red_camp: { y: 16, minX: 36, maxX: 64 },
        red_second: { y: 31, minX: 23, maxX: 78 },
        red_forward: { y: 46, minX: 28, maxX: 75 },
        neutral: { y: 55, minX: 30, maxX: 70 },
        blue_forward: { y: 65, minX: 29, maxX: 73 },
        blue_rear: { y: 82, minX: 20, maxX: 82 },
        blue_reserve: { y: 92, minX: 42, maxX: 62 }
      }
      const config = zones[zone] || zones.neutral
      const siblingCount = this.nodes.filter(item => this.zoneOf(item) === zone).length || 1
      const span = config.maxX - config.minX
      const ratio = siblingCount === 1 ? 0.5 : zoneIndex / (siblingCount - 1)
      const sideOffset = this.sideOf(node) === 'blue' ? 4 : -4
      const stagger = ((zoneIndex % 3) - 1) * 2.6
      return {
        x: Math.max(5, Math.min(95, config.minX + span * ratio + sideOffset + stagger)),
        y: Math.max(5, Math.min(95, config.y + ((zoneIndex % 3) - 1) * 2.3)),
        z: node.position && node.position.z ? node.position.z : 0
      }
    },
    deploymentMarkArea () {
      return {
        silent: true,
        data: [
          [{ name: '红方营地/天基资源', yAxis: 5, itemStyle: { color: 'rgba(105, 239, 174, .05)' } }, { yAxis: 22 }],
          [{ name: '红方二线', yAxis: 23, itemStyle: { color: 'rgba(85, 220, 255, .06)' } }, { yAxis: 38 }],
          [{ name: '红方一线', yAxis: 39, itemStyle: { color: 'rgba(255, 226, 106, .055)' } }, { yAxis: 51 }],
          [{ name: '接触带/控制线', yAxis: 52, itemStyle: { color: 'rgba(255, 120, 134, .06)' } }, { yAxis: 58 }],
          [{ name: '蓝方前沿阵地', yAxis: 59, itemStyle: { color: 'rgba(255, 205, 104, .055)' } }, { yAxis: 72 }],
          [{ name: '蓝方后方隐蔽地域', yAxis: 73, itemStyle: { color: 'rgba(74, 137, 255, .07)' } }, { yAxis: 90 }],
          [{ name: '蓝方预备队方向', yAxis: 91, itemStyle: { color: 'rgba(74, 137, 255, .045)' } }, { yAxis: 98 }]
        ],
        label: { color: '#6f9fbe', fontSize: 11, position: 'insideLeft' }
      }
    },
    deploymentMarkLine () {
      return {
        silent: true,
        symbol: 'none',
        lineStyle: { type: 'dashed', width: 1, color: 'rgba(255, 205, 104, .42)' },
        label: { color: '#9ec9df', fontSize: 11, formatter: item => item.name },
        data: [
          { name: '红方二线\n15-25km', yAxis: 31 },
          { name: '红方一线\n5-7km', yAxis: 46 },
          { name: '控制线/交战\n接触带', yAxis: 55 },
          { name: '蓝方前沿\n高地', yAxis: 65 },
          { name: '蓝方后方\n隐蔽地域', yAxis: 82 }
        ]
      }
    },
    render () {
      if (!this.chart) return
      const focus = new Set(this.focusIds)
      const colors = { air: '#2dd7ff', land: '#71f6b2' }
      const sideColors = { red: '#ffe26a', blue: '#4a89ff', neutral: '#71f6b2' }
      const zoneCounts = {}
      const data = this.nodes.map(node => {
        const active = focus.has(node.id)
        const muted = this.region && node.region !== this.region
        const position = this.situationMode
          ? this.deploymentPosition(node, 0, zoneCounts)
          : (node.position || { x: 0, y: 0, z: 0 })
        const side = this.sideOf(node)
        const baseColor = this.situationMode ? sideColors[side] : colors[node.domain]
        return {
          name: node.id,
          value: [position.x, position.y, position.z],
          unitName: `${node.type || node.id}${node.quantity > 1 ? '-' + node.instanceNo : ''}`,
          basis: this.deploymentBasis(node),
          zone: this.zoneOf(node),
          symbol: node.domain === 'air' ? 'circle' : 'diamond',
          symbolSize: active ? 12 : (this.situationMode ? (node.domain === 'air' ? 9 : 10) : (node.capable ? 7 : 4)),
          itemStyle: {
            color: active ? '#ffe26a' : baseColor,
            opacity: muted ? 0.13 : (this.situationMode ? 0.88 : (node.capable ? 0.88 : 0.32)),
            shadowBlur: active ? 24 : (this.situationMode ? 10 : (node.capable ? 10 : 2)),
            shadowColor: active ? '#ffe26a' : baseColor
          }
        }
      })
      const series = []
      series.push({
        type: 'scatter',
        data,
        markArea: this.situationMode ? this.deploymentMarkArea() : undefined,
        markLine: this.situationMode ? this.deploymentMarkLine() : undefined,
        z: 3
      })
      this.chart.setOption({
        animationDuration: 600,
        grid: { left: this.situationMode ? 76 : 34, right: this.situationMode ? 92 : 18, top: 18, bottom: 30 },
        tooltip: {
          trigger: 'item',
          confine: true,
          extraCssText: 'max-width: 520px; white-space: normal; word-break: break-all; line-height: 1.65;',
          formatter: item => {
            if (item.seriesType === 'line') return '单通路地面机动通道'
            const zoneNames = {
              red_space: '红方营地/天基资源',
              red_camp: '红方营地',
              red_second: '红方二线',
              red_forward: '红方一线',
              blue_forward: '蓝方前沿高地和关键要点',
              blue_rear: '蓝方后方隐蔽地域',
              blue_reserve: '蓝方预备队方向'
            }
            return `${item.data.unitName || item.name}<br/>部署: ${zoneNames[item.data.zone] || '战场区域'}<br/>依据: ${item.data.basis || ''}`
          }
        },
        xAxis: { min: 0, max: 100, splitNumber: 5, axisLabel: { color: '#6b9cc5' }, splitLine: { lineStyle: { color: 'rgba(67, 171, 255, .12)' } } },
        yAxis: { min: 0, max: 100, splitNumber: 5, axisLabel: { color: '#6b9cc5' }, splitLine: { lineStyle: { color: 'rgba(67, 171, 255, .12)' } } },
        series
      }, true)
    }
  }
}
</script>
