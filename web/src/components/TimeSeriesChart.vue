<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  series: { type: Array, default: () => [] }, // [{ name, color, data: [[ts, v]] }]
  unit: { type: String, default: '' },
  max: { type: Number, default: null },
  height: { type: Number, default: 168 },
  showArea: { type: Boolean, default: true }
})

const el = ref(null)
let chart = null
let observer = null

function hexToRgba(hex, alpha) {
  const value = hex.replace('#', '')
  const full = value.length === 3 ? value.split('').map((c) => c + c).join('') : value
  const num = parseInt(full, 16)
  return `rgba(${(num >> 16) & 255}, ${(num >> 8) & 255}, ${num & 255}, ${alpha})`
}

function formatValue(value) {
  if (value === null || value === undefined) return '—'
  const digits = Math.abs(value) >= 100 ? 0 : 1
  return `${Number(value).toFixed(digits)}${props.unit === '%' ? '%' : props.unit ? ' ' + props.unit : ''}`
}

function buildOption() {
  return {
    animation: false,
    grid: { left: 2, right: 8, top: 12, bottom: 2, containLabel: true },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.97)',
      borderColor: '#e8e8ed',
      borderWidth: 1,
      padding: [6, 10],
      textStyle: { color: '#1d1d1f', fontSize: 12 },
      extraCssText: 'box-shadow:0 8px 26px rgba(0,0,0,.1);border-radius:8px;',
      axisPointer: { lineStyle: { color: '#d9d9e0' } },
      formatter: (params) => {
        if (!params || !params.length) return ''
        const d = new Date(params[0].axisValue)
        const pad = (n) => String(n).padStart(2, '0')
        const head = `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
        const lines = params.map(
          (p) =>
            `<div style="display:flex;align-items:center;gap:6px;margin-top:3px">
               <i style="width:6px;height:6px;border-radius:50%;background:${p.color}"></i>
               <span style="color:#6e6e73">${p.seriesName}</span>
               <b style="margin-left:auto">${formatValue(p.value[1])}</b>
             </div>`
        )
        return `<div style="font-size:11px;color:#a1a1a6">${head}</div>${lines.join('')}`
      }
    },
    xAxis: {
      type: 'time',
      boundaryGap: false,
      axisLine: { lineStyle: { color: '#e8e8ed' } },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: {
        color: '#a1a1a6',
        fontSize: 11,
        hideOverlap: true,
        formatter: (value) => {
          const d = new Date(value)
          const pad = (n) => String(n).padStart(2, '0')
          return `${pad(d.getHours())}:${pad(d.getMinutes())}`
        }
      }
    },
    yAxis: {
      type: 'value',
      max: props.max,
      min: 0,
      splitNumber: 3,
      axisLabel: {
        color: '#a1a1a6',
        fontSize: 11,
        formatter: (value) => (props.unit === '%' ? `${value}%` : value)
      },
      splitLine: { lineStyle: { color: '#f1f1f4' } }
    },
    series: props.series.map((s) => ({
      name: s.name,
      type: 'line',
      showSymbol: false,
      smooth: 0.32,
      lineStyle: { width: 1.6, color: s.color },
      itemStyle: { color: s.color },
      areaStyle:
        props.showArea && s.area !== false
          ? {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: hexToRgba(s.color, 0.16) },
                { offset: 1, color: hexToRgba(s.color, 0.01) }
              ])
            }
          : undefined,
      data: s.data || []
    }))
  }
}

function render() {
  if (!chart) return
  chart.setOption(buildOption(), true)
}

onMounted(async () => {
  await nextTick()
  chart = echarts.init(el.value, null, { renderer: 'canvas' })
  render()
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
})

watch(() => props.series, render, { deep: true })

onBeforeUnmount(() => {
  observer && observer.disconnect()
  chart && chart.dispose()
  chart = null
})
</script>

<template>
  <div ref="el" class="chart" :style="{ height: height + 'px' }" />
</template>

<style scoped>
.chart {
  width: 100%;
}
</style>
