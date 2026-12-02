import { request } from './client'

/** 佐证册条目：获准原片及其核对状态、授权出处。 */
export type BookletEntry = {
  grant_id: number
  photo_id: number
  片号: string
  当前片号: string
  授权出处: string
  拍摄对象: string
  影像类型: string
  标签信息: string
  entry_kind: '原报' | '补片'
  granted_by: string
  granted_at: string
  verified: boolean
  verified_by: string
  verified_at: string
  archived: boolean
  eligible: boolean
  renumbered: boolean
}

export type CredentialPhoto = {
  grant_id: number
  photo_id: number
  片号: string
  授权出处: string
  拍摄对象: string
  verified_by: string
  verified_at: string
}

export type PublicationCredential = {
  credential_id: string
  publication_id: number
  research_id: number
  research_title: string
  issued_at: string
  issued_by: string
  used_photos: CredentialPhoto[]
}

export type Booklet = {
  research_id: number
  research_title: string
  status: string
  entries: BookletEntry[]
  verified_count: number
  pending_count: number
  credential: PublicationCredential | null
}

export type PublicationRequest = {
  id: number
  research_id: number
  requested_by: string
  created_at: string
  status: '待核' | '已发表'
  mode: string
  pending_photo_ids: number[]
  pending_片号: string[]
  credential: PublicationCredential | null
  resolved_at: string
  result_message: string
}

export type CitationRequest = {
  id: number
  research_id: number
  requester: string
  reason: string
  status: '等待复核' | '已登记'
  created_at: string
  resolved_at: string
  credential_id: string | null
  publication_id: number | null
  legacy: boolean
  credential_snapshot: {
    credential_id: string
    used_photos: CredentialPhoto[]
  } | null
  message?: string
  registerable?: boolean
  waiting?: boolean
}

async function send<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : `接口返回 ${response.status}`
    throw new Error(detail)
  }
  return body as T
}

export function fetchBooklet(researchId: number): Promise<Booklet> {
  return send(`/api/evidence/research/${researchId}/booklet`)
}

export function verifyBookletPhoto(researchId: number, photoId: number, editor: string) {
  return send<BookletEntry>(
    `/api/evidence/research/${researchId}/booklet/${photoId}/verify`,
    { method: 'POST', body: JSON.stringify({ editor }) },
  )
}

export function submitPublication(researchId: number, editor: string, mode: 'retain_pending' | 'publish_verified' = 'retain_pending') {
  return send<PublicationRequest>(
    `/api/evidence/research/${researchId}/publication`,
    { method: 'POST', body: JSON.stringify({ editor, mode }) },
  )
}

export function continuePublication(researchId: number, editor: string, usePhotoIds?: number[]) {
  return send<PublicationRequest>(
    `/api/evidence/research/${researchId}/publication/continue`,
    { method: 'POST', body: JSON.stringify({ editor, use_photo_ids: usePhotoIds ?? null }) },
  )
}

export function fetchPublicationRequests(researchId: number) {
  return send<{ research_id: number; requests: PublicationRequest[]; valid_credential: PublicationCredential | null }>(
    `/api/evidence/research/${researchId}/publication`,
  )
}

export function submitCitation(researchId: number, requester: string, reason: string) {
  return send<CitationRequest>(
    `/api/evidence/research/${researchId}/citation`,
    { method: 'POST', body: JSON.stringify({ requester, reason }) },
  )
}

export function continueCitation(citationId: number) {
  return send<CitationRequest>(`/api/evidence/citation/${citationId}/continue`, { method: 'POST' })
}

export function fetchCitations(researchId?: number): Promise<{ items: CitationRequest[]; total: number }> {
  const query = researchId ? `?research_id=${researchId}` : ''
  return send(`/api/evidence/citation${query}`)
}

export function openGrant(researchId: number, photoId: number, grantedBy: string, entryKind: '原报' | '补片' = '原报') {
  return send(
    '/api/evidence/grants',
    { method: 'POST', body: JSON.stringify({ research_id: researchId, photo_id: photoId, granted_by: grantedBy, entry_kind: entryKind }) },
  )
}

export function rearchivePhoto(photoId: number, newCode: string, operator: string) {
  return send(
    `/api/evidence/photos/${photoId}/rearchive`,
    { method: 'POST', body: JSON.stringify({ new_code: newCode, operator }) },
  )
}
