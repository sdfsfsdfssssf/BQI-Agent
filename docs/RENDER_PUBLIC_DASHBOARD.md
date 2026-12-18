# Public BQI.P11 Control Tower on Render

This blueprint deploys a public dashboard with **anonymous read-only access** and optional owner-only controls protected by `BQI_ADMIN_TOKEN`. It does not deploy a separate media-production worker or enable YouTube publishing.

## Deploy

1. Sign in to [Render](https://dashboard.render.com/) and connect the GitHub account that can access `sdfsfsdfssssf/BQI-Agent`.
2. Select **New + → Blueprint**.
3. Choose repository `sdfsfsdfssssf/BQI-Agent` and branch `feature/autonomous-video-factory-control-tower`.
4. Render detects the root `render.yaml`. Review the service named `bqi-p11-control-tower` and create it on the Free plan.
5. Wait for the first deploy to finish. Open the `onrender.com` URL shown by Render.

The blueprint sets `BQI_PUBLIC_READ_ONLY=true`, uses the Render-assigned `PORT`, and disables automatic deploys. The dashboard validates the Render hostname. Anonymous visitors receive only a redacted status projection. The owner may set a strong `BQI_ADMIN_TOKEN` in Render Environment; after entering that token in the dashboard, the browser receives authenticated operational status and can request a pipeline run. All state-changing requests require the exact HTTPS Render Origin and a valid Bearer token. If the token is absent, the dashboard remains read-only.

## Important limitations

- The website is public: anyone with its URL can view the dashboard.
- The public API omits raw logs, local filesystem paths, source URLs, detailed audit reasons, and internal error text.
- Anonymous visitors cannot start production runs, edit configuration, access source media, or publish to YouTube. The authenticated owner control currently exposes pipeline start only; it does not add source upload, configuration editing, or YouTube publishing.
- The Render Free web service may sleep when idle and take time to wake.
- This is not a deployment of the complete media factory. Production requires valid Douyin source evidence, editorial approvals, media dependencies/storage, and a separate persistent worker/storage design. The free web service may sleep and has ephemeral local storage; a pipeline run without valid source evidence must block rather than fabricate output.
- The repository change is on a draft pull request. Do not merge it unless the repository owner explicitly decides to do so. Keep `BQI_ADMIN_TOKEN` private and rotate it if exposed.

## Troubleshooting

- If Render cannot find the Blueprint, verify the selected branch is `feature/autonomous-video-factory-control-tower` and that the root `render.yaml` exists.
- If the app returns HTTP 421, check that Render supplied `RENDER_EXTERNAL_HOSTNAME` and that the request uses the service's assigned hostname.
- If the build fails, inspect the Render deploy logs and the GitHub Actions checks for the selected commit.
