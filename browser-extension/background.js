const DEFAULT_APP_URL = 'http://localhost'
const detectionWrites = new Map()

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === 'mediaflow:detection') {
    saveDetection(_sender.tab, message.pageInfo, message.pageUrl).then(() => sendResponse({ ok: true }))
    return true
  }
  if (message?.type === 'mediaflow:get-detection') {
    getDetection(message.tabId).then((pageInfo) => sendResponse({ pageInfo }))
    return true
  }
  if (message?.type === 'mediaflow:get-settings') {
    chrome.storage.sync.get({ appUrl: DEFAULT_APP_URL }, sendResponse)
    return true
  }
  if (message?.type === 'mediaflow:save-settings') {
    saveSettings(message.appUrl).then(sendResponse).catch((error) => sendResponse({ ok: false, error: error.message }))
    return true
  }
  if (message?.type === 'mediaflow:check-backend') {
    checkBackend(message.appUrl).then(sendResponse)
    return true
  }
  if (message?.type === 'mediaflow:open-app') {
    openMediaFlow(message.appUrl, message.pageUrl, message.analyze === true)
      .then(sendResponse)
      .catch((error) => sendResponse({ ok: false, error: error.message }))
    return true
  }
})

chrome.tabs.onActivated.addListener(({ tabId }) => {
  getDetection(tabId).then((pageInfo) => showDetectionBadge(tabId, pageInfo))
})

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status === 'loading' || changeInfo.url) clearDetection(tabId)
})

chrome.tabs.onRemoved.addListener((tabId) => clearDetection(tabId))

async function getDetection(tabId) {
  if (!Number.isInteger(tabId)) return null
  const key = `detected:${tabId}`
  const result = await chrome.storage.session.get(key)
  return result[key] || null
}

async function saveDetection(tab, pageInfo, reportedUrl) {
  const tabId = tab?.id
  if (!Number.isInteger(tabId)) return
  const currentTab = await chrome.tabs.get(tabId).catch(() => null)
  if (!currentTab?.url || typeof reportedUrl !== 'string' || new URL(currentTab.url).href !== new URL(reportedUrl).href) return
  const key = `detected:${tabId}`
  if (pageInfo?.supported && typeof pageInfo.url === 'string') {
    if (new URL(pageInfo.url).href !== new URL(reportedUrl).href) return
    await queueDetectionWrite(tabId, async () => {
      const previous = await getDetection(tabId)
      await chrome.storage.session.set({ [key]: pageInfo })
      showDetectionBadge(tabId, pageInfo)
      if (tab.active && previous?.url !== pageInfo.url && Number.isInteger(tab.windowId)) {
        try {
          await chrome.action.openPopup({ windowId: tab.windowId })
        } catch {
          // The per-tab badge remains visible if this browser cannot open the popup here.
        }
      }
    })
  } else {
    await queueDetectionWrite(tabId, async () => {
      await chrome.storage.session.remove(key)
      showDetectionBadge(tabId, null)
    })
  }
}

function clearDetection(tabId) {
  void queueDetectionWrite(tabId, async () => {
    await chrome.storage.session.remove(`detected:${tabId}`)
    showDetectionBadge(tabId, null)
  })
}

function queueDetectionWrite(tabId, operation) {
  const previous = detectionWrites.get(tabId) || Promise.resolve()
  const current = previous.catch(() => {}).then(operation)
  detectionWrites.set(tabId, current)
  return current.finally(() => {
    if (detectionWrites.get(tabId) === current) detectionWrites.delete(tabId)
  })
}

function showDetectionBadge(tabId, pageInfo) {
  chrome.action.setBadgeBackgroundColor({ tabId, color: '#a3e635' })
  chrome.action.setBadgeText({ tabId, text: pageInfo ? 'MF' : '' })
  chrome.action.setTitle({ tabId, title: pageInfo ? `MediaFlow detected: ${pageInfo.site}` : 'MediaFlow Companion' })
}

function normalizeAppUrl(value) {
  const parsed = new URL(value)
  const localHost = ['localhost', '127.0.0.1', '[::1]'].includes(parsed.hostname)
  if (parsed.protocol !== 'https:' && !(parsed.protocol === 'http:' && localHost)) {
    throw new Error('Use HTTPS for deployed MediaFlow URLs. HTTP is allowed only for localhost.')
  }
  if (parsed.username || parsed.password || parsed.search || parsed.hash) {
    throw new Error('Enter the MediaFlow site address without credentials, query parameters, or a fragment.')
  }
  parsed.pathname = parsed.pathname.replace(/\/$/, '') || '/'
  return parsed
}

async function saveSettings(value) {
  const app = normalizeAppUrl(value)
  await chrome.storage.sync.set({ appUrl: app.href.replace(/\/$/, '') })
  return { ok: true, appUrl: app.href.replace(/\/$/, '') }
}

async function checkBackend(value) {
  try {
    const app = normalizeAppUrl(value)
    const allowed = await chrome.permissions.contains({ origins: [`${app.origin}/*`] })
    if (!allowed) return { ok: false, message: 'Connection not checked yet. Open Settings and save your MediaFlow address.' }
    const response = await fetch(new URL('/api/v1/health', app.origin), {
      method: 'GET', cache: 'no-store', credentials: 'omit', signal: AbortSignal.timeout(5000),
    })
    if (!response.ok) return { ok: false, message: `MediaFlow API returned HTTP ${response.status}.` }
    const body = await response.json()
    return body?.status === 'ok'
      ? { ok: true, message: 'MediaFlow backend connected.' }
      : { ok: false, message: 'MediaFlow responded, but its API health check failed.' }
  } catch {
    return { ok: false, message: 'MediaFlow backend is unreachable. Check the app address and start the backend.' }
  }
}

async function openMediaFlow(appUrl, pageUrl, analyze) {
  const app = normalizeAppUrl(appUrl)
  const source = new URL(pageUrl)
  if (!['http:', 'https:'].includes(source.protocol)) throw new Error('Only HTTP and HTTPS page URLs can be sent.')
  if (source.username || source.password) throw new Error('Page URLs containing embedded credentials cannot be sent.')
  if ([...source.searchParams.keys()].some((key) => /^(access_token|authorization|cookie|password|session|token)$/i.test(key))) {
    throw new Error('This page URL contains a credential-like query parameter. Remove it before sending the URL.')
  }
  source.hash = ''
  const handoff = new URL(app.href)
  handoff.hash = new URLSearchParams({ mediaUrl: source.href, analyze: analyze ? '1' : '0' }).toString()
  const tabKey = `mediaflow-tab:${app.origin}`
  const saved = await chrome.storage.session.get(tabKey)
  if (Number.isInteger(saved[tabKey])) {
    try {
      const existingTab = await chrome.tabs.get(saved[tabKey])
      await chrome.tabs.update(saved[tabKey], { url: handoff.href, active: true })
      chrome.windows.update(existingTab.windowId, { focused: true }).catch(() => {})
      return { ok: true, reused: true }
    } catch {
      await chrome.storage.session.remove(tabKey)
    }
  }
  const created = await chrome.tabs.create({ url: handoff.href })
  if (Number.isInteger(created.id)) await chrome.storage.session.set({ [tabKey]: created.id })
  return { ok: true }
}
