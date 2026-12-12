import axios from 'axios'

export interface MediaAnalysis {
  id: string
  title: string
  platform: string
  duration_seconds: number | null
  thumbnail_url?: string
  download_available: boolean
  metadata_only?: boolean
  availability_message?: string | null
  availability_code?: string | null
  formats: Array<{
    id: string
    container: string
    quality?: string
    size_bytes?: number
    mime_type?: string
  }>
}

export interface DownloadJob {
  id: string
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'expired'
  progress: number
  requested_format: string | null
  requested_quality: string | null
  actual_size_bytes: number | null
  expires_at: string | null
  error_code?: string | null
  error_message?: string | null
}

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '/api/v1',
  // URL analysis can take longer when the source responds slowly. A timed-out
  // create request may still have been accepted by the backend.
  timeout: 90_000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('mediaflow_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

export interface AuthToken {
  access_token: string
  token_type: string
}

export async function login(email: string, password: string): Promise<AuthToken> {
  const response = await api.post<AuthToken>('/auth/login', { email, password })
  return response.data
}

export async function register(
  email: string,
  display_name: string,
  password: string,
): Promise<AuthToken> {
  const response = await api.post<AuthToken>('/auth/register', {
    email,
    display_name,
    password,
  })
  return response.data
}

export async function getYoutubeSessionStatus(): Promise<{ connected: boolean }> {
  const response = await api.get<{ connected: boolean }>('/users/me/youtube-session')
  return response.data
}

export async function connectYoutubeSession(cookieFile: File): Promise<{ connected: boolean }> {
  const form = new FormData()
  form.append('cookie_export', cookieFile)
  const response = await api.put<{ connected: boolean }>('/users/me/youtube-session', form)
  return response.data
}

export async function removeYoutubeSession(): Promise<void> {
  await api.delete('/users/me/youtube-session')
}

export async function analyzeMedia(url: string): Promise<MediaAnalysis> {
  const response = await api.post<MediaAnalysis>('/media/analyze', { url })
  return response.data
}

export async function createDownloadJob(
  url: string,
  format: string,
  quality: string,
): Promise<DownloadJob> {
  const response = await api.post<DownloadJob>('/downloads/jobs', {
    url,
    format,
    quality,
  })
  return response.data
}

export async function uploadMediaFile(
  file: File,
  outputFormat: string,
  quality: string,
): Promise<DownloadJob> {
  const form = new FormData()
  form.append('file', file)
  form.append('output_format', outputFormat)
  form.append('quality', quality)
  const response = await api.post<DownloadJob>('/uploads/jobs', form)
  return response.data
}

export async function getDownloadJob(jobId: string): Promise<DownloadJob> {
  const response = await api.get<DownloadJob>(`/downloads/jobs/${jobId}`)
  return response.data
}

export async function getDownloadHistory(): Promise<DownloadJob[]> {
  const response = await api.get<DownloadJob[]>('/downloads/jobs')
  return response.data
}
