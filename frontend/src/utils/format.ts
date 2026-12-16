export function formatDate(value: string | null | undefined, withSeconds = false): string {
  if (!value) return '—'
  const date = new Date(value.endsWith('Z') || value.includes('+') ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: withSeconds ? '2-digit' : undefined,
    hour12: false,
  }).format(date)
}

export function formatFullDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value.endsWith('Z') || value.includes('+') ? value : `${value}Z`)
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

export function statusLabel(status: string): string {
  return (
    {
      healthy: '正常',
      success: '通过',
      pass: '通过',
      warning: '风险',
      critical: '严重',
      failed: '失败',
      partial: '部分完成',
      pending: '排队中',
      running: '执行中',
      error: '执行异常',
      skipped: '已跳过',
      unknown: '未知',
      open: '待处理',
      acknowledged: '处理中',
      resolved: '已解决',
      ignored: '已忽略',
      info: '提示',
      firing: '触发中',
      suppressed: '已静默/抑制',
      untriaged: '待初筛',
      confirmed: '已确认',
      active: '活跃',
    }[status] || status
  )
}

export function severityLabel(severity: string): string {
  return { critical: '严重', warning: '风险', info: '提示' }[severity] || severity
}

