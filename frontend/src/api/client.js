import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 120000, // 2 min — analysis takes time
})

export async function analyzeResume(file) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post('/analyze', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function getTrends() {
  const { data } = await api.get('/trends')
  return data
}

export async function getStats() {
  const { data } = await api.get('/stats')
  return data
}

export async function triggerIngest() {
  const { data } = await api.post('/ingest')
  return data
}
