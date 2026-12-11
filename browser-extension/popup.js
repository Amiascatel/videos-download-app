const scanButton = document.querySelector('#scan')
const statusMessage = document.querySelector('#status')
const resultsList = document.querySelector('#results')
const mediaExtension = /\.(mp4|m4v|mov|webm|mkv|mp3|m4a|aac|wav|flac|ogg)$/i

scanButton.addEventListener('click', scanCurrentPage)

async function scanCurrentPage() {
  scanButton.disabled = true
  statusMessage.textContent = 'Scanning visible page elements...'
  resultsList.replaceChildren()

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
    if (!tab?.id) throw new Error('No active browser tab was found.')

    const [injection] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: collectDirectMediaLinks,
    })
    const links = Array.isArray(injection?.result) ? injection.result : []

    if (links.length === 0) {
      statusMessage.textContent = 'No direct media file links were exposed on this page.'
      return
    }

    statusMessage.textContent = `Found ${links.length} direct media link(s).`
    for (const link of links) resultsList.append(createResult(link))
  } catch (error) {
    statusMessage.textContent = error instanceof Error
      ? error.message
      : 'This page could not be scanned.'
  } finally {
    scanButton.disabled = false
  }
}

function collectDirectMediaLinks() {
  const found = new Map()
  const add = (value, label, requireMediaExtension) => {
    try {
      const url = new URL(value, window.location.href)
      if (!['http:', 'https:'].includes(url.protocol)) return
      if (requireMediaExtension && !/\.(mp4|m4v|mov|webm|mkv|mp3|m4a|aac|wav|flac|ogg)$/i.test(url.pathname)) return
      if (!found.has(url.href)) {
        found.set(url.href, {
          url: url.href,
          label: (label || url.pathname.split('/').pop() || url.hostname).trim(),
        })
      }
    } catch {
      return
    }
  }

  for (const element of document.querySelectorAll('video, audio, video source, audio source')) {
    const source = element.currentSrc || element.src || element.getAttribute('src')
    if (source) add(source, element.getAttribute('title') || element.getAttribute('aria-label'), false)
  }

  for (const anchor of document.querySelectorAll('a[href]')) {
    const href = anchor.href
    if (href && /\.(mp4|m4v|mov|webm|mkv|mp3|m4a|aac|wav|flac|ogg)(?:$|[?#])/i.test(href)) {
      add(href, anchor.textContent, true)
    }
  }

  return [...found.values()].slice(0, 30)
}

function createResult(link) {
  const item = document.createElement('li')
  item.className = 'result'

  const label = document.createElement('span')
  label.className = 'label'
  label.textContent = link.label || 'Direct media file'
  label.title = link.url

  const openButton = document.createElement('button')
  openButton.className = 'open'
  openButton.type = 'button'
  openButton.textContent = 'Open in MediaFlow'
  openButton.addEventListener('click', () => {
    const appUrl = new URL('http://localhost/')
    appUrl.hash = new URLSearchParams({ mediaUrl: link.url }).toString()
    chrome.tabs.create({ url: appUrl.toString() })
  })

  item.append(label, openButton)
  return item
}
