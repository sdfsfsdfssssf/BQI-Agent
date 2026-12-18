# Public BQI.P11 Control Tower on Render

This blueprint deploys the dashboard as a **public, read-only** website. It does not deploy the media-production worker or enable YouTube publishing.

## Deploy

1. Sign in to [Render](https://dashboard.render.com/) and connect the GitHub account that can access `sdfsfsdfssssf/BQI-Agent`.
2. Select **New + → Blueprint**.
3. Choose repository `sdfsfsdfssssf/BQI-Agent` and branch `feature/autonomous-video-factory-control-tower`.
4. Render detects the root `render.yaml`. Review the service named `bqi-p11-control-tower` and create it on the Free plan.
5. Wait for the first deploy to finish. Open the `onrender.com` URL shown by Render.

The blueprint sets `BQI_PUBLIC_READ_ONLY=true`, uses the Render-assigned `PORT`, and disables automatic deploys. The dashboard validates the Render hostname and exposes only a redacted operational status. The pipeline launch endpoint returns HTTP 403 in public mode.

## Important limitations

- The website is public: anyone with its URL can view the dashboard.
- The public API omits raw logs, local filesystem paths, source URLs, detailed audit reasons, and internal error text.
- The public dashboard is monitoring-only. It cannot start production runs, edit configuration, access source media, or publish to YouTube.
- The Render Free web service may sleep when idle and take time to wake.
- This is not a deployment of the complete media factory. Production requires a separate persistent worker/storage design and valid Douyin source evidence.
- The repository change is on a draft pull request. Do not merge it unless the repository owner explicitly decides to do so.

## Troubleshooting

- If Render cannot find the Blueprint, verify the selected branch is `feature/autonomous-video-factory-control-tower` and that the root `render.yaml` exists.
- If the app returns HTTP 421, check that Render supplied `RENDER_EXTERNAL_HOSTNAME` and that the request uses the service's assigned hostname.
- If the build fails, inspect the Render deploy logs and the GitHub Actions checks for the selected commit.
