import { Duration, RemovalPolicy } from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as kinesis from 'aws-cdk-lib/aws-kinesis';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import type { Construct } from 'constructs';
import type { Profile } from './profile';

const stringKey = (name: string) => ({ name, type: dynamodb.AttributeType.STRING });

export function data(scope: Construct, profile: Profile, onDemand: boolean) {
  const chat = new kinesis.Stream(scope, 'Chat', {
    streamMode: onDemand ? kinesis.StreamMode.ON_DEMAND : kinesis.StreamMode.PROVISIONED,
    ...(onDemand ? {} : { shardCount: profile.shards }),
    encryption: kinesis.StreamEncryption.MANAGED,
    retentionPeriod: Duration.days(1),
  });

  const dynamo = (id: string) => new dynamodb.Table(scope, id, {
    partitionKey: stringKey('pk'),
    sortKey: stringKey('sk'),
    billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
    encryption: dynamodb.TableEncryption.AWS_MANAGED,
    timeToLiveAttribute: 'expires',
    removalPolicy: RemovalPolicy.DESTROY,
  });

  const catalog = dynamo('Catalog');
  const buckets = dynamo('Buckets');
  const segments = dynamo('Segments');
  for (const [indexName, pk, sk] of [
    ['feed', 'feedPk', 'feedSk'],
    ['stream', 'streamPk', 'streamSk'],
    ['score', 'scorePk', 'scoreSk'],
    ['stream-score', 'streamScorePk', 'scoreSk'],
    ['jobs', 'jobPk', 'jobSk'],
  ]) {
    catalog.addGlobalSecondaryIndex({
      indexName, partitionKey: stringKey(pk), sortKey: stringKey(sk),
      projectionType: dynamodb.ProjectionType.ALL,
    });
  }

  const queue = (id: string) => new sqs.Queue(scope, id, {
    encryption: sqs.QueueEncryption.SQS_MANAGED,
    enforceSSL: true,
    retentionPeriod: Duration.days(7),
  });

  const failedJobs = queue('FailedJobs');
  const failedRecords = queue('FailedRecords');
  const jobs = new sqs.Queue(scope, 'ClipJobs', {
    encryption: sqs.QueueEncryption.SQS_MANAGED,
    enforceSSL: true,
    visibilityTimeout: Duration.minutes(30),
    retentionPeriod: Duration.days(2),
    deadLetterQueue: { queue: failedJobs, maxReceiveCount: 5 },
  });
  return { chat, catalog, buckets, segments, jobs, failedJobs, failedRecords };
}
export type Data = ReturnType<typeof data>;
