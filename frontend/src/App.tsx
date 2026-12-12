import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Check,
  Clock3,
  Download,
  FileAudio,
  Layers3,
  Link2,
  LockKeyhole,
  Menu,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
  Zap,
} from 'lucide-react'
import {
  analyzeMedia,
  connectYoutubeSession,
  createDownloadJob,
  getYoutubeSessionStatus,
  getDownloadJob,
  getDownloadHistory,
  login,
  register,
  removeYoutubeSession,
  uploadMediaFile,
  type DownloadJob,
  type MediaAnalysis,
} from './services/api'

const platforms = ['YouTube', 'Facebook', 'TikTok', 'Instagram', 'X', 'Vimeo', 'Reddit']

const features = [
  {
    icon: Link2,
    title: 'Authorized media',
    text: 'Analyze public media or files you own with clear source and access controls.',
  },
  {
    icon: Layers3,
    title: 'Format control',
    text: 'Choose only formats and qualities actually offered by the media source.',
  },
  {
    icon: Zap,
    title: 'Fast processing',
    text: 'Queue conversions in the background and track progress in one place.',
  },
  {
    icon: ShieldCheck,
    title: 'Private by design',
    text: 'Expiring downloads, secure storage, and automatic temporary-file cleanup.',
  },
]

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function getApiErrorMessage(error: unknown, fallback: string): string {
  if (!isRecord(error) || !isRecord(error.response) || !isRecord(error.response.data)) {
    return fallback
  }

  const { detail, message } = error.response.data
  if (typeof detail === 'string') return detail
  if (isRecord(detail) && typeof detail.message === 'string') return detail.message
  if (typeof message === 'string') return message
  return fallback
}

function getApiErrorCode(error: unknown): string | undefined {
  if (!isRecord(error) || !isRecord(error.response) || !isRecord(error.response.data)) {
    return undefined
  }
  const detail = error.response.data.detail
  return isRecord(detail) && typeof detail.code === 'string' ? detail.code : undefined
}

function getCreateJobErrorMessage(error: unknown): string {
  if (isRecord(error) && typeof error.code === 'string') {
    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      return 'The request timed out. A job may still have been queued; check Recent activity before retrying.'
    }
    if (error.code === 'ERR_NETWORK') {
      return 'MediaFlow could not confirm the response. Check Recent activity before retrying; the job may already be queued.'
    }
  }
  return getApiErrorMessage(error, 'Could not create the job. Check that the backend is running and try again.')
}

function formatBytes(bytes: number | null | undefined): string {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes < 0) return 'Size unavailable'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`
}

function formatOptionSize(item: MediaAnalysis['formats'][number]): string {
  const bytes = item.estimated_size_bytes ?? item.size_bytes ?? item.filesize_approx
  if (bytes == null) return 'Size unknown'
  return item.size_source === 'exact' ? formatBytes(item.size_bytes) : `~${formatBytes(bytes)}`
}

function formatResolution(height?: number): string {
  if (!height) return 'Audio'
  if (height >= 2160) return `${height}p 4K`
  if (height >= 1440) return `${height}p 2K`
  if (height >= 1080) return `${height}p Full HD`
  if (height >= 720) return `${height}p HD`
  return `${height}p`
}

function sourceFormatLabel(item: MediaAnalysis['formats'][number]): string {
  const details = [formatResolution(item.height), item.container.toUpperCase()]
  if (item.video_codec) details.push(item.video_codec)
  if (item.fps) details.push(`${item.fps} FPS`)
  details.push(item.has_audio ? 'Audio included' : item.has_video ? 'Separate audio' : (item.audio_codec ?? 'Audio'))
  return details.join(' · ')
}

function progressStageLabel(stage: string): string {
  const labels: Record<string, string> = {
    pending: 'Queued',
    preparing_download: 'Preparing download',
    downloading: 'Downloading',
    merging_audio_video: 'Merging audio and video',
    converting: 'Finalizing file',
    finalizing: 'Finalizing file',
    download_ready: 'Download ready',
    failed: 'Processing failed',
  }
  return labels[stage] ?? 'Processing'
}

function App() {
  const analysisRequestRef = useRef(0)
  const [url, setUrl] = useState('')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [analysis, setAnalysis] = useState<MediaAnalysis | null>(null)
  const [error, setError] = useState('')
  const [job, setJob] = useState<DownloadJob | null>(null)
  const [creatingJob, setCreatingJob] = useState(false)
  const [uploadFile, setUploadFile] = useState<File | null>(null)
  const [uploadFormat, setUploadFormat] = useState('mp3')
  const [uploading, setUploading] = useState(false)
  const [format, setFormat] = useState('mp4')
  const [conversionQuality, setConversionQuality] = useState('medium')
  const [sourceFormatId, setSourceFormatId] = useState('')
  const [audioFormatId, setAudioFormatId] = useState('')
  const [history, setHistory] = useState<DownloadJob[]>([])
  const [authOpen, setAuthOpen] = useState(false)
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login')
  const [authEmail, setAuthEmail] = useState('')
  const [authPassword, setAuthPassword] = useState('')
  const [authName, setAuthName] = useState('')
  const [authenticated, setAuthenticated] = useState(Boolean(localStorage.getItem('mediaflow_token')))
  const [youtubeSessionConnected, setYoutubeSessionConnected] = useState(false)
  const [youtubeCookieFile, setYoutubeCookieFile] = useState<File | null>(null)
  const [youtubeSessionBusy, setYoutubeSessionBusy] = useState(false)
  const selectedSourceFormat = analysis?.formats.find((item) => item.id === sourceFormatId)
  const selectedAudioFormat = analysis?.formats.find((item) => item.id === audioFormatId)
  const videoSourceFormats = analysis?.formats.filter((item) => item.has_video) ?? []
  const audioSourceFormats = analysis?.formats.filter((item) => item.has_audio && !item.has_video) ?? []
  const selectableSourceFormats = videoSourceFormats.length ? videoSourceFormats : audioSourceFormats
  const audioOutputSelected = ['mp3', 'wav', 'aac', 'flac'].includes(format)
  const estimatedDownloadBytes = audioOutputSelected
    ? selectedAudioFormat
      ? (selectedAudioFormat.estimated_size_bytes ?? selectedAudioFormat.size_bytes ?? selectedAudioFormat.filesize_approx ?? 0)
      : selectedSourceFormat?.mime_type?.startsWith('audio/')
        ? (selectedSourceFormat.estimated_size_bytes ?? selectedSourceFormat.size_bytes ?? selectedSourceFormat.filesize_approx ?? 0)
        : 0
    : selectedSourceFormat
      ? (selectedSourceFormat.estimated_size_bytes ?? selectedSourceFormat.size_bytes ?? selectedSourceFormat.filesize_approx ?? 0)
        + (selectedSourceFormat.has_video && !selectedSourceFormat.has_audio
          ? (selectedAudioFormat?.estimated_size_bytes ?? selectedAudioFormat?.size_bytes ?? selectedAudioFormat?.filesize_approx ?? 0)
          : 0)
      : 0
  const sizeIsEstimated = audioOutputSelected
    ? selectedAudioFormat
      ? selectedAudioFormat.size_source !== 'exact' || selectedAudioFormat.container !== format
      : selectedSourceFormat?.mime_type?.startsWith('audio/') !== true
    : (Boolean(selectedSourceFormat?.has_video && !selectedSourceFormat.has_audio && audioSourceFormats.length > 0)
      || selectedSourceFormat?.size_source !== 'exact'
      || (selectedAudioFormat && selectedAudioFormat.size_source !== 'exact')
      || Boolean(selectedSourceFormat && selectedSourceFormat.container !== format))

  useEffect(() => {
    if (!authenticated) return
    getYoutubeSessionStatus().then((result) => setYoutubeSessionConnected(result.connected)).catch(() => setYoutubeSessionConnected(false))
  }, [authenticated])

  useEffect(() => {
    const clearInvalidSession = () => {
      setAuthenticated(false)
      setYoutubeSessionConnected(false)
    }
    window.addEventListener('mediaflow:auth-invalid', clearInvalidSession)
    return () => window.removeEventListener('mediaflow:auth-invalid', clearInvalidSession)
  }, [])

  useEffect(() => {
    function receiveSharedUrl() {
      const params = new URLSearchParams(window.location.hash.slice(1))
      const sharedUrl = params.get('mediaUrl')
      if (!sharedUrl) return
      const shouldAnalyze = params.get('analyze') === '1'
      setUrl(sharedUrl)
      window.history.replaceState(null, document.title, `${window.location.pathname}${window.location.search}`)
      if (shouldAnalyze) void runAnalysis(sharedUrl)
    }

    receiveSharedUrl()
    window.addEventListener('hashchange', receiveSharedUrl)
    return () => window.removeEventListener('hashchange', receiveSharedUrl)
  }, [])

  useEffect(() => {
    getDownloadHistory()
      .then(setHistory)
      .catch(() => setHistory([]))
  }, [])

  useEffect(() => {
    if (!job || ['completed', 'failed', 'expired'].includes(job.status)) return
    const timer = window.setInterval(async () => {
      try {
        const updated = await getDownloadJob(job.id)
        setJob(updated)
      } catch {
        setJob((current) => current ? { ...current, status: 'failed' } : current)
      }
    }, 2000)
    return () => window.clearInterval(timer)
  }, [job])

  async function runAnalysis(targetUrl: string) {
    const requestId = ++analysisRequestRef.current
    setUrl(targetUrl)
    setError('')
    setAnalysis(null)
    setLoading(true)
    try {
      const result = await analyzeMedia(targetUrl)
      if (requestId !== analysisRequestRef.current) return
      setAnalysis(result)
      const videoFormats = result.formats.filter((item) => item.has_video)
      const preferredVideo = videoFormats.find((item) => item.container === 'mp4' && item.video_codec?.startsWith('avc1'))
        ?? videoFormats.find((item) => item.container === 'mp4')
        ?? [...videoFormats].sort((left, right) => (right.height ?? 0) - (left.height ?? 0))[0]
      const audioFormats = result.formats.filter((item) => item.has_audio && !item.has_video)
      const preferredAudio = [...audioFormats].sort((left, right) => (right.bitrate_kbps ?? 0) - (left.bitrate_kbps ?? 0))[0]
      const firstSource = preferredVideo ?? preferredAudio ?? result.formats[0]
      setSourceFormatId(firstSource?.id ?? '')
      setAudioFormatId(preferredAudio?.id ?? '')
      setFormat(videoFormats.length ? 'mp4' : 'mp3')
    } catch (requestError) {
      if (requestId !== analysisRequestRef.current) return
      setError(getApiErrorMessage(
        requestError,
        'The API is unavailable. Start the backend before analyzing media.',
      ))
    } finally {
      if (requestId === analysisRequestRef.current) setLoading(false)
    }
  }

  async function handleAnalyze(event: FormEvent) {
    event.preventDefault()
    await runAnalysis(url)
  }

  async function handleCreateJob() {
    if (creatingJob) return
    if (!analysis?.download_available) {
      setError('This provider only supports metadata preview; downloads are unavailable.')
      return
    }

    setError('')
    setJob(null)
    setCreatingJob(true)
    try {
      const mergeAudioId = audioOutputSelected || (selectedSourceFormat?.has_video && !selectedSourceFormat.has_audio)
        ? audioFormatId || undefined
        : undefined
      const created = await createDownloadJob(url, format, conversionQuality, sourceFormatId, mergeAudioId)
      setJob(created)
      setHistory((current) => [created, ...current])
    } catch (requestError) {
      if (getApiErrorCode(requestError) === 'download_unavailable') {
        setAnalysis((current) => current
          ? { ...current, download_available: false, formats: [] }
          : current)
      }
      setError(getCreateJobErrorMessage(requestError))
    } finally {
      setCreatingJob(false)
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    if (!uploadFile) {
      setError('Choose an audio or video file first.')
      return
    }

    setError('')
    setUploading(true)
    setJob(null)
    try {
      const created = await uploadMediaFile(uploadFile, uploadFormat, conversionQuality)
      setJob(created)
      setHistory((current) => [created, ...current])
      setUploadFile(null)
      form.reset()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'The upload could not be processed.'))
    } finally {
      setUploading(false)
    }
  }

  async function handleAuth(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      const result = authMode === 'login'
        ? await login(authEmail, authPassword)
        : await register(authEmail, authName, authPassword)
      localStorage.setItem('mediaflow_token', result.access_token)
      setAuthenticated(true)
      setAuthOpen(false)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'The authentication API is unavailable.'))
    }
  }

  async function handleYoutubeSession(event: FormEvent) {
    event.preventDefault()
    if (!youtubeCookieFile) {
      setError('Choose your own YouTube browser session export first.')
      return
    }
    setYoutubeSessionBusy(true)
    setError('')
    try {
      await connectYoutubeSession(youtubeCookieFile)
      setYoutubeSessionConnected(true)
      setYoutubeCookieFile(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'The YouTube session could not be saved.'))
    } finally {
      setYoutubeSessionBusy(false)
    }
  }

  async function handleRemoveYoutubeSession() {
    setYoutubeSessionBusy(true)
    setError('')
    try {
      await removeYoutubeSession()
      setYoutubeSessionConnected(false)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'The YouTube session could not be removed.'))
    } finally {
      setYoutubeSessionBusy(false)
    }
  }

  return (
    <div className="min-h-screen overflow-hidden bg-ink text-white">
      <header className="relative z-20 border-b border-white/5">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-5 lg:px-8">
          <a href="#" className="flex items-center gap-2.5" aria-label="MediaFlow home">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-lime text-ink">
              <Download size={18} strokeWidth={2.5} />
            </span>
            <span className="text-lg font-bold tracking-tight">MediaFlow</span>
          </a>
          <nav className="hidden items-center gap-8 text-sm text-slate-300 md:flex" aria-label="Primary navigation">
            <a className="nav-link" href="#features">Features</a>
            <a className="nav-link" href="#how-it-works">How it works</a>
            <a className="nav-link" href="#faq">FAQ</a>
          </nav>
          <div className="hidden items-center gap-3 md:flex">
            <button onClick={() => { setAuthMode('login'); setAuthOpen(true) }} className="rounded-xl px-4 py-2 text-sm font-semibold text-slate-300 hover:text-white">
              {authenticated ? 'Account' : 'Sign in'}
            </button>
            <button onClick={() => { setAuthMode('register'); setAuthOpen(true) }} className="rounded-xl bg-white px-4 py-2 text-sm font-bold text-ink shadow-lg shadow-white/10">
              {authenticated ? 'Dashboard' : 'Get started'}
            </button>
          </div>
          <button
            className="grid h-10 w-10 place-items-center rounded-xl border border-white/10 md:hidden"
            onClick={() => setMobileOpen((open) => !open)}
            aria-label="Toggle navigation"
          >
            {mobileOpen ? <X size={19} /> : <Menu size={19} />}
          </button>
        </div>
        {mobileOpen && (
          <nav className="border-t border-white/5 px-5 py-4 md:hidden">
            <a className="block py-2 text-sm text-slate-300" href="#features">Features</a>
            <a className="block py-2 text-sm text-slate-300" href="#how-it-works">How it works</a>
            <a className="block py-2 text-sm text-slate-300" href="#faq">FAQ</a>
          </nav>
        )}
      </header>

      <main>
        <section className="relative isolate px-5 pb-16 pt-20 lg:px-8 lg:pb-24 lg:pt-28">
          <div className="hero-grid absolute inset-0 -z-10 opacity-40" />
          <div className="hero-glow absolute left-1/2 top-10 -z-10 h-96 w-[50rem] -translate-x-1/2" />
          <div className="mx-auto max-w-5xl text-center">
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-cyan/20 bg-cyan/5 px-3 py-1.5 text-xs font-semibold text-cyan">
              <Sparkles size={13} />
              Authorized media, beautifully managed
            </div>
            <h1 className="mx-auto max-w-4xl text-5xl font-black leading-[1.05] tracking-[-0.055em] sm:text-6xl lg:text-7xl">
              Your Media. <span className="text-lime">Your Formats.</span>
              <br />One Platform.
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base leading-7 text-slate-300 sm:text-lg">
              Convert and manage your authorized media files with a simple, fast and reliable online platform.
            </p>

            <form onSubmit={handleAnalyze} className="mx-auto mt-10 max-w-3xl">
              <div className="url-shell flex flex-col gap-2 rounded-2xl p-2 sm:flex-row">
                <label htmlFor="media-url" className="sr-only">Media URL</label>
                <input
                  id="media-url"
                  type="url"
                  required
                  value={url}
                  onChange={(event) => setUrl(event.target.value)}
                  placeholder="Paste an authorized media URL..."
                  className="min-h-14 min-w-0 flex-1 rounded-xl bg-transparent px-4 text-sm text-white outline-none placeholder:text-slate-500"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="flex min-h-14 items-center justify-center gap-2 rounded-xl bg-lime px-6 text-sm font-black text-ink transition hover:bg-[#b5f43d] disabled:cursor-wait disabled:opacity-70"
                >
                  {loading ? 'Analyzing video and retrieving formats...' : 'Analyze media'}
                  {!loading && <ArrowRight size={17} />}
                </button>
              </div>
              {error && <div role="alert" className="mt-3 rounded-xl border border-red-400/20 bg-red-400/10 px-4 py-3 text-left text-sm text-red-200">{error}</div>}
            </form>

            <section className="mx-auto mt-6 max-w-3xl rounded-2xl border border-white/10 bg-panel/70 p-5 text-left">
              <div className="flex items-start gap-3">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-cyan/10 text-cyan"><FileAudio size={19} /></span>
                <div>
                  <h2 className="font-bold">Convert an audio or video file</h2>
                  <p className="mt-1 text-sm text-slate-400">Upload media you’re authorized to process. Conversion runs in the background.</p>
                </div>
              </div>
              <form onSubmit={handleUpload} className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto_auto_auto]">
                <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-white/10 bg-ink px-3 text-sm text-slate-300">
                  <Upload size={15} className="shrink-0 text-cyan" />
                  <span className="truncate">{uploadFile?.name ?? 'Choose media file'}</span>
                  <input
                    className="sr-only"
                    type="file"
                    accept=".aac,.flac,.m4a,.m4v,.mkv,.mov,.mp3,.mp4,.ogg,.wav,.webm"
                    onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)}
                  />
                </label>
                <label className="sr-only" htmlFor="upload-format">Output format</label>
                <select id="upload-format" value={uploadFormat} onChange={(event) => setUploadFormat(event.target.value)} className="h-11 rounded-xl border border-white/10 bg-ink px-3 text-sm outline-none">
                  <option value="mp4">MP4</option>
                  <option value="webm">WebM</option>
                  <option value="mkv">MKV</option>
                  <option value="mp3">MP3</option>
                  <option value="wav">WAV</option>
                  <option value="aac">AAC</option>
                  <option value="flac">FLAC</option>
                </select>
                <label className="sr-only" htmlFor="upload-quality">Encoding quality</label>
                <select id="upload-quality" value={conversionQuality} onChange={(event) => setConversionQuality(event.target.value)} className="h-11 rounded-xl border border-white/10 bg-ink px-3 text-sm outline-none">
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
                <button type="submit" disabled={!uploadFile || uploading} className="flex h-11 items-center justify-center gap-2 rounded-xl bg-lime px-4 text-sm font-black text-ink disabled:cursor-not-allowed disabled:opacity-50">
                  {uploading ? 'Uploading...' : 'Convert'}
                </button>
              </form>
            </section>

            {analysis && (
              <div className="mx-auto mt-6 max-w-3xl rounded-2xl border border-white/10 bg-panel/90 p-4 text-left shadow-2xl">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
                  {analysis.thumbnail_url && <img src={analysis.thumbnail_url} alt="" className="h-24 w-full rounded-xl object-cover sm:w-40" />}
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-bold uppercase tracking-widest text-cyan">{analysis.platform}</p>
                    <h2 className="mt-1 truncate font-bold">{analysis.title}</h2>
                    {analysis.duration_seconds != null && <p className="mt-1 text-xs text-slate-500">Duration: {Math.floor(analysis.duration_seconds / 60)}:{String(Math.floor(analysis.duration_seconds % 60)).padStart(2, '0')}</p>}
                    <p className="mt-2 text-sm text-slate-400">
                      {analysis.download_available
                        ? `Available streams: ${analysis.formats.length}`
                    : analysis.availability_message
                          ? analysis.availability_message
                        : analysis.metadata_only
                          ? 'Metadata preview only — no downloadable formats are available for this link.'
                          : 'No downloadable formats are available for this link.'}
                    </p>
                    {['sign_in_required', 'verification_required', 'age_restricted', 'private_video', 'session_invalid'].includes(analysis.availability_code ?? '') && (!youtubeSessionConnected || analysis.availability_code === 'session_invalid') && (
                      <button type="button" onClick={() => { setAuthMode('login'); setAuthOpen(true) }} className="mt-2 text-xs font-bold text-cyan underline">
                        {authenticated ? (youtubeSessionConnected ? 'Reconnect your YouTube session' : 'Connect your own YouTube session') : 'Sign in to MediaFlow to connect your own YouTube session'}
                      </button>
                    )}
                  </div>
                </div>
                {analysis.download_available && <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <label className="flex flex-col gap-1 text-xs font-semibold text-slate-400" htmlFor="source-quality">
                    Available source quality and format
                    <select id="source-quality" value={sourceFormatId} onChange={(event) => setSourceFormatId(event.target.value)} className="h-11 rounded-xl border border-white/10 bg-ink px-3 text-sm text-white outline-none">
                      {selectableSourceFormats.map((item) => <option key={item.id} value={item.id}>{sourceFormatLabel(item)} | {formatOptionSize(item)}</option>)}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-xs font-semibold text-slate-400" htmlFor="output-format">
                    Output container
                    <select id="output-format" value={format} onChange={(event) => setFormat(event.target.value)} className="h-11 rounded-xl border border-white/10 bg-ink px-3 text-sm text-white outline-none">
                      {videoSourceFormats.length > 0
                        ? <><option value="mp4">MP4</option><option value="webm">WebM</option><option value="mkv">MKV</option><option value="mp3">MP3 audio</option><option value="wav">WAV audio</option><option value="aac">AAC audio</option><option value="flac">FLAC audio</option></>
                        : <><option value="mp3">MP3</option><option value="wav">WAV</option><option value="aac">AAC</option><option value="flac">FLAC</option></>}
                    </select>
                  </label>
                  {((selectedSourceFormat?.has_video && !selectedSourceFormat.has_audio) || (audioOutputSelected && selectedSourceFormat?.has_video)) && audioSourceFormats.length > 0 && (
                    <label className="flex flex-col gap-1 text-xs font-semibold text-slate-400" htmlFor="audio-quality">
                      {audioOutputSelected ? 'Audio stream quality' : 'Audio stream to merge'}
                      <select id="audio-quality" value={audioFormatId} onChange={(event) => setAudioFormatId(event.target.value)} className="h-11 rounded-xl border border-white/10 bg-ink px-3 text-sm text-white outline-none">
                        {audioSourceFormats.map((item) => <option key={item.id} value={item.id}>{item.audio_codec ?? item.container.toUpperCase()} | {item.bitrate_kbps ? `${Math.round(item.bitrate_kbps)} kb/s` : item.container.toUpperCase()} | {formatOptionSize(item)}</option>)}
                      </select>
                    </label>
                  )}
                  <div className="flex flex-col justify-end gap-2 text-xs text-slate-400">
                    <span>{sizeIsEstimated ? 'Estimated download size' : 'Source stream size'}: <strong className="text-white">{sizeIsEstimated ? '~' : ''}{formatBytes(estimatedDownloadBytes)}</strong></span>
                    {selectedSourceFormat?.has_video && <span>{selectedSourceFormat.video_codec ?? 'Video codec unavailable'}{selectedSourceFormat.fps ? ` ? ${selectedSourceFormat.fps} FPS` : ''}{selectedSourceFormat.has_audio ? ' ? audio included' : ' ? separate audio merged'}</span>}
                    <button type="button" onClick={handleCreateJob} disabled={creatingJob || !sourceFormatId} className="h-11 rounded-xl bg-lime px-5 text-sm font-black text-ink disabled:cursor-wait disabled:opacity-60">{creatingJob ? 'Queuing...' : 'Create download job'}</button>
                  </div>
                </div>}
              </div>
            )}

            {job && (
              <div className="mx-auto mt-4 max-w-3xl rounded-2xl border border-white/10 bg-panel/90 p-4 text-left">
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-400">Job {job.id.slice(0, 8)}</span>
                  <span className="font-bold text-cyan">{progressStageLabel(job.progress_stage)}</span>
                </div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/5">
                  <div className="h-full rounded-full bg-lime transition-all" style={{ width: `${['downloading', 'converting'].includes(job.progress_stage) ? job.progress : 0}%` }} />
                </div>
                {job.status !== 'completed' && job.status !== 'failed' && <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
                  {job.progress > 0 && ['downloading', 'converting'].includes(job.progress_stage) && <span>{job.progress}%</span>}
                  {job.downloaded_bytes > 0 && <span>{formatBytes(job.downloaded_bytes)}{job.total_bytes ? ` / ${formatBytes(job.total_bytes)}` : ' downloaded'}</span>}
                  {job.download_speed_bps != null && <span>{(job.download_speed_bps / (1024 * 1024)).toFixed(2)} MB/s</span>}
                  {job.eta_seconds != null && <span>About {job.eta_seconds}s remaining</span>}
                </div>}
                {job.status === 'completed' && job.actual_size_bytes != null && <p className="mt-3 text-xs text-slate-400">Final file size: {formatBytes(job.actual_size_bytes)}</p>}
                {job.status === 'completed' && (
                  <a href={`${import.meta.env.VITE_API_URL ?? '/api/v1'}/downloads/jobs/${job.id}/download`} className="mt-4 flex h-11 items-center justify-center rounded-xl bg-white text-sm font-black text-ink">
                    Download converted file
                  </a>
                )}
                {job.status === 'failed' && job.error_message && <p className="mt-3 text-sm text-red-200">{job.error_message}</p>}
                {job.status === 'failed' && ['session_invalid', 'sign_in_required', 'verification_required', 'age_restricted', 'private_video'].includes(job.error_code ?? '') && (
                  <button type="button" onClick={() => { setAuthMode('login'); setAuthOpen(true) }} className="mt-2 text-xs font-bold text-cyan underline">
                    {authenticated ? (youtubeSessionConnected ? 'Reconnect your YouTube session' : 'Connect your own YouTube session') : 'Sign in to MediaFlow to connect your own YouTube session'}
                  </button>
                )}
              </div>
            )}

            <div className="mt-8 flex flex-wrap items-center justify-center gap-x-5 gap-y-3 text-xs font-semibold text-slate-500">
              <span className="flex items-center gap-1.5"><LockKeyhole size={13} /> Secure processing</span>
              {platforms.map((platform) => (
                <span key={platform} className="hidden sm:inline">{platform}</span>
              ))}
            </div>
          </div>
        </section>

        <section id="features" className="border-y border-white/5 bg-white/[0.02] px-5 py-20 lg:px-8">
          <div className="mx-auto max-w-7xl">
            <div className="mb-10 max-w-xl">
              <p className="text-xs font-black uppercase tracking-[0.24em] text-lime">Built for control</p>
              <h2 className="mt-3 text-3xl font-black tracking-tight sm:text-4xl">Everything needed to process media</h2>
            </div>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
              {features.map((feature) => (
                <article key={feature.title} className="feature-card rounded-2xl border border-white/8 p-6">
                  <feature.icon className="text-cyan" size={22} />
                  <h3 className="mt-5 font-bold">{feature.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-400">{feature.text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="how-it-works" className="px-5 py-20 lg:px-8">
          <div className="mx-auto max-w-7xl">
            <div className="grid items-center gap-12 lg:grid-cols-[0.85fr_1.15fr]">
              <div>
                <p className="text-xs font-black uppercase tracking-[0.24em] text-cyan">Simple workflow</p>
                <h2 className="mt-3 text-3xl font-black tracking-tight sm:text-4xl">From link to download in three steps</h2>
              </div>
              <div className="grid gap-3">
                {[
                  ['01', 'Add a media URL', 'We validate the source and confirm permitted access.'],
                  ['02', 'Choose a format', 'Select an available quality and output format.'],
                  ['03', 'Process and manage', 'Track the job and download it before it expires.'],
                ].map(([number, title, text]) => (
                  <div key={number} className="flex gap-5 rounded-2xl border border-white/8 bg-panel/50 p-5">
                    <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/5 text-xs font-black text-lime">{number}</span>
                    <div><h3 className="font-bold">{title}</h3><p className="mt-1 text-sm text-slate-400">{text}</p></div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="border-y border-white/5 bg-white/[0.02] px-5 py-16 lg:px-8">
          <div className="mx-auto max-w-7xl">
            <div className="mb-6 flex items-end justify-between">
              <div>
                <p className="text-xs font-black uppercase tracking-[0.24em] text-lime">Dashboard</p>
                <h2 className="mt-2 text-2xl font-black">Recent activity</h2>
              </div>
              <span className="text-sm text-slate-400">{history.length} total jobs</span>
            </div>
            {history.length === 0 ? (
              <div className="rounded-2xl border border-white/8 p-8 text-center text-sm text-slate-400">No processing jobs yet.</div>
            ) : (
              <div className="overflow-hidden rounded-2xl border border-white/8">
                {history.slice(0, 8).map((item) => (
                  <div key={item.id} className="flex flex-col gap-3 border-b border-white/5 px-5 py-4 text-sm last:border-b-0 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="font-bold">Job {item.id.slice(0, 8)}</p>
                      <p className="mt-1 text-xs text-slate-500">{item.requested_format?.toUpperCase()} · {item.requested_quality}</p>
                    </div>
                    <div className="flex items-center gap-5">
                      <span className="min-w-16 text-xs capitalize text-slate-400">{item.status}</span>
                      {item.status === 'completed' && (
                        <a className="font-bold text-lime" href={`${import.meta.env.VITE_API_URL ?? '/api/v1'}/downloads/jobs/${item.id}/download`}>Download</a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section id="faq" className="px-5 pb-20 lg:px-8">
          <div className="mx-auto max-w-3xl">
            <h2 className="text-center text-3xl font-black tracking-tight">Frequently asked questions</h2>
            <div className="mt-8 space-y-3">
              {[
                ['Can I download any video?', 'No. MediaFlow only retrieves media you own or are authorized to access, and only through permitted integrations or approved direct sources.'],
                ['Which formats are supported?', 'Available MP4, WebM, and audio formats depend on the source and conversion service. The interface will only present formats that are actually available.'],
                ['How long are files available?', 'Temporary downloads are expiring links. Automatic cleanup removes expired files from storage.'],
              ].map(([question, answer]) => (
                <details key={question} className="group rounded-2xl border border-white/8 bg-panel/40 px-5">
                  <summary className="flex cursor-pointer list-none items-center justify-between py-5 font-bold">
                    {question}
                    <span className="text-lime transition group-open:rotate-45"><X size={16} /></span>
                  </summary>
                  <p className="-mt-1 pb-5 pr-8 text-sm leading-6 text-slate-400">{answer}</p>
                </details>
              ))}
            </div>
          </div>
        </section>
      </main>

      {authOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 px-5 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-3xl border border-white/10 bg-panel p-6 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-black">{authenticated ? 'Account' : authMode === 'login' ? 'Sign in' : 'Create account'}</h2>
              <button type="button" onClick={() => setAuthOpen(false)} className="grid h-9 w-9 place-items-center rounded-xl border border-white/10"><X size={16} /></button>
            </div>
            {authenticated ? (
              <>
                <p className="mt-4 text-sm text-slate-300">YouTube session: {youtubeSessionConnected ? 'connected' : 'not connected'}</p>
                <p className="mt-3 text-xs leading-5 text-slate-400">Optional: upload a Netscape-format cookie export from your own browser session. MediaFlow encrypts it at rest and uses it only for your YouTube requests. It does not grant access to videos your account cannot view and does not bypass provider restrictions.</p>
                <form onSubmit={handleYoutubeSession}>
                  <label className="mt-4 block text-xs font-bold text-slate-400" htmlFor="youtube-cookie-file">Your cookie export</label>
                  <input id="youtube-cookie-file" type="file" accept=".txt,text/plain" onChange={(event) => setYoutubeCookieFile(event.target.files?.[0] ?? null)} className="mt-2 block w-full text-xs text-slate-300" />
                  <button type="submit" disabled={!youtubeCookieFile || youtubeSessionBusy} className="mt-4 h-11 w-full rounded-xl bg-lime text-sm font-black text-ink disabled:opacity-50">{youtubeSessionBusy ? 'Saving…' : 'Connect YouTube session'}</button>
                </form>
                {youtubeSessionConnected && <button type="button" disabled={youtubeSessionBusy} onClick={handleRemoveYoutubeSession} className="mt-3 w-full text-xs text-red-200 underline">Remove saved session</button>}
                <button type="button" onClick={() => { localStorage.removeItem('mediaflow_token'); setAuthenticated(false); setYoutubeSessionConnected(false); setAuthOpen(false) }} className="mt-4 w-full text-xs text-slate-400 underline">Sign out of MediaFlow</button>
                {error && <div className="mt-4 rounded-xl border border-red-400/20 bg-red-400/10 px-3 py-2 text-sm text-red-200">{error}</div>}
              </>
            ) : <form onSubmit={handleAuth}>
            {authMode === 'register' && (
              <>
                <label className="mt-5 block text-xs font-bold text-slate-400" htmlFor="auth-name">Display name</label>
                <input id="auth-name" required value={authName} onChange={(event) => setAuthName(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-white/10 bg-ink px-4 text-sm outline-none" />
              </>
            )}
            <label className="mt-5 block text-xs font-bold text-slate-400" htmlFor="auth-email">Email</label>
            <input id="auth-email" type="email" required value={authEmail} onChange={(event) => setAuthEmail(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-white/10 bg-ink px-4 text-sm outline-none" />
            <label className="mt-4 block text-xs font-bold text-slate-400" htmlFor="auth-password">Password</label>
            <input id="auth-password" type="password" required minLength={authMode === 'register' ? 12 : 1} value={authPassword} onChange={(event) => setAuthPassword(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-white/10 bg-ink px-4 text-sm outline-none" />
            {error && <div className="mt-4 rounded-xl border border-red-400/20 bg-red-400/10 px-3 py-2 text-sm text-red-200">{error}</div>}
            <button type="submit" className="mt-5 h-12 w-full rounded-xl bg-lime text-sm font-black text-ink">{authMode === 'login' ? 'Sign in' : 'Create account'}</button>
            <button type="button" onClick={() => setAuthMode((mode) => mode === 'login' ? 'register' : 'login')} className="mt-4 w-full text-center text-xs text-slate-400">
              {authMode === 'login' ? 'Need an account? Register' : 'Already registered? Sign in'}
            </button>
            </form>}
          </div>
        </div>
      )}

      <footer className="border-t border-white/5 px-5 py-8 lg:px-8">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2 text-slate-300"><Download size={15} className="text-lime" /> MediaFlow</div>
          <div className="flex flex-wrap gap-5">
            <a href="#">Privacy</a><a href="#">Terms</a><a href="#">Copyright</a><a href="#">Contact</a>
          </div>
        </div>
      </footer>
    </div>
  )
}

export default App
