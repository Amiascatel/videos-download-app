const scanButton = document.querySelector('#scan')
const statusMessage = document.querySelector('#status')
const connection = document.querySelector('#connection')
const detected = document.querySelector('#detected')
let pageInfo = null
let appUrl = 'http://localhost'

document.querySelector('#settings').addEventListener('click', () => chrome.runtime.openOptionsPage())
scanButton.addEventListener('click', scanCurrentPage)
document.querySelector('#open-app').addEventListener('click', () => sendToApp(false))
document.querySelector('#send-url').addEventListener('click', () => sendToApp(true))

initialize()

async function initialize() {
  const settings = await chrome.runtime.sendMessage({ type: 'mediaflow:get-settings' })
  appUrl = settings?.appUrl || appUrl
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
  if (tab?.id) {
    const stored = await chrome.runtime.sendMessage({ type: 'mediaflow:get-detection', tabId: tab.id })
    if (stored?.pageInfo) renderDetection(stored.pageInfo)
  }
  chrome.runtime.sendMessage({ type: 'mediaflow:check-backend', appUrl }).then((health) => {
    connection.classList.toggle('offline', !health?.ok)
    connection.querySelector('span:last-child').textContent = health?.message || 'Backend status unavailable.'
  })
}

chrome.runtime.onMessage.addListener((message) => {
  if (message?.type === 'mediaflow:detection') {
    if (message.pageInfo) renderDetection(message.pageInfo)
    else clearDetectionDisplay()
  }
})

async function scanCurrentPage() {
  scanButton.disabled = true
  statusMessage.textContent = 'Reading public page metadata…'
  detected.hidden = true
  pageInfo = null
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
    if (!tab?.id || !tab.url) throw new Error('No active browser tab was found.')
    const [injection] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: readPublicPageMetadata })
    pageInfo = injection?.result
    if (!pageInfo?.supported) throw new Error('This page is not on a supported site, or the browser does not allow access to it.')
    renderDetection(pageInfo)
  } catch (error) {
    statusMessage.textContent = error instanceof Error ? error.message : 'This page could not be scanned.'
  } finally {
    scanButton.disabled = false
  }
}

function clearDetectionDisplay() {
  pageInfo = null
  detected.hidden = true
  document.querySelector('#empty').hidden = false
  statusMessage.textContent = 'No supported video page is detected in this tab.'
}

function renderDetection(info) {
  pageInfo = info
  document.querySelector('#site').textContent = info.site
  document.querySelector('#title').textContent = info.title || 'Untitled media page'
  document.querySelector('#page-url').textContent = new URL(info.url).hostname
  const thumbnail = document.querySelector('#thumbnail')
  if (info.thumbnail) {
    thumbnail.src = info.thumbnail
    thumbnail.hidden = false
    thumbnail.onerror = () => { thumbnail.hidden = true }
  } else {
    thumbnail.removeAttribute('src')
    thumbnail.hidden = true
  }
  document.querySelector('#empty').hidden = true
  detected.hidden = false
  statusMessage.textContent = 'Video page detected automatically. Choose an action to continue.'
}

function readPublicPageMetadata() {
  const pageUrl = new URL(window.location.href)
  const host = pageUrl.hostname.toLowerCase().replace(/^www\./, '')
  const supported = [
    { name: 'YouTube', domains: ['youtube.com', 'youtu.be'] },
    { name: 'Facebook', domains: ['facebook.com', 'fb.watch'] },
    { name: 'TikTok', domains: ['tiktok.com'] },
    { name: 'Instagram', domains: ['instagram.com'] },
  ]
  const site = supported.find((candidate) => candidate.domains.some((domain) => host === domain || host.endsWith(`.${domain}`)))
  const path = pageUrl.pathname.replace(/\/+$/, '') || '/'
  const isVideoPage = site?.name === 'YouTube'
    ? (host === 'youtu.be' ? path.length > 1 : (path === '/watch' && pageUrl.searchParams.has('v')) || /^\/(shorts|live|embed)\/[^/]+/.test(path))
    : site?.name === 'Facebook'
      ? host === 'fb.watch' ? path.length > 1 : (path === '/watch' && pageUrl.searchParams.has('v')) || /\/(videos|reel|reels)\/[^/]+/.test(path)
      : site?.name === 'TikTok'
        ? /\/@[^/]+\/video\/\d+/.test(path)
        : site?.name === 'Instagram'
          ? /^\/(p|reel|reels|tv)\/[^/]+/.test(path)
          : false
  const meta = (selector) => document.querySelector(selector)?.getAttribute('content')?.trim() || ''
  const rawThumbnail = meta('meta[property="og:image"]') || meta('meta[name="twitter:image"]')
  let thumbnail = ''
  try {
    const candidate = new URL(rawThumbnail, pageUrl)
    if (candidate.protocol === 'https:' || (candidate.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(candidate.hostname))) thumbnail = candidate.href
  } catch { /* Ignore invalid page metadata. */ }
  return {
    supported: Boolean(site && isVideoPage),
    site: site?.name || '',
    url: pageUrl.href,
    title: meta('meta[property="og:title"]') || meta('meta[name="twitter:title"]') || document.title,
    thumbnail,
  }
}

async function sendToApp(analyze) {
  if (!pageInfo) return
  const result = await chrome.runtime.sendMessage({ type: 'mediaflow:open-app', appUrl, pageUrl: pageInfo.url, analyze })
  if (!result?.ok) statusMessage.textContent = result?.error || 'Could not open MediaFlow.'
  else statusMessage.textContent = analyze ? 'MediaFlow opened and started analysis.' : 'MediaFlow opened with this page URL.'
}
