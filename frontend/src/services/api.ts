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
    height?: number
    fps?: number
    video_codec?: string
    audio_codec?: string
    bitrate_kbps?: number
    size_bytes?: number
    filesize_approx?: number
    estimated_size_bytes?: number
    size_source?: 'exact' | 'approximate' | 'bitrate' | null
    has_video: boolean
    has_audio: boolean
    mime_type?: string
  }>
}

export interface DownloadJob {
  id: string
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'expired'
  progress: number
  progress_stage: string
  downloaded_bytes: number
  total_bytes: number | null
  download_speed_bps: number | null
  eta_seconds: number | null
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

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      const body: unknown = error.response.data
      if (typeof body === 'object' && body !== null && 'detail' in body) {
        const detail = body.detail
        if (typeof detail === 'object' && detail !== null && 'code' in detail
          && ['invalid_token', 'authentication_required', 'invalid_user'].includes(String(detail.code))) {
          localStorage.removeItem('mediaflow_token')
          window.dispatchEvent(new Event('mediaflow:auth-invalid'))
        }
      }
    }
    return Promise.reject(error)
  },
)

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
  sourceFormatId?: string,
  audioFormatId?: string,
): Promise<DownloadJob> {
  const response = await api.post<DownloadJob>('/downloads/jobs', {
    url,
    format,
    quality,
    source_format_id: sourceFormatId,
    audio_format_id: audioFormatId,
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
