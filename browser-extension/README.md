# MediaFlow Companion extension

Chrome and Microsoft Edge can load this unpacked Manifest V3 extension directly. It reads a page only after **Scan this page** is clicked. The scan accepts YouTube, Facebook, TikTok, and Instagram pages and reads the page URL, document/Open Graph title, and Open Graph thumbnail. It does not inspect network requests, video streams, cookies, or protected content.

## Install in Chrome

1. Start MediaFlow (`docker compose up --build -d` for the local deployment, or start the frontend and backend separately).
2. Open `chrome://extensions` and enable **Developer mode**.
3. Select **Load unpacked** and choose this `browser-extension` directory.
4. Open the extension's **Settings** from its popup, enter your MediaFlow address (`http://localhost` for the Compose setup, or the HTTPS production address), then choose **Save and check connection**. Approve the one-site optional permission prompt. The extension uses that permission only to read the MediaFlow health endpoint.
5. Visit a supported media page, open the extension, and select **Scan this page**.
6. Select **Open in MediaFlow** to prefill the URL, or **Send URL & analyze** to prefill and immediately run the existing metadata/format analysis. Choose a format in MediaFlow and start a job yourself.

## Install in Microsoft Edge

Use the same steps at `edge://extensions`, with Developer mode enabled and **Load unpacked** pointed to this directory. The extension uses the shared Chromium MV3 APIs supported by Chrome and Edge.

## Integration and security

- The extension contains no API key, account token, password, or platform cookie. MediaFlow login remains in the normal web application.
- The page URL is handed to the app in the URL fragment. Fragments are not sent in the HTTP request; the frontend removes the fragment after reading it. A user who selects **Send URL & analyze** causes the app frontend to call the existing `/api/v1/media/analyze` API using its normal same-origin API client.
- The extension only opens the configured app over HTTPS, except for HTTP on localhost/loopback during development.
- The optional host permission is requested for the single configured MediaFlow origin after the user saves settings. It enables a credential-free `GET /api/v1/health` status check. It is not used on media websites.
- The extension has `activeTab` and `scripting` so it can inspect the current page only after a popup action. It has no always-on host permissions, tabs history, downloads, or cookie permission.
- Metadata and thumbnails are display hints only. The backend independently validates the URL, determines available formats, and enforces its existing source access policy. A detected page does not imply a downloadable format exists.
- Nothing downloads automatically. The user selects available output and explicitly starts the download in MediaFlow.

## Production deployment

Serve MediaFlow behind HTTPS and set that HTTPS origin in extension settings. Deploy the extension through your organization's Chrome/Edge policy or package it for the appropriate store. Review the exact extension permissions and privacy disclosure before publishing. Do not add broad media-site host permissions or credentials to the extension.

## Manual workflow check

1. With the app running, save its address and verify the popup reports **MediaFlow backend connected**.
2. On a supported public page, scan and confirm its title/site/thumbnail display.
3. Use **Open in MediaFlow** and verify the URL appears without extraction starting.
4. Repeat with **Send URL & analyze** and verify the app starts its normal analysis request and displays only formats returned by the backend.
5. Confirm an unsupported page reports that it cannot be scanned, a stopped backend reports offline, and no download job is created until the user submits one in the app.
