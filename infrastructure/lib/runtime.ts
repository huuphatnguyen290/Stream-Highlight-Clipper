import * as path from 'node:path';
import { Duration, IgnoreMode, Size } from 'aws-cdk-lib';
import * as gateway from 'aws-cdk-lib/aws-apigatewayv2';
import * as integrations from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as ecrAssets from 'aws-cdk-lib/aws-ecr-assets';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as sources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as secrets from 'aws-cdk-lib/aws-secretsmanager';
import type { Construct } from 'constructs';
import type { Data } from './data';
import type { Profile } from './profile';

export function runtime(scope: Construct, profile: Profile, data: Data, media: s3.IBucket,
                        hosts: string) {
  const root = path.join(__dirname, '..', '..');
  const code = lambda.Code.fromAsset(root, {
    ignoreMode: IgnoreMode.GLOB,
    exclude: ['.git', '.tools', '.runtime', '.venv', 'apps', 'infrastructure', 'tests',
      'benchmarks', 'docs', '**/__pycache__', '.pytest_cache', '.ruff_cache', 'IMPLEMENTATION_PLAN.md',
      'AGENTS.md', 'scripts', 'Dockerfile.worker', 'Dockerfile.local', '.dockerignore', 'sample-media',
      '.env', '.env.example', '.github'],
  });
  const logGroup = (id: string) => new logs.LogGroup(scope, id, { retention: profile.logDays });
  const environment = {
    CATALOG_TABLE: data.catalog.tableName, SEGMENTS_TABLE: data.segments.tableName,
    BUCKETS_TABLE: data.buckets.tableName, JOBS_QUEUE: data.jobs.queueUrl,
    MEDIA_BUCKET: media.bucketName, HLS_HOSTS: hosts, ALLOWED_LATENESS: '15',
    CHAT_STREAM: data.chat.streamName, JOBS_QUEUE_NAME: data.jobs.queueName,
  };
  const python = (id: string, handler: string, seconds: number, extra: Record<string, string> = {}) =>
    new lambda.Function(scope, id, {
      runtime: lambda.Runtime.PYTHON_3_12, code, handler: 'peakclip.cloud.' + handler + '.handler',
      timeout: Duration.seconds(seconds), memorySize: 1024, environment: { ...environment, ...extra },
      logGroup: logGroup(id + 'Logs'),
    });
  const processor = python('Processor', 'consumer', 30);
  data.buckets.grant(processor, 'dynamodb:GetItem', 'dynamodb:PutItem');
  processor.addEventSource(new sources.KinesisEventSource(data.chat, {
    startingPosition: lambda.StartingPosition.TRIM_HORIZON, batchSize: profile.batchSize,
    maxBatchingWindow: Duration.seconds(1), parallelizationFactor: 1,
    reportBatchItemFailures: true, bisectBatchOnError: true, retryAttempts: 4,
    maxRecordAge: Duration.minutes(5), onFailure: new sources.SqsDlq(data.failedRecords),
  }));

  const detector = python('Detector', 'detector', 58);
  data.catalog.grant(detector, 'dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:PutItem');
  data.buckets.grant(detector, 'dynamodb:Query');
  const recorder = python('Recorder', 'recording', 55);
  data.catalog.grant(recorder, 'dynamodb:Query');
  data.segments.grant(recorder, 'dynamodb:Query', 'dynamodb:PutItem');
  media.grantPut(recorder, 'streams/*');
  const dispatcher = python('Dispatcher', 'dispatch', 30);
  data.catalog.grant(dispatcher, 'dynamodb:Query', 'dynamodb:UpdateItem');
  data.jobs.grantSendMessages(dispatcher);
  for (const [id, fn] of [['Detect', detector], ['Capture', recorder], ['Queue', dispatcher]] as const) {
    new events.Rule(scope, id, {
      schedule: events.Schedule.rate(Duration.minutes(1)),
      targets: [new targets.LambdaFunction(fn, { retryAttempts: 1, maxEventAge: Duration.minutes(2) })],
    });
  }

  const worker = new lambda.DockerImageFunction(scope, 'VideoWorker', {
    code: lambda.DockerImageCode.fromImageAsset(root, {
      file: 'Dockerfile.worker', platform: ecrAssets.Platform.LINUX_AMD64,
    }),
    memorySize: 3008, ephemeralStorageSize: Size.gibibytes(3),
    timeout: Duration.minutes(5), reservedConcurrentExecutions: profile.workerConcurrency,
    environment: { ...environment, CLIP_RETENTION_DAYS: String(profile.retainDays) },
    logGroup: logGroup('WorkerLogs'),
  });
  worker.addEventSource(new sources.SqsEventSource(data.jobs, { batchSize: 1, reportBatchItemFailures: true }));
  data.catalog.grant(worker, 'dynamodb:UpdateItem');
  data.segments.grant(worker, 'dynamodb:Query');
  media.grantRead(worker, 'streams/*');
  media.grantPut(worker, 'clips/*');
  media.grantDelete(worker, 'clips/*');

  const simulator = python('Simulator', 'simulation', 900);
  data.catalog.grant(simulator, 'dynamodb:GetItem', 'dynamodb:PutItem');
  data.chat.grantWrite(simulator);
  const admin = new secrets.Secret(scope, 'AdminToken', {
    generateSecretString: { excludePunctuation: true, passwordLength: 40 },
  });
  const apiHandler = python('RestHandler', 'http', 15, {
    PROCESSOR_NAME: processor.functionName, ADMIN_SECRET: admin.secretArn,
    SIMULATOR_FUNCTION: simulator.functionName, MEDIA_BASE_URL: '',
  });
  admin.grantRead(apiHandler);
  simulator.grantInvoke(apiHandler);
  data.catalog.grant(apiHandler, 'dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:PutItem');
  apiHandler.addToRolePolicy(new iam.PolicyStatement({
    actions: ['cloudwatch:GetMetricData'], resources: ['*'],
  }));
  const api = new gateway.HttpApi(scope, 'HttpApi', {
    defaultIntegration: new integrations.HttpLambdaIntegration('PeakClipRouter', apiHandler),
  });
  if (api.defaultStage) {
    const stage = api.defaultStage.node.defaultChild as gateway.CfnStage;
    stage.defaultRouteSettings = { throttlingRateLimit: 40, throttlingBurstLimit: 80 };
  }
  return { api, apiHandler, processor, detector, recorder, worker, admin };
}
