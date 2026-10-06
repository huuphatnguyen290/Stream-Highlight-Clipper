# AWS cost estimate

Illustrative US East (N. Virginia) pricing checked on December 4, 2026, in USD. The demo estimate assumes a 730-hour month, one registered stream, 20 hours of source video, 200 clips, 10,000 API requests, 10 GB viewer transfer and one provisioned shard. Region, cache behavior, retries, data volume, AWS pricing tier and billing credits can change the result.

| Service | Basis | Estimated monthly amount |
| --- | --- | ---: |
| Kinesis Data Streams | 730 hours × $0.015 plus small-record payload units | $11–12 |
| Lambda | Scheduled evaluation and capture, batch consumption, API, 200 short video jobs at about 3 GB | $2–8 |
| DynamoDB | Up to about 10.5 million WRUs for continuous transactional state and trend writes, plus aggregate reads and other writes | $7–11 |
| S3 Standard | Roughly 36,000 two-second segment PUTs during 20 hours, clip artifacts and storage | $0.50–2 |
| CloudFront | 10 GB of illustrative North American transfer plus HTTPS requests | $1–2 |
| API Gateway HTTP API and SQS | 10,000 HTTP requests and bounded queue traffic | Under $1 |
| CloudWatch and Secrets Manager | Logs, alarms, dashboard, custom and additional CDN metrics, one secret | $9–20 |
| ECR | One bounded worker image | Under $1 |

A working budget for this model is **$31–57/month** before credits, taxes, or unexpected load. Idle Kinesis alone costs about $10.95 in a 730-hour month. The benchmark profile's sixteen shards cost about $0.24 per hour before request charges. A five-minute test at 5,000 records/s sends 1.5 million records. At $0.014 per million small provisioned PUT payload units, that specific ingestion component is about $0.02. Include actual Lambda runtime, DynamoDB contention, shards, egress and retained logs in the benchmark budget. This estimate assumes neither an account credit nor a Free Tier discount.

Open Billing and Cost Management → Budgets, create a monthly cost budget for the selected environment or account, and enter thresholds for 50%, 80% and 100% of the budget. Configure an email recipient on the budget. Use the `Application` and `Environment` cost-allocation tags and confirm the post-test totals in Cost Explorer. Set down-time aside for teardown because CloudFront and AWS billing data can take time to settle. [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)

Pricing sources include [Kinesis](https://aws.amazon.com/kinesis/data-streams/pricing/), [Lambda](https://aws.amazon.com/lambda/pricing/), [DynamoDB](https://aws.amazon.com/dynamodb/pricing/), [S3](https://aws.amazon.com/s3/pricing/), [CloudFront](https://aws.amazon.com/cloudfront/pricing/), [API Gateway](https://aws.amazon.com/api-gateway/pricing/), [SQS](https://aws.amazon.com/sqs/pricing/), [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/), and [Secrets Manager](https://aws.amazon.com/secrets-manager/pricing/).
