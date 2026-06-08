<template>
  <section class="online-control-wrap">
    <div class="online-control">
      <label>任务类型
        <select v-model="form.task">
          <option v-for="task in taskOptions" :key="task.taskId" :value="task.name">{{ task.name }}</option>
        </select>
      </label>
      <label>任务区域
        <select v-model="form.region">
          <option v-for="region in regionOptions" :key="region" :value="region">{{ region }} 区</option>
        </select>
      </label>
      <button :disabled="store.state.loading || !store.state.backendAvailable" @click="run">
        {{ store.state.loading ? '流水线执行中' : '执行 Point1/Point2 并播放' }}
      </button>
    </div>
    <div v-if="store.state.loading || store.state.error" :class="['online-status-line', { error: store.state.error }]">
      <i :class="{ online: store.state.backendAvailable, busy: store.state.loading }"></i>
      <span>{{ statusText }}</span>
    </div>
  </section>
</template>

<script>
import store from '@/data/runtimeStore'

export default {
  name: 'OnlineControlBar',
  data () {
    return {
      store,
      form: {
        task: '协同打击',
        region: 'A',
        scenario: 'auto',
        planned_start: '2026-04-09T13:00:00'
      }
    }
  },
  computed: {
    taskOptions () {
      return this.store.state.options.tasks
    },
    regionOptions () {
      return this.store.state.options.regions
    },
    statusText () {
      if (this.store.state.error) return `执行失败：${this.store.state.error}`
      if (this.store.state.loading) return `正在执行：${this.store.state.currentStage || '准备运行 Point1/Point2 流水线'}`
      if (!this.store.state.backendAvailable) return '本地 API 未连接，请启动后端服务后刷新页面'
      if (this.store.state.execution.durationS) return `执行时刻 ${this.clockText(this.store.state.execution.currentSecond)} / ${this.clockText(this.store.state.execution.durationS)}`
      if (this.store.state.lastRun) return `最近一次流水线耗时 ${this.store.state.lastRun.elapsedSeconds} 秒`
      return '本地 API 已连接，当前展示最近一次在线产物'
    }
  },
  mounted () {
    this.store.initialize()
  },
  methods: {
    run () {
      this.store.runPipeline(this.form).catch(() => {})
    },
    clockText (seconds) {
      var value = Math.max(0, Number(seconds) || 0)
      var minutes = Math.floor(value / 60)
      var rest = value % 60
      return String(minutes).padStart(2, '0') + ':' + String(rest).padStart(2, '0')
    }
  }
}
</script>
