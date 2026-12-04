/** 图版管理专用接口：图版比对视图、对外凭据、制版工作台与回签补齐。 */
import { request } from './client'

export type CaptureBrief = {
  采集编号: string
  关联藏品: string
  版本类型: string
  采集方式: string
  分辨率: string
  对外交付件: string
  操作人: string
  采集日期: string
  status: string
  馆内母版路径?: string
  母版调阅范围?: string
}

export type ComparePlate = {
  图号: string
  图版名称: string
  裁切范围: string
  裁切锁定: boolean
  用图选择: string
  status: string
  制版回执编号: string
  采用采集: CaptureBrief | null
  补拍版本: CaptureBrief | null
  补拍用途: string
  试印出处: string
}

export type ManifestGroup = {
  清单编号: string
  稿件标题: string
  图版总数: number
  已回执页数: number
  已确认页数: number
  待补齐图号: string[]
  工作台状态: string
  用图选择: string
}

export type PlateCredential = {
  清单编号: string
  图号: string
  图版名称: string
  采集编号: string
  裁切范围: string
  用图选择: string
  试印出处: string
  采集凭据: CaptureBrief
}

async function parse<T>(response: Response): Promise<T> {
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(body.detail ?? `接口返回 ${response.status}`)
  }
  return body as T
}

export async function fetchManifests(): Promise<ManifestGroup[]> {
  const response = await request('/api/plate/manifests')
  const body = await parse<{ manifests: ManifestGroup[] }>(response)
  return body.manifests
}

export async function fetchComparison(manifestId: string): Promise<{
  清单编号: string
  稿件标题: string
  工作台状态: string
  plates: ComparePlate[]
}> {
  const response = await request(`/api/plate/compare/${encodeURIComponent(manifestId)}`)
  return parse(response)
}

export async function reopenWorkbench(manifestId: string): Promise<{
  message: string
  reopened: { 图号: string; message: string }[]
  skipped: { 图号: string; status: string; 制版回执编号: string }[]
}> {
  const response = await request(`/api/plate/manifests/${encodeURIComponent(manifestId)}/reopen`, {
    method: 'POST',
    body: JSON.stringify({ action: '回签重投' }),
  })
  return parse(response)
}

export async function registerReceipt(entryId: number, receiptNo: string): Promise<unknown> {
  const response = await request(`/api/plate/plates/${entryId}/receipt`, {
    method: 'POST',
    body: JSON.stringify({ action: '登记制版回执', values: { 制版回执编号: receiptNo } }),
  })
  return parse(response)
}

export async function completePlate(entryId: number): Promise<unknown> {
  const response = await request(`/api/plate/plates/${entryId}/complete`, {
    method: 'POST',
  })
  return parse(response)
}

/** 下载给刊物的凭据（JSON），前端再做一次母版字段断言后落盘。 */
export async function downloadCredentials(manifestId: string): Promise<PlateCredential[]> {
  const response = await request(`/api/plate/credentials/${encodeURIComponent(manifestId)}`)
  const body = await parse<{ credentials: PlateCredential[]; message: string }>(response)
  const serialized = JSON.stringify(body)
  if (serialized.includes('/archive/master') || serialized.includes('馆内母版路径')) {
    throw new Error('对外凭据检出馆内母版，已拦截下载')
  }
  const blob = new Blob([JSON.stringify(body, null, 2)], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${manifestId}-刊物凭据.json`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
  return body.credentials
}
