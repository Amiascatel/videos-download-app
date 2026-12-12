let lastSent = ''

function detectCurrentVideoPage() {
  const pageUrl = new URL(window.location.href)
  const host = pageUrl.hostname.toLowerCase().replace(/^www\./, '')
  const sites = [
    { name: 'YouTube', domains: ['youtube.com', 'youtu.be'] },
    { name: 'Facebook', domains: ['facebook.com', 'fb.watch'] },
    { name: 'TikTok', domains: ['tiktok.com'] },
    { name: 'Instagram', domains: ['instagram.com'] },
  ]
  const site = sites.find((candidate) => candidate.domains.some((domain) => host === domain || host.endsWith(`.${domain}`)))
  const path = pageUrl.pathname.replace(/\/+$/, '') || '/'
  const isVideoPage = site?.name === 'YouTube'
    ? (host === 'youtu.be' ? path.length > 1 : (path === '/watch' && pageUrl.searchParams.has('v')) || /^\/(shorts|live|embed)\/[^/]+/.test(path))
    : site?.name === 'Facebook'
      ? (host === 'fb.watch' ? path.length > 1 : (path === '/watch' && pageUrl.searchParams.has('v')) || /\/(videos|reel|reels)\/[^/]+/.test(path))
      : site?.name === 'TikTok'
        ? /\/@[^/]+\/video\/\d+/.test(path)
        : site?.name === 'Instagram'
          ? /^\/(p|reel|reels|tv)\/[^/]+/.test(path)
          : false

  if (!site || !isVideoPage) return null

  const meta = (selector) => document.querySelector(selector)?.getAttribute('content')?.trim() || ''
  const rawThumbnail = meta('meta[property="og:image"]') || meta('meta[name="twitter:image"]')
  let thumbnail = ''
  try {
    const candidate = new URL(rawThumbnail, pageUrl)
    if (candidate.protocol === 'https:') thumbnail = candidate.href
  } catch { /* Ignore invalid metadata values. */ }

  return {
    supported: true,
    site: site.name,
    url: pageUrl.href,
    title: meta('meta[property="og:title"]') || meta('meta[name="twitter:title"]') || document.title,
    thumbnail,
  }
}

function publishDetection() {
  const pageInfo = detectCurrentVideoPage()
  const fingerprint = pageInfo ? `${pageInfo.url}\n${pageInfo.title}\n${pageInfo.thumbnail}` : ''
  if (fingerprint === lastSent) return
  lastSent = fingerprint
  chrome.runtime.sendMessage({ type: 'mediaflow:detection', pageInfo, pageUrl: window.location.href }).catch(() => {})
}

publishDetection()
window.addEventListener('popstate', publishDetection)
window.addEventListener('hashchange', publishDetection)
window.addEventListener('yt-navigate-finish', publishDetection)
window.addEventListener('pageshow', publishDetection)
let lastObservedUrl = window.location.href
window.setInterval(() => {
  if (window.location.href === lastObservedUrl) return
  lastObservedUrl = window.location.href
  publishDetection()
}, 1000)

let metadataTimer
const headObserver = new MutationObserver(() => {
  clearTimeout(metadataTimer)
  metadataTimer = setTimeout(publishDetection, 150)
})
headObserver.observe(document.head || document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true })
