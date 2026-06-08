<template>
  <section :class="['tech-panel', { compact }]">
    <header v-if="title" class="tech-panel__header">
      <span>{{ title }}</span>
      <small v-if="subtitle">{{ subtitle }}</small>
    </header>
    <div class="tech-panel__body"><slot /></div>
  </section>
</template>

<script>
export default {
  name: 'TechPanel',
  props: {
    title: String,
    subtitle: String,
    compact: Boolean
  }
}
</script>
