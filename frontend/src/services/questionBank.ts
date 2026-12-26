import { requestFormData, requestJson } from './client'

export interface QuestionBankItem {
  id: string
  role_slug: string
  question: string
  reference_answer: string
  source_filename: string
  version: number
  created_at: string
}

export interface QuestionBankList {
  role_slug: string
  version: number
  items: QuestionBankItem[]
}

export interface QuestionBankImportResult {
  role_slug: string
  version: number
  added: number
  skipped: number
  duplicate_file: boolean
  indexed: boolean
  items: QuestionBankItem[]
}

export function listQuestionBank(token: string, role: string) {
  return requestJson<QuestionBankList>(`/api/question-bank?role=${encodeURIComponent(role)}`, {}, token)
}

export function importQuestionBank(token: string, role: string, file: File) {
  const formData = new FormData()
  formData.append('role', role)
  formData.append('file', file)
  return requestFormData<QuestionBankImportResult>('/api/question-bank', formData, token)
}

export function deleteQuestionBankItem(token: string, itemId: string) {
  return requestJson<{ ok: boolean }>(`/api/question-bank/${itemId}`, { method: 'DELETE' }, token)
}
