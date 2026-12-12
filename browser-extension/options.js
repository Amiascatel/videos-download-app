const form = document.querySelector('#settings-form')
const appUrlInput = document.querySelector('#app-url')
const status = document.querySelector('#status')

chrome.runtime.sendMessage({ type: 'mediaflow:get-settings' }).then((settings) => {
  appUrlInput.value = settings?.appUrl || 'http://localhost'
})

form.addEventListener('submit', async (event) => {
  event.preventDefault()
  let app
  try {
    app = new URL(appUrlInput.value.trim())
    const local = ['localhost', '127.0.0.1', '[::1]'].includes(app.hostname)
    if (app.protocol !== 'https:' && !(app.protocol === 'http:' && local)) throw new Error('Use HTTPS unless this is a localhost development app.')
    if (app.username || app.password || app.search || app.hash) throw new Error('Remove credentials, query parameters, and fragments from the app address.')
  } catch (error) {
    status.textContent = error instanceof Error ? error.message : 'Enter a valid MediaFlow URL.'
    return
  }
  status.textContent = 'Requesting access to this MediaFlow address…'
  const allowed = await chrome.permissions.request({ origins: [`${app.origin}/*`] })
  if (!allowed) {
    status.textContent = 'Site permission was not granted. The app address was not saved.'
    return
  }
  const result = await chrome.runtime.sendMessage({ type: 'mediaflow:save-settings', appUrl: app.href })
  if (!result?.ok) {
    status.textContent = result?.error || 'Could not save the address.'
    return
  }
  const health = await chrome.runtime.sendMessage({ type: 'mediaflow:check-backend', appUrl: result.appUrl })
  status.textContent = health?.message || 'Address saved, but backend status is unavailable.'
})
