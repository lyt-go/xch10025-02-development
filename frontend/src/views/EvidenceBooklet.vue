<template>
  <section class="page evidence-page">
    <header class="page-head">
      <div>
        <h2>佐证册 · {{ booklet?.research_title ?? `研究成果 #${researchId}` }}</h2>
        <p class="page-desc">
          核对摄影组归档并获准用于本稿的原片；标记发表时只为已核对且授权有效的原片签发凭据，
          未核对的补片不会被计入。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" :to="`/research_output`">返回研究成果</RouterLink>
      </div>
    </header>

    <p v-if="errorMessage" class="error-banner" role="alert">{{ errorMessage }}</p>
    <p v-if="notice" class="notice-banner" role="status">{{ notice }}</p>

    <template v-if="booklet">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">佐证册原片</span>
          <strong class="stat-value">{{ booklet.entries.length }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已核对</span>
          <strong class="stat-value">{{ booklet.verified_count }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">待核对</span>
          <strong class="stat-value">{{ booklet.pending_count }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">有效发表凭据</span>
          <strong class="stat-value">{{ booklet.credential ? 1 : 0 }}</strong>
        </article>
      </div>

      <!-- 发表请求办理结果 -->
      <div v-for="req in requests" :key="req.id" class="request-card" :data-status="req.status">
        <div class="request-head">
          <span class="status-badge" :class="req.status === '已发表' ? 'badge-published' : 'badge-pending'">
            发表请求 #{{ req.id }}：{{ req.status }}
          </span>
          <span class="request-meta">发起人 {{ req.requested_by }} · {{ req.created_at }}</span>
        </div>
        <p class="request-message">{{ req.result_message || '办理中…' }}</p>
        <div v-if="req.status === '待核'" class="request-actions">
          <button class="btn primary" data-testid="continue-publication" :disabled="busy" @click="onContinuePublication">
            核对完成，继续原发表请求
          </button>
        </div>
      </div>

      <!-- 佐证册原片清单 -->
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>片号</th>
              <th>授权出处</th>
              <th>拍摄对象</th>
              <th>标签信息</th>
              <th>类型</th>
              <th>归档/资格</th>
              <th>核对状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in booklet.entries" :key="entry.grant_id" :data-testid="`grant-${entry.photo_id}`">
              <td>
                {{ entry.片号 }}
                <span v-if="entry.renumbered" class="renumber-tag">现号 {{ entry.当前片号 }}</span>
              </td>
              <td>{{ entry.授权出处 }}</td>
              <td>{{ entry.拍摄对象 }}</td>
              <td class="tag-cell">{{ entry.标签信息 }}</td>
              <td>
                <span class="kind-tag" :class="entry.entry_kind === '补片' ? 'kind-supplement' : 'kind-original'">
                  {{ entry.entry_kind }}
                </span>
              </td>
              <td>
                <span v-if="entry.eligible" class="ok-text">已归档·资格有效</span>
                <span v-else class="warn-text">资格失效</span>
              </td>
              <td>
                <span v-if="entry.verified" class="ok-text">
                  已核对（{{ entry.verified_by }} {{ entry.verified_at }}）
                </span>
                <span v-else class="warn-text">待核对</span>
              </td>
              <td>
                <button
                  v-if="!entry.verified && entry.eligible"
                  class="link"
                  :data-testid="`verify-${entry.photo_id}`"
                  :disabled="busy"
                  @click="onVerify(entry.photo_id)"
                >
                  核对原片及授权
                </button>
                <span v-else class="muted-text">—</span>
              </td>
            </tr>
            <tr v-if="!booklet.entries.length">
              <td colspan="8" class="empty-state">佐证册为空：尚无已归档且获准用于本稿的原片</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 发表操作 -->
      <div class="action-bar">
        <button
          class="btn primary"
          data-testid="mark-publication"
          :disabled="busy || !!booklet.credential"
          @click="onSubmitPublication('retain_pending')"
        >
          标记发表（未核对补片则保留申请）
        </button>
        <button
          class="btn"
          data-testid="publish-verified"
          :disabled="busy || !!booklet.credential || booklet.verified_count === 0"
          @click="onSubmitPublication('publish_verified')"
        >
          仅按已核对原片立即发表
        </button>
      </div>

      <!-- 发表凭据 -->
      <section v-if="booklet.credential" class="credential-box" data-testid="credential">
        <h3>发表凭据 {{ booklet.credential.credential_id }}</h3>
        <p class="muted-text">
          签发 {{ booklet.credential.issued_at }} · 签发人 {{ booklet.credential.issued_by }}
          · 凭据为发表时快照，原片重新归档换号不改变本凭据
        </p>
        <table class="data-table inner-table">
          <thead>
            <tr><th>发表时片号</th><th>授权出处</th><th>拍摄对象</th><th>核对人</th></tr>
          </thead>
          <tbody>
            <tr v-for="photo in booklet.credential.used_photos" :key="photo.grant_id">
              <td>{{ photo.片号 }}</td>
              <td>{{ photo.授权出处 }}</td>
              <td>{{ photo.拍摄对象 }}</td>
              <td>{{ photo.verified_by }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 引用端 -->
      <section class="citation-box">
        <h3>引用登记</h3>
        <form class="citation-form" @submit.prevent="onSubmitCitation">
          <input v-model="citationRequester" data-testid="citation-requester" placeholder="引用人" required />
          <input v-model="citationReason" data-testid="citation-reason" placeholder="引用用途（选填）" />
          <button class="btn primary" data-testid="submit-citation" :disabled="busy" type="submit">提交引用请求</button>
        </form>
        <div class="table-scroll">
          <table class="data-table inner-table">
            <thead>
              <tr><th>#</th><th>引用人</th><th>状态</th><th>凭据/片号与授权</th><th>办理说明</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in citations" :key="item.id" :data-testid="`citation-${item.id}`">
                <td>{{ item.id }}</td>
                <td>{{ item.requester }}</td>
                <td>
                  <span class="status-badge" :class="item.status === '已登记' ? 'badge-published' : 'badge-pending'">
                    {{ item.status }}
                  </span>
                  <span v-if="item.legacy" class="legacy-tag">升级前</span>
                </td>
                <td>
                  <template v-if="item.credential_snapshot">
                    <div v-for="photo in item.credential_snapshot.used_photos" :key="photo.grant_id" class="snapshot-line">
                      {{ photo.片号 }} / {{ photo.授权出处 }}
                    </div>
                  </template>
                  <span v-else class="warn-text">片号与授权未登记</span>
                </td>
                <td class="tag-cell">{{ item.message ?? '—' }}</td>
                <td>
                  <button
                    v-if="item.status === '等待复核'"
                    class="link"
                    :data-testid="`continue-citation-${item.id}`"
                    :disabled="busy"
                    @click="onContinueCitation(item.id)"
                  >
                    继续登记
                  </button>
                  <span v-else class="muted-text">—</span>
                </td>
              </tr>
              <tr v-if="!citations.length">
                <td colspan="6" class="empty-state">暂无引用请求</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import {
  continueCitation,
  continuePublication,
  fetchBooklet,
  fetchCitations,
  fetchPublicationRequests,
  submitCitation,
  submitPublication,
  verifyBookletPhoto,
  type Booklet,
  type CitationRequest,
  type PublicationRequest,
} from '@/api/evidence'

const route = useRoute()
const researchId = Number(route.params.id)

const booklet = ref<Booklet | null>(null)
const requests = ref<PublicationRequest[]>([])
const citations = ref<CitationRequest[]>([])
const busy = ref(false)
const errorMessage = ref('')
const notice = ref('')
const citationRequester = ref('')
const citationReason = ref('')

async function reload() {
  errorMessage.value = ''
  try {
    const [bookletData, publicationData, citationData] = await Promise.all([
      fetchBooklet(researchId),
      fetchPublicationRequests(researchId),
      fetchCitations(researchId),
    ])
    booklet.value = bookletData
    requests.value = publicationData.requests
    citations.value = citationData.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '佐证册读取失败'
  }
}

async function run(action: () => Promise<unknown>, success?: string) {
  busy.value = true
  errorMessage.value = ''
  notice.value = ''
  try {
    await action()
    if (success) notice.value = success
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    busy.value = false
  }
}

function onVerify(photoId: number) {
  void run(() => verifyBookletPhoto(researchId, photoId, '成果编辑'), '原片及授权已核对')
}

function onSubmitPublication(mode: 'retain_pending' | 'publish_verified') {
  void run(() => submitPublication(researchId, '成果编辑', mode))
}

function onContinuePublication() {
  void run(() => continuePublication(researchId, '成果编辑'))
}

function onSubmitCitation() {
  const requester = citationRequester.value.trim()
  if (!requester) {
    errorMessage.value = '请填写引用人'
    return
  }
  void run(async () => {
    const result = await submitCitation(researchId, requester, citationReason.value.trim())
    if (result.waiting) notice.value = result.message ?? '发表凭据待核，请等待复核，本次未记为已引用'
    citationRequester.value = ''
    citationReason.value = ''
  })
}

function onContinueCitation(citationId: number) {
  void run(() => continueCitation(citationId), '原引用请求已继续登记')
}

onMounted(reload)
</script>

<style scoped>
.evidence-page { display: block; }
.page-actions { display: flex; gap: 8px; }
.error-banner { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; padding: 10px 14px; border-radius: 8px; }
.notice-banner { background: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; padding: 10px 14px; border-radius: 8px; }
.request-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin: 12px 0; }
.request-card[data-status='待核'] { border-left: 4px solid #d97706; }
.request-card[data-status='已发表'] { border-left: 4px solid #16a34a; }
.request-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.request-meta { color: var(--muted); font-size: 12px; }
.request-message { margin: 8px 0 0; font-size: 13px; }
.request-actions { margin-top: 10px; }
.status-badge { display: inline-block; padding: 2px 10px; border-radius: 10px; font-size: 12px; font-weight: 600; }
.badge-published { background: #dcfce7; color: #166534; }
.badge-pending { background: #fef3c7; color: #92400e; }
.kind-tag { padding: 1px 8px; border-radius: 8px; font-size: 12px; }
.kind-original { background: #e0e7ff; color: #3730a3; }
.kind-supplement { background: #ffedd5; color: #9a3412; }
.renumber-tag { display: block; color: #b45309; font-size: 11px; margin-top: 2px; }
.ok-text { color: #166534; font-size: 12px; }
.warn-text { color: #b45309; font-size: 12px; }
.muted-text { color: var(--muted); font-size: 12px; }
.tag-cell { font-size: 12px; color: #475569; }
.action-bar { display: flex; gap: 10px; margin: 16px 0; flex-wrap: wrap; }
.credential-box, .citation-box {
  background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin: 16px 0;
}
.credential-box h3, .citation-box h3 { margin: 0 0 8px; font-size: 16px; }
.inner-table { margin-top: 10px; }
.snapshot-line { font-size: 12px; padding: 2px 0; }
.legacy-tag { margin-left: 6px; background: #e2e8f0; color: #475569; border-radius: 8px; padding: 1px 6px; font-size: 11px; }
.citation-form { display: flex; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.citation-form input {
  border: 1px solid #9eafa4; border-radius: 6px; padding: 8px 10px; min-width: 180px;
}
</style>
