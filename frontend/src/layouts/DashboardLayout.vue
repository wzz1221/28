<template>
  <div class="dashboard-shell">
    <div class="grid-backdrop"></div>
    <header class="dashboard-header">
      <img :src="headBg" class="dashboard-header__bg">
      <img :src="xidianLogo" class="dashboard-header__logo">
      <div>
        <h1>任务网络计划时序知识图谱平台</h1>
        <p>面向任务理解、网络需求映射与任务线程时序建模</p>
      </div>
      <div v-if="snapshot" class="snapshot-tag">
        <i></i>{{ snapshot.metadata.snapshot }}
        <small>{{ snapshot.metadata.task }} / {{ snapshot.metadata.region }} 区</small>
      </div>
    </header>
    <nav class="dashboard-nav">
      <router-link to="/" exact>全局总览</router-link>
      <router-link to="/point1">Point 1 任务理解</router-link>
      <router-link to="/point2">Point 2 时序图谱</router-link>
    </nav>
    <OnlineControlBar />
    <main class="dashboard-main">
      <router-view v-if="snapshot" />
      <section v-else class="online-empty-state">
        <b>ONLINE DATA REQUIRED</b>
        <h2>等待在线流水线产物</h2>
        <p>当前页面不会使用内置快照代替在线结果。请启动本地 API，然后选择任务与区域执行 Point1/Point2 流水线。</p>
      </section>
    </main>
    <footer v-if="snapshot" class="dashboard-footer">
      <span>数据源：{{ snapshot.metadata.snapshot }}</span>
      <span>计划时刻：{{ snapshot.metadata.plannedStart }}</span>
      <span>场景：{{ snapshot.metadata.scenario }}</span>
    </footer>
  </div>
</template>

<script>
import store from '@/data/runtimeStore'
import OnlineControlBar from '@/components/OnlineControlBar'
import headBg from '@/assets/headBg.png'
import xidianLogo from '@/assets/西电新标志2-白色-透明.png'

export default {
  name: 'DashboardLayout',
  components: { OnlineControlBar },
  data () {
    return { store, headBg, xidianLogo }
  },
  computed: {
    snapshot () {
      return this.store.state.snapshot
    }
  }
}
</script>
