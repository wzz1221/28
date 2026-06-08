<template>
  <div class="metric-card">
    <span class="metric-card__label">{{ label }}</span>
    <strong :class="['metric-card__value', tone]">{{ value }}</strong>
    <small>{{ note }}</small>
  </div>
</template>

<script>
export default {
  name: 'MetricCard',
  props: {
    label: String,
    value: [String, Number],
    note: String,
    tone: { type: String, default: 'cyan' }
  }
}
</script>
