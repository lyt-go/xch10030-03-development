<template>
  <section class="page" data-module="plate-workbench">
    <header class="page-head">
      <div>
        <h2>图版比对视图</h2>
        <p class="page-desc">
          登记稿件采用的采集版本与原裁切并签出投稿图版清单；馆内母版仅供比对，下载给刊物的凭据不含母版。
          制版按页回执，缺件凭印厂原回签补齐，已签过的其他页继续有效。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="refresh-plate" type="button" @click="loadAll">刷新比对</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>
    <p v-if="successMessage" class="success-text" role="status">{{ successMessage }}</p>

    <!-- 清单工作台 -->
    <h3>投稿图版清单与制版工作台</h3>
    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>清单编号</th>
            <th>稿件标题</th>
            <th>图版总数</th>
            <th>已回执页</th>
            <th>已确认页</th>
            <th>待补齐图号</th>
            <th>工作台状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="group in manifests"
            :key="group.清单编号"
            :class="{ selected: group.清单编号 === selectedManifest }"
            :data-testid="`manifest-${group.清单编号}`"
          >
            <td>{{ group.清单编号 }}</td>
            <td>{{ group.稿件标题 }}</td>
            <td>{{ group.图版总数 }}</td>
            <td>{{ group.已回执页数 }}</td>
            <td>{{ group.已确认页数 }}</td>
            <td>
              <span v-if="group.待补齐图号.length" class="badge danger">
                {{ group.待补齐图号.join('、') }}
              </span>
              <span v-else class="muted">无</span>
            </td>
            <td><span class="badge" :class="statusBadge(group.工作台状态)">{{ group.工作台状态 }}</span></td>
            <td class="row-actions">
              <button class="link" type="button" @click="selectManifest(group.清单编号)">打开比对</button>
            </td>
          </tr>
          <tr v-if="!manifests.length">
            <td colspan="8" class="empty-state">暂无投稿图版清单</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 比对详情 -->
    <template v-if="comparison">
      <header class="compare-head">
        <div>
          <h3>图版比对：{{ comparison.清单编号 }} — {{ comparison.稿件标题 }}</h3>
          <p class="muted">
            工作台：<span class="badge" :class="statusBadge(comparison.工作台状态)">{{ comparison.工作台状态 }}</span>
            ｜ 用图选择：<strong>原裁切</strong>（补拍仅校样对照）
          </p>
        </div>
        <div class="page-actions">
          <button
            class="btn"
            data-testid="download-credentials"
            type="button"
            :disabled="busy"
            @click="onDownloadCredentials"
          >
            下载刊物凭据（不含母版）
          </button>
          <button
            v-if="missingFigures.length"
            class="btn primary"
            data-testid="reopen-workbench"
            type="button"
            :disabled="busy"
            @click="onReopen"
          >
            重开制版工作台（{{ missingFigures.length }}张缺件）
          </button>
        </div>
      </header>

      <div v-for="plate in comparison.plates" :key="plate.图号" class="plate-card" :data-testid="`plate-${plate.图号}`">
        <div class="plate-title">
          <strong>{{ plate.图号 }} · {{ plate.图版名称 }}</strong>
          <span class="badge" :class="statusBadge(plate.status)">{{ plate.status }}</span>
          <span v-if="plate.裁切锁定" class="badge info">裁切已锁定</span>
        </div>
        <div class="plate-grid">
          <div class="plate-col adopted">
            <h4>采用采集（实际制版）</h4>
            <template v-if="plate.采用采集">
              <p><span>采集编号</span>{{ plate.采用采集.采集编号 }}（{{ plate.采用采集.版本类型 }}）</p>
              <p><span>采集方式</span>{{ plate.采用采集.采集方式 }} / {{ plate.采用采集.分辨率 }}</p>
              <p><span>对外交付件</span><code>{{ plate.采用采集.对外交付件 }}</code></p>
              <p class="master-only">
                <span>馆内母版</span>
                <code>{{ plate.采用采集.馆内母版路径 }}</code>
                <em class="badge danger">仅馆内调阅</em>
              </p>
            </template>
            <p v-else class="muted">未登记采集</p>
          </div>
          <div class="plate-col reshoot">
            <h4>补拍版本（校样对照）</h4>
            <template v-if="plate.补拍版本">
              <p><span>采集编号</span>{{ plate.补拍版本.采集编号 }}（{{ plate.补拍版本.版本类型 }}）</p>
              <p><span>采集方式</span>{{ plate.补拍版本.采集方式 }} / {{ plate.补拍版本.分辨率 }}</p>
              <p><span>对外交付件</span><code>{{ plate.补拍版本.对外交付件 }}</code></p>
              <p class="muted">{{ plate.补拍用途 }}</p>
            </template>
            <p v-else class="muted">无补拍版本</p>
          </div>
          <div class="plate-col meta">
            <h4>裁切与制版凭据</h4>
            <p><span>裁切范围</span>{{ plate.裁切范围 }}</p>
            <p><span>用图选择</span>{{ plate.用图选择 }}</p>
            <p><span>制版回执</span>{{ plate.制版回执编号 || '未取得' }}</p>
            <p><span>试印出处</span>{{ plate.试印出处 || '待签出后登记' }}</p>
            <div class="plate-actions">
              <button
                v-if="canRegisterReceipt(plate.status)"
                class="btn"
                type="button"
                :disabled="busy"
                @click="openReceipt(plate.图号)"
              >
                登记制版回执
              </button>
              <button
                v-if="canComplete(plate.status)"
                class="btn primary"
                type="button"
                :disabled="busy"
                @click="onComplete(plate.图号)"
              >
                补齐制版（原回签）
              </button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- 回执登记弹窗 -->
    <div v-if="receiptFigure" class="modal-backdrop" data-testid="receipt-modal">
      <form class="modal" @submit.prevent="submitReceipt">
        <h3>登记正式制版回执 — {{ receiptFigure }}</h3>
        <label class="create-field">
          <span>制版回执编号</span>
          <input v-model="receiptNo" data-testid="receipt-no" placeholder="如 PR-7704" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="receiptFigure = ''">取消</button>
          <button class="btn primary" data-testid="receipt-submit" type="submit" :disabled="busy">确认登记</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  completePlate,
  downloadCredentials,
  fetchComparison,
  fetchManifests,
  registerReceipt,
  reopenWorkbench,
} from '@/api/plate-service'
import type { ComparePlate, ManifestGroup } from '@/api/plate-service'
import type { EntryRow } from '@/data/types'

const manifests = ref<ManifestGroup[]>([])
const selectedManifest = ref('')
const comparison = ref<{
  清单编号: string
  稿件标题: string
  工作台状态: string
  plates: ComparePlate[]
} | null>(null)
const entryIdByFigure = ref<Record<string, number>>({})
const errorMessage = ref('')
const successMessage = ref('')
const busy = ref(false)
const receiptFigure = ref('')
const receiptNo = ref('')

const missingFigures = computed(
  () => manifests.value.find((g) => g.清单编号 === selectedManifest.value)?.待补齐图号 ?? [],
)

function statusBadge(status: string): string {
  if (status.includes('待补齐') || status.includes('挂起')) return 'danger'
  if (status.includes('重开') || status.includes('制版中') || status.includes('受理')) return 'warning'
  if (status.includes('锁定') || status.includes('确认') || status.includes('归档') || status.includes('已发表')) return 'ok'
  return 'info'
}

function canRegisterReceipt(status: string): boolean {
  return ['试印清单已寄出', '制版中', '待补齐'].includes(status)
}

function canComplete(status: string): boolean {
  return ['制版中', '待补齐'].includes(status)
}

function flash(message: string, ok: boolean) {
  errorMessage.value = ok ? '' : message
  successMessage.value = ok ? message : ''
}

async function loadAll() {
  try {
    manifests.value = await fetchManifests()
    if (selectedManifest.value) await selectManifest(selectedManifest.value)
  } catch (error) {
    flash(error instanceof Error ? error.message : '图版数据读取失败', false)
  }
}

async function selectManifest(manifestId: string) {
  selectedManifest.value = manifestId
  comparison.value = null
  try {
    const [detail, rows] = await Promise.all([
      fetchComparison(manifestId),
      listEntries('submission_plate', { 清单编号: manifestId }),
    ])
    comparison.value = detail
    entryIdByFigure.value = Object.fromEntries(
      (rows.items as EntryRow[]).map((row) => [String(row['图号']), Number(row.id)]),
    )
  } catch (error) {
    flash(error instanceof Error ? error.message : '比对视图打开失败', false)
  }
}

async function onReopen() {
  if (!selectedManifest.value || busy.value) return
  busy.value = true
  try {
    const result = await reopenWorkbench(selectedManifest.value)
    flash(`${result.message}；重投图号：${result.reopened.map((r) => r.图号).join('、')}`, true)
    await loadAll()
  } catch (error) {
    flash(error instanceof Error ? error.message : '工作台重开失败', false)
  } finally {
    busy.value = false
  }
}

async function onDownloadCredentials() {
  if (!selectedManifest.value || busy.value) return
  busy.value = true
  try {
    const credentials = await downloadCredentials(selectedManifest.value)
    flash(`刊物凭据已下载（${credentials.length}份），母版字段已剔除`, true)
  } catch (error) {
    flash(error instanceof Error ? error.message : '凭据下载失败', false)
  } finally {
    busy.value = false
  }
}

function openReceipt(figure: string) {
  receiptFigure.value = figure
  receiptNo.value = ''
  errorMessage.value = ''
}

async function submitReceipt() {
  const entryId = entryIdByFigure.value[receiptFigure.value]
  if (!entryId) {
    flash('未找到该图版的登记记录', false)
    return
  }
  busy.value = true
  try {
    const figure = receiptFigure.value
    await registerReceipt(entryId, receiptNo.value.trim())
    receiptFigure.value = ''
    flash(`图号${figure}正式制版回执已登记，该页版面锁定`, true)
    await loadAll()
  } catch (error) {
    flash(error instanceof Error ? error.message : '回执登记失败', false)
  } finally {
    busy.value = false
  }
}

async function onComplete(figure: string) {
  const entryId = entryIdByFigure.value[figure]
  if (!entryId) {
    flash('未找到该图版的登记记录', false)
    return
  }
  busy.value = true
  try {
    await completePlate(entryId)
    flash(`图号${figure}已凭印厂原回签补齐制版手续，其他已签页保持有效`, true)
    await loadAll()
  } catch (error) {
    flash(error instanceof Error ? error.message : '制版补齐失败', false)
  } finally {
    busy.value = false
  }
}

onMounted(loadAll)
</script>

<style scoped>
.success-text { color: #16a34a; }
.muted { color: var(--muted); font-size: 12px; }
.compare-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
  margin: 24px 0 12px;
}
.compare-head h3 { margin: 0 0 6px; }
.badge {
  display: inline-block;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  background: #f0f2f5;
  color: #475569;
  margin-left: 4px;
}
.badge.danger { background: #fee2e2; color: #dc2626; }
.badge.warning { background: #fef3c7; color: #d97706; }
.badge.ok { background: #dcfce7; color: #16a34a; }
.badge.info { background: #dbeafe; color: #2563eb; }
tr.selected { background: #f8fafc; }
.plate-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 14px;
  background: #fff;
}
.plate-title { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; }
.plate-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 14px;
}
@media (max-width: 1000px) {
  .plate-grid { grid-template-columns: 1fr; }
}
.plate-col {
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
}
.plate-col.adopted { background: #f0f9ff; border: 1px solid #bae6fd; }
.plate-col.reshoot { background: #f8fafc; border: 1px solid #e2e8f0; }
.plate-col.meta { background: #fffbeb; border: 1px solid #fde68a; }
.plate-col h4 { margin: 0 0 8px; font-size: 13px; }
.plate-col p { margin: 4px 0; line-height: 1.5; }
.plate-col p span { display: inline-block; min-width: 64px; color: var(--muted); }
.plate-col code { font-size: 11px; word-break: break-all; }
.master-only { border-top: 1px dashed #fecaca; padding-top: 6px; margin-top: 6px; }
.plate-actions { margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; }
</style>
