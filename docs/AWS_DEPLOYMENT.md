# AWS deployment

Prerequisites are Python 3.12+, Node 22, Docker, and an AWS CLI profile for the intended account. The deployment region defaults to `us-east-1`. The stack names are `PeakClip-demo` and `PeakClip-benchmark`.

The demo uses one provisioned shard, two video-worker concurrency slots, seven-day log retention and 30-day clip retention. The benchmark profile uses sixteen shards, eight worker slots, 14-day logs and seven-day clips. Keep benchmark capacity temporary.

## Local synthesis

```sh
cd infrastructure
npm ci
npm run build
npx cdk synth -c environment=demo
npx cdk synth -c environment=benchmark
```

## Deploy after authorization

Use an account with CDK bootstrap permissions plus permissions to create the resources described by the synthesized template. Verify AWS identity and inspect the deployment diff before creating resources. The `hlsHosts` context is a comma-separated list of exact authorized playback/capture hosts without schemes or paths.

```sh
aws sts get-caller-identity
export BUILDX_NO_DEFAULT_ATTESTATIONS=1
npx cdk bootstrap
npx cdk diff -c environment=demo -c hlsHosts=video.example.org
npx cdk deploy -c environment=demo -c hlsHosts=video.example.org --outputs-file .peakclip-outputs.json
```

Use `-c capacity=on-demand` to switch a profile to on-demand Kinesis. Build the worker asset on Docker with outbound access to the public Lambda base image and pinned FFmpeg GitHub release. In PowerShell, set the Docker variable with `$env:BUILDX_NO_DEFAULT_ATTESTATIONS = '1'` before deployment. AWS adds a generated Secrets Manager token for the protected routes. Retrieve it with the AWS CLI using the `AdminSecretArn` output and store it in the shell environment without printing it or adding it to frontend build variables. [Lambda container image requirements](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)

Publish the frontend build to the private site bucket. Upload the HTML with a short cache lifetime and use long immutable caching for Vite's hashed assets.

```sh
cd ../apps/frontend
npm ci
npm run build
aws s3 sync dist/assets s3://WEB_BUCKET/assets --cache-control "public,max-age=31536000,immutable"
aws s3 cp dist/index.html s3://WEB_BUCKET/index.html --cache-control "no-cache,max-age=0,must-revalidate"
aws cloudfront create-invalidation --distribution-id DISTRIBUTION_ID --paths "/index.html" "/"
```

Open the `Website` stack output. Use its same-origin `/api` endpoint with a bearer token to register a stream using `POST /api/streams`, followed by `POST /api/streams/STREAM_ID/simulate`. The HLS source must be user-owned or licensed, playable without exposing credentials, enable browser CORS for the web origin, and retain at least 90 seconds in its rolling playlist. A tighter origin retention can leave gaps with one-minute capture. Additional CloudFront metrics appear in the CloudWatch dashboard. To expose cache-hit figures in the protected browser metrics, deploy with `-c cdnMetricDistribution=DISTRIBUTION_ID` after the distribution has an ID.

## Verify and tear down

Check Kinesis consumer errors and iterator age, recorder errors, job queue depth, video Lambda errors, CloudFront status, and S3 origin access before a real test. CloudWatch, S3, ECR, and Kinesis costs can continue while the app is idle.

```sh
cd ../../infrastructure
npx cdk destroy -c environment=demo -c hlsHosts=video.example.org
npx cdk destroy -c environment=benchmark -c hlsHosts=video.example.org
```

Run the destroy command only for the deployed profile you intend to remove. The demo and benchmark stacks use destructive removal policies. Retain required clips or benchmark evidence before destroying. Confirm the stack is gone, confirm CloudFront and Kinesis deletion, inspect residual CloudWatch log groups, and remove obsolete ECR images or CDK bootstrap assets when their account is no longer using them. Review AWS Budgets and Cost Explorer after usage has posted. [AWS CDK CLI reference](https://docs.aws.amazon.com/cdk/v2/guide/cli.html)
