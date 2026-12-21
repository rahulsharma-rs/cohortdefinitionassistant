# CORA Deployment Change Log

## Current Server Access

Verified on 2026-12-03:

- Application: <https://cora.datalens.uab.edu/cora/>
- VM IP: `138.26.48.61`
- VM hostname: `dockerdeploy`
- SSH user: `ubuntu`
- Local SSH key: `/Users/rahulsharma/Dropbox/UAB/openStack/rahul.pem`
- Nginx site: `/etc/nginx/sites-available/cora`
- Enabled symlink: `/etc/nginx/sites-enabled/cora`
- App upstream: `http://127.0.0.1:8081/`

```bash
ssh -i /Users/rahulsharma/Dropbox/UAB/openStack/rahul.pem ubuntu@138.26.48.61
```

The older address `138.26.48.154` still appears in historical deployment
documents. It belongs to the terminology server, not the current CORA VM.
Use the CORA hostname and `138.26.48.61` for future CORA administration.

## 2026-09-30: Allow DataLens Portals to Embed CORA

Applied at `2026-09-30T22:34:49Z` (17:34:49 America/Chicago).

### Configuration Change

Added this single directive to the security headers in the HTTPS `server`
block of `/etc/nginx/sites-available/cora`, at line 48:

```nginx
add_header Content-Security-Policy "frame-ancestors 'self' https://datalens.hs.uab.edu https://datalens-dev.hs.uab.edu https://datalens-test.hs.uab.edu https://datalens-qa.hs.uab.edu;" always;
```

This permits framing by CORA's own origin and the four listed DataLens
origins. Other origins are blocked from embedding CORA. Every ancestor in
a nested frame must be allowed. Direct browser access is unaffected by
this framing policy; it does not change authentication or CORS.

The existing `add_header X-Frame-Options "SAMEORIGIN" always;` remains in
place. Browsers supporting enforced CSP `frame-ancestors` use that directive
instead of X-Frame-Options. Older browsers that do not support it retain the
SAMEORIGIN restriction and may block DataLens embedding.

The policy is applied at the HTTPS server level, including `/cora/` and
`/cora/api/`. The HTTP server continues to redirect to HTTPS.
No application code or Docker container was changed or restarted.

### Backup and Deployment

The original configuration was backed up on the VM before editing:

```text
/var/backups/nginx/cora.before-frame-ancestors.20260930T223449Z.conf
```

The live file was compared with the downloaded original before applying
the change. The resulting diff contained only the added header directive.
`sudo nginx -t` passed, followed by `sudo systemctl reload nginx`.

### Verification

Verified at `2026-09-30T22:35:02Z`:

- `nginx -T` includes the new policy from `/etc/nginx/sites-enabled/cora`.
- Nginx reports `ActiveState=active`, `SubState=running`, and `ReloadResult=success`.
- `GET https://cora.datalens.uab.edu/cora/` returns HTTP 200 and the application HTML.
- `GET https://cora.datalens.uab.edu/cora/api/health` returns HTTP 200 and `{"service":"cohort-refinement-assistant","status":"healthy"}`.
- Both HTTPS responses include the exact new Content-Security-Policy and the existing `X-Frame-Options: SAMEORIGIN`.
- `GET http://cora.datalens.uab.edu/cora/` still returns HTTP 301 to the HTTPS URL.

Embedding from the actual DataLens portals was not exercised. These checks
verify deployment, response headers, and application availability.

### Rollback

For an immediate rollback, run on the CORA VM:

```bash
sudo cp -a /var/backups/nginx/cora.before-frame-ancestors.20260930T223449Z.conf /etc/nginx/sites-available/cora &&
sudo nginx -t &&
sudo systemctl reload nginx
```

If the site configuration has changed since this deployment, remove only
the added Content-Security-Policy directive instead of overwriting later
changes with the backup. Then validate and reload Nginx.

### References

- [CSP frame-ancestors specification](https://www.w3.org/TR/CSP/#directive-frame-ancestors)
- [Nginx add_header documentation](https://nginx.org/en/docs/http/ngx_http_headers_module.html#add_header)

## 2026-10-13: Restore Original CORS Behavior and Verify Localhost Access

### Final State

At the user's request, the original Nginx configuration was restored at
`2026-10-13T15:02:59Z` (10:02:59 America/Chicago). The temporary localhost-only
restriction deployed at `2026-10-13T14:41:55Z` was removed. Other origins retain
their original access.

The deployed Flask app already uses `CORS(app)`, which permits
`http://localhost:3000` as well as other origins. No additional localhost
exception is necessary, and no new CORS rule was left in Nginx. For requests
with a localhost Origin header, the app returns:

```http
Access-Control-Allow-Origin: http://localhost:3000
```

The temporary repo files `deploy/nginx/cora.conf` and
`scripts/verify_cora_cors.py`, which described the reverted restriction, were
removed. The only retained repository change from this CORS task is this log.

### Application and Authentication Inspection

The active API base is `https://cora.datalens.uab.edu/cora/api`:

| Endpoint | Application Method | Purpose |
| --- | --- | --- |
| `/health` | GET | Service health |
| `/catalog/summary` | GET | Catalog summary |
| `/refine-cohort` | POST | JSON request, streaming SSE response |
| `/refine-cohort-sync` | POST | JSON request, synchronous result |

The inspected deployed application has no user login, browser session-cookie
authentication, bearer-token validation, or CSRF middleware. Credentials support
was not enabled. Origin is not used as proof of a user's identity. Application
code, request validation, Docker configuration, iframe CSP, and SSE proxy settings
remain unchanged.

Developers can use the HTTPS API base from `http://localhost:3000` with ordinary
browser fetch requests and JSON `Content-Type: application/json` for POSTs.
Cross-origin `credentials: "include"` is not supported by this existing policy.

### Backup and Restore

Active file restored: `/etc/nginx/sites-available/cora`, still enabled through
`/etc/nginx/sites-enabled/cora`.

Original configuration restored from:

```text
/var/backups/nginx/cora.before-localhost-cors.20261013T144155Z.conf
```

The temporary restricted configuration was backed up before restoring:

```text
/var/backups/nginx/cora.restricted-cors.before-restore.20261013T150259Z.conf
```

The restored file matches the original backup byte-for-byte. SHA-256:

```text
c321c4e02c3cee2d4c1bd666e85be330deee526bf3613ffceed591a3a6e56e56
```

`sudo nginx -t` passed and `sudo systemctl reload nginx` succeeded.
Nginx reports `ActiveState=active`, `SubState=running`, `ReloadResult=success`.

### Verification

All 22 HTTP checks passed at `2026-10-13T15:03:49Z`:

- Localhost GET requests to health and catalog summary return HTTP 200 with the exact localhost Allow-Origin header.
- Localhost JSON POST requests with `{}` reach both refinement endpoints and return their original HTTP 400 validation error, `Missing 'user_input' field`, with the localhost Allow-Origin header.
- Localhost OPTIONS preflights succeed with HTTP 200 on all four endpoints; the required GET or POST method and `content-type` header are allowed.
- The same four actual-request checks pass for the CORA origin, DataLens production origin, and an unrelated origin, confirming the requested restoration of existing access.
- The application page and health endpoint return HTTP 200 without an Origin header.
- All responses preserve the existing iframe CSP and `X-Frame-Options: SAMEORIGIN`, with no Allow-Credentials header.

Tests used HTTP requests with browser-style Origin and preflight headers.
The developer's running UI and a complete LLM refinement job were not exercised.

### Restore the Same Baseline Again

Run on the CORA VM if the original configuration needs to be reapplied:

```bash
sudo cp -a /var/backups/nginx/cora.before-localhost-cors.20261013T144155Z.conf /etc/nginx/sites-available/cora &&
sudo nginx -t &&
sudo systemctl reload nginx
```

Compare with the active configuration before using this backup after later
deployments, so subsequent changes are not overwritten.

## 2026-10-13: Allow CORA Iframes From the Developer's Localhost App

Applied at `2026-10-13T15:35:41Z` (10:35:41 America/Chicago), after the user
clarified that the development app embeds CORA in an iframe. This requires a
`frame-ancestors` exception, separate from API CORS permission.

### Single-Line Configuration Change

Added exactly `http://localhost:3000` to the existing CSP directive in
`/etc/nginx/sites-available/cora` (enabled through `/etc/nginx/sites-enabled/cora`):

```nginx
add_header Content-Security-Policy "frame-ancestors 'self' https://datalens.hs.uab.edu https://datalens-dev.hs.uab.edu https://datalens-test.hs.uab.edu https://datalens-qa.hs.uab.edu http://localhost:3000;" always;
```

The diff changes only that line. Existing allowed origins, original CORS
behavior, application code, authentication behavior, and other Nginx settings
remain unchanged. The existing `X-Frame-Options: SAMEORIGIN` remains as a legacy
fallback; current browsers use the enforced CSP `frame-ancestors` policy.

### Backup and Validation

The pre-change config was saved on the CORA VM:

```text
/var/backups/nginx/cora.before-localhost-iframe.20261013T153541Z.conf
```

`sudo nginx -t` passed, `sudo systemctl reload nginx` succeeded, and the service
reports `ActiveState=active`, `SubState=running`, `ReloadResult=success`.

### Browser and HTTP Verification

- Before the change, a temporary parent page at `http://localhost:3000` displayed CORA's iframe as "refused to connect".
- After reloading with the new policy, the same parent page successfully displayed CORA's heading, model selector, cohort input, example buttons, and workflow area inside the iframe.
- A parent page at `http://127.0.0.1:3000` still displayed "refused to connect", confirming that this distinct, unlisted origin was not added.
- Direct access to `https://cora.datalens.uab.edu/cora/` returns HTTP 200 with the updated CSP.
- The health endpoint returns HTTP 200, healthy status, and the existing `Access-Control-Allow-Origin: http://localhost:3000` for localhost API requests.

The temporary localhost test server and test tabs were closed after verification.
The actual developer application's code was not changed. The added source is
`http://localhost:3000`; other localhost ports and the `127.0.0.1` hostname are
not listed in the policy.

### Rollback This Iframe Exception

Run on the CORA VM to restore the immediately preceding configuration:

```bash
sudo cp -a /var/backups/nginx/cora.before-localhost-iframe.20261013T153541Z.conf /etc/nginx/sites-available/cora &&
sudo nginx -t &&
sudo systemctl reload nginx
```

If later configuration changes have been made, remove only `http://localhost:3000`
from `frame-ancestors`, then validate and reload instead of overwriting those changes.

## 2026-11-24: Post-Update Application Health Check

Checked after the user's DevOps/security updates, with final verification at
`2026-11-24T20:27:18Z` (14:27:18 America/Chicago).

### Outcome

CORA is available and a complete synthetic refinement succeeded. No recovery
action, service restart, configuration change, or application deployment was
needed. The VM's security updates were left intact. Only this repository log was
updated; there is no server-side change to roll back from this check.

### Infrastructure and Access

- DNS still resolves `cora.datalens.uab.edu` to `138.26.48.61`; SSH reaches `dockerdeploy`.
- The VM rebooted earlier today. Nginx and Docker started successfully and are both active and enabled at boot. No failed systemd units were reported.
- `cora-app` started at `2026-11-24T18:03:21Z`, is running, uses restart policy `unless-stopped`, and reports zero restarts and no OOM kill.
- The app remains bound to `127.0.0.1:8081` behind Nginx, with public HTTP/HTTPS listeners on ports 80 and 443.
- `nginx -t` passed. The CORA site configuration SHA-256 remains `22dafb4e8bed46e3d9350a8fb7442c34b6c44a0d33ab98e1641a1a098d7bee8e`, matching the October localhost-iframe change.
- The root filesystem is 7% used. After the test, the container used approximately 9.9 GiB of 22.92 GiB available memory and returned to approximately 0.09% CPU.

### Application Verification

- The HTTPS application page, JavaScript bundle, and CSS return HTTP 200. HTTP requests still redirect to HTTPS with HTTP 301.
- The health API returns HTTP 200 and `{"service":"cohort-refinement-assistant","status":"healthy"}`, including after the full refinement test.
- The catalog summary API returns HTTP 200 with populated data. Catalog data quality was not audited as part of this availability check.
- The live page renders its input, model selector, examples, and workflow UI in the browser, with no captured browser warnings or errors.
- A localhost JSON POST preflight returns HTTP 200 with `Access-Control-Allow-Origin: http://localhost:3000` and the required method/header permissions.
- The live CSP still includes the four DataLens origins, `'self'`, and `http://localhost:3000`. Iframe embedding itself was not retested in this check.

### End-to-End Refinement

Sent the synthetic input `Adults aged 18 years or older.` to
`/cora/api/refine-cohort`, requesting `gemini-3.1-flash-lite`.

- The response used HTTP 200 and `text/event-stream`.
- The first inference event arrived at 7.9 seconds.
- Expansion completed at 232.8 seconds, followed by drafting, refinement, terminology, verification, and revision cycles.
- At 420.5 seconds, the stream emitted its final result with status `finalized`, a nonempty cohort definition, and 21 reasoning steps.
- The test completed successfully without an error event or connection failure.

The first request after restart has a substantial delay before expansion
completes; model/index initialization was observed during this interval. This
check confirms successful execution, not a latency improvement or validation of
every selectable AI provider.

### Upcoming Certificate Maintenance

The current InCommon certificate is valid for `cora.datalens.uab.edu`, but expires
at **2026-12-04 23:59:59 UTC**. Renew and deploy it before that date to avoid an
HTTPS outage. Certificate files were not modified during this check.

## 2026-12-03: Generate CORA Certificate Renewal CSR

Generated on `dockerdeploy` (`138.26.48.61`) at `2026-12-03T15:42:40Z`
(09:42:40 America/Chicago) and downloaded to this project.

### Request Details

- Subject: `C=US, ST=Alabama, O=University of Alabama at Birmingham, CN=cora.datalens.uab.edu`.
- Subject Alternative Name: `DNS:cora.datalens.uab.edu`.
- Existing RSA-2048 private key reused; CSR signature uses SHA-256.
- Server CSR: `/etc/nginx/ssl/cora/renewals/cora.datalens.uab.edu-renewal-2026-12-03.csr`.
- Local CSR: `certificates/cora.datalens.uab.edu-renewal-2026-12-03.csr`.
- Ticket draft: `certificates/renewal-ticket-2026-12-03.txt`.

The existing key at `/etc/nginx/ssl/cora/cora.key` was checked and retained on
the server with its existing root ownership and mode 0600. No private key was
downloaded or added to this repository. The renewal directory is root-owned
with mode 0700.

### Verification

- OpenSSL reports the existing key is valid.
- CSR self-signature verification passed on both the server and local machine.
- CSR, existing certificate, and existing key have matching public keys.
- Server and local CSR SHA-256 match:

```text
5e418476bbb4cc4ff2c7191f5a3c0f05d01d381273819b00197e7195e9601d58
```

`nginx -t` passed. The active certificate, private key, and Nginx configuration
were not changed, and no reload was needed. The live certificate still expires
on December 4, 2026, at 23:59:59 UTC (5:59:59 PM CST).

### Pending Issuance and Installation

Submit the CSR with the ticket draft to the certificate authority. This is a
certificate signing request, not a renewed certificate. Once the authority
returns the issued certificate and intermediate chain, verify the hostname,
validity, and public-key match, back up the active certificate, install the new
chain, validate Nginx, and reload it. Those installation steps have not yet been
performed; the private key must remain on the server.

The issued certificate was subsequently installed on the same day, as recorded below.

## 2026-12-03: Install Renewed CORA TLS Certificate

Installed on `dockerdeploy` (`138.26.48.61`) at `2026-12-03T18:30:32Z`
(12:30:32 PM CST, America/Chicago).

### Certificate Preparation

- Download supplied by the user: `certificates/renewed-ssl-3-dec2026/cora_datalens_uab_edu.cer`.
- Prepared Nginx chain: `certificates/renewed-ssl-3-dec2026/cora_datalens_uab_edu.fullchain.pem`.
- The downloaded PEM bundle contained four certificates in root-first order. The original download was preserved. The prepared file contains the CORA leaf, Sectigo Public Server Authentication CA OV R36, and the cross-signed Sectigo Public Server Authentication Root R46, in that order. The self-signed USERTrust root is omitted from the served chain.
- Subject: `C=US, ST=Alabama, O=The University of Alabama at Birmingham, CN=cora.datalens.uab.edu`.
- SANs: `cora.datalens.uab.edu`, `www.cora.datalens.uab.edu`.
- Issuer: `Sectigo Public Server Authentication CA OV R36`.
- Serial: `7E10A320A067D9E665C8D8A3F676AB97`.
- Valid from `2026-12-03 00:00:00 UTC` through **`2027-06-19 23:59:59 UTC`** (June 19, 2027, 6:59:59 PM CDT).
- Certificate signatures, validity, server-authentication usage, hostname, and chain were checked. OpenSSL chain verification passed using system trust on both the local machine and the VM.
- The certificate public key matches the existing RSA-2048 private key at `/etc/nginx/ssl/cora/cora.key`. That key remains on the VM, unchanged, with mode `0600` and `root:root` ownership; it was not downloaded.

SHA-256 values:

```text
Original download: b887e8c114d1548fdf4fd9388017282343f3dac5224a41bc2d48b56fb0c6a6b1
Prepared fullchain: 3196532af0f632ac7e4866943ab19113389ea5c970f79e89fe065b6945be5c53
Leaf certificate: 77:6B:CA:D7:3A:BB:AE:DB:12:B2:E1:ED:2D:C2:0D:4B:4D:51:2D:DF:36:53:B1:47:84:FF:FE:47:E2:9A:77:33
Public key (DER): 275d09fb9ff2793d1c6b0e3666f838e9722fa923d27314861e3239f411e02954
```

### Backup and Deployment

Created root-owned backup directory, mode `0700`:

```text
/var/backups/nginx/cora-tls-20261203T183032Z/
  cora.crt                  Previous active certificate, original metadata preserved
  cora.nginx.conf           Active site configuration at deployment time
  renewal-verification.json Certificate validation details
```

The old certificate backup SHA-256 is
`aadf5146f14a5183477ebf6ebf0f8835e230e672747be7768597b6138c777c58`,
matching the pre-deployment active file.

Replaced `/etc/nginx/ssl/cora/cora.crt` atomically with the prepared chain,
retaining mode `0644` and `root:root` ownership. `sudo nginx -t` passed, followed
by a successful `sudo systemctl reload nginx`. The service reports
`ActiveState=active`, `SubState=running`, and `ReloadResult=success`.

The active site configuration `/etc/nginx/sites-available/cora` was unchanged;
its SHA-256 remains
`22dafb4e8bed46e3d9350a8fb7442c34b6c44a0d33ab98e1641a1a098d7bee8e`.
CORS behavior, the localhost iframe exception, routing, application code, and
authentication behavior were preserved. The `cora-app` container was not
restarted; it remains running with its original start time
`2026-11-24T18:03:21.199277012Z` and restart count zero.

### Verification After Reload

- A public TLS handshake with SNI, hostname verification, and certificate validation returned `Verify return code: 0 (ok)`. The server presents the expected three-certificate chain and the renewed leaf fingerprint above.
- Public HTTPS GET `/cora/` returned HTTP 200.
- Public HTTPS GET `/cora/api/health` returned HTTP 200 and `{"service":"cohort-refinement-assistant","status":"healthy"}`.
- The same health check passed directly against the VM's loopback HTTPS listener with hostname validation (`curl --resolve cora.datalens.uab.edu:443:127.0.0.1`).
- An OPTIONS preflight to `/cora/api/refine-cohort` from `http://localhost:3000`, requesting POST and `content-type`, returned HTTP 200 with the exact localhost Allow-Origin and the required method/header permissions.
- The returned iframe CSP still includes `'self'`, the four DataLens origins, and `http://localhost:3000`.
- The app rendered its heading, model selector, cohort input, example buttons, and workflow stages in the browser over HTTPS. No browser warnings or errors were captured.

These checks verify the renewed TLS deployment, page rendering, health API,
and existing localhost preflight behavior. A complete AI refinement job and
iframe embedding were not rerun for this certificate-only deployment.

### Rollback

Run on the CORA VM to restore the previous certificate:

```bash
sudo cp -a /var/backups/nginx/cora-tls-20261203T183032Z/cora.crt /etc/nginx/ssl/cora/cora.crt &&
sudo nginx -t &&
sudo systemctl reload nginx
```

Then verify the served certificate and `/cora/api/health`. The site configuration
and private key were unchanged, so they do not need restoring for this rollback.
The previous certificate expires on **December 4, 2026, at 23:59:59 UTC**;
restoring it after that time would restore an expired certificate.

## 2026-12-15: Deploy GPT-6 Sol in CORA

The model picker now defaults to GPT-6 Sol (OpenAI). The streaming and
synchronous refinement endpoints honor the requested model. The OpenAI client
sends the documented model ID `gpt-6-sol` with low reasoning effort.
[OpenAI model documentation](https://developers.openai.com/api/docs/models/gpt-6-sol)

Updated `Frontend/src/components/CohortInput.jsx`, `Backend/app.py`, and
`Backend/services/llm_service.py` in the local checkout and in
`/home/ubuntu/cora-deployment` on `dockerdeploy`.

The VM cutover began at `2026-12-15T15:07:34Z` (9:07:34 AM CST).
The Docker image build stalled, so the replacement container uses the
previous image with read-only mounts for the two backend files and the built
frontend. The files are stored in `/var/lib/cora/releases/20261215-gpt-6-sol/`.
The previous server source files are saved in its `previous-source/`
subdirectory.

The local frontend build passed, and actual requests from the local backend
and the replacement container returned responses from `gpt-6-sol`. After the
workers initialized, the live health endpoint and the new frontend bundle
passed at `2026-12-15T15:11:48Z`.

The live browser showed GPT-6 Sol selected by default, and the catalog API
returned a populated summary. A synthetic refinement submitted with
`gpt-6-sol` reached `finalized` in 330.9 seconds, with a nonempty cohort
definition and 17 workflow steps. The live backend logged responses from
`gpt-6-sol`. A local check also verified that both refinement endpoints pass
the selected model to the workflow.

### Rollback

The previous container is retained on the VM. To restore it, run:

```bash
sudo docker stop --timeout 15 cora-app &&
sudo docker rename cora-app cora-app-sol-rolled-back-20261215 &&
sudo docker rename cora-app-before-gpt-6-sol-20261215 cora-app &&
sudo docker start cora-app
```

Wait for the workers to initialize, then check the live `/cora/api/health`
endpoint.

## 2026-12-21: Deploy reviewed cohorts and PDF export

Deployed commit `e5cc55713010c5a7376c74deca6c70cf65b0893f` to
`dockerdeploy` (`138.26.48.61`) for [CORA](https://cora.datalens.uab.edu/cora/).
The cutover started at `2026-12-21T19:24:52Z`. Public startup checks passed
at `2026-12-21T19:25:36Z`.

- Image `cora-datalens:e5cc557`, ID `sha256:4fae7ad9779e86f7f8e02883117bf717bdf03e34e8e07e7db252abe5fb43e4be`.
- Release directory `/var/lib/cora/releases/e5cc557/`. The live `cora-app` uses three Gunicorn gevent workers and binds `127.0.0.1:8081` to container port `8080`.
- The image builds on the exact previous image. The release adds the three approval stages, catalog-grounded mapping review, GPT-6 Luna with high reasoning, the Gemini option, the i2b2 index, and PDF export. The i2b2 index passed `PRAGMA quick_check` and code lookups and is mounted read-only.
- Runtime credentials are read from the root-owned release environment file with mode `0600`. The production database is a writable copy of the pre-cutover snapshot. The staging database is separate.

### Verification

- The frontend build and all 10 backend tests passed. The candidate catalog summary matched production across all 287 returned rows. A fixture verified PDF export with an ICD-9-CM fallback. Two identical Gemini submissions opened distinct review runs.
- The candidate Chrome run with Luna paused at each approval and exported the approved cohort with the expected terminology mappings. The initial candidate download exceeded the temporary proxy's in-memory request buffer. Increasing that buffer in the temporary proxy allowed the export to pass. The temporary proxy and candidate were stopped at cutover.
- Public HTTPS, health, and catalog summary passed after cutover. The active Nginx configuration matched its backup, and the iframe headers and `http://localhost:3000` CORS preflight matched the pre-cutover baseline. Three worker boots were logged with no errors or tracebacks at the post-test check.
- The public Chrome run used GPT-6 Luna with high reasoning. All three review stages paused for approval. The final results and downloaded four-page PDF preserved the adult type 2 diabetes cohort, first recorded metformin exposure as index, AKI inclusion on days 1–365, and exclusion of AKI before or on index. The results and PDF included diabetes SNOMED `44054006`, metformin RxNorm `6809`, AKI SNOMED `14669001`, the catalog's ICD-10-CM codes, and matching i2b2 paths. The final i2b2 path continued onto page four.

### Rollback

The prior container is stopped and retained as `cora-app-before-e5cc557`, with
its original image, database, and mounts. The SQLite backup passed
`PRAGMA quick_check` and is stored at
`/var/lib/cora/releases/e5cc557/rollback/pre-cutover-cohort.db`. The earlier
baseline snapshot, Nginx site copy, and container manifest are in the same
`rollback` directory.

To restore the prior release, run on `dockerdeploy`:

```bash
sudo docker stop --timeout 30 cora-app &&
sudo docker rename cora-app cora-app-e5cc557-rolled-back &&
sudo docker rename cora-app-before-e5cc557 cora-app &&
sudo docker start cora-app
```

After the workers initialize, verify the public `/cora/`, `/cora/api/health`,
and `/cora/api/catalog/summary` routes. The restored container uses its original
database. Retain the rolled-back container and the release database for diagnosis.
