export const REALTIME_EVENT_TYPES = ['STREAM', 'INTERRUPT', 'RESUME', 'HEARTBEAT', 'ACK'] as const

export type ReplayMessage = {
  id: string
  seq: number
  role: string
  kind: string
  content: string
}

export function buildResumeMessage(sessionId: string, lastSeq: number) {
  return { type: 'RESUME' as const, session_id: sessionId, last_seq: lastSeq }
}

export function buildHeartbeat(sessionId: string) {
  return { type: 'HEARTBEAT' as const, session_id: sessionId }
}

export function realtimeUrl(token: string, apiBase = ''): string {
  const origin = apiBase.startsWith('http') ? apiBase : window.location.origin
  const url = new URL('/api/v3/realtime', origin)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.searchParams.set('token', token)
  return url.toString()
}
