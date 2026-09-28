import { Duration } from 'aws-cdk-lib';
import * as cw from 'aws-cdk-lib/aws-cloudwatch';
import type { Distribution } from 'aws-cdk-lib/aws-cloudfront';
import type { Construct } from 'constructs';
import type { Data } from './data';
import type { runtime } from './runtime';

export function monitor(scope: Construct, data: Data, compute: ReturnType<typeof runtime>, cdn: Distribution) {
  const period = Duration.minutes(1);
  const lag = compute.processor.metric('IteratorAge', { period, statistic: 'Maximum' });
  const failed = compute.worker.metricErrors({ period });
  const queue = data.jobs.metricApproximateAgeOfOldestMessage({ period, statistic: 'Maximum' });
  const cloud = (service: string, metricName: string, statistic = 'Sum') => new cw.Metric({
    namespace: 'PeakClip', metricName, dimensionsMap: { Service: service }, period, statistic,
  });

  const alarms: [string, cw.IMetric, number, number][] = [
    ['ConsumerLag', lag, 12000, 3],
    ['ProcessorErrors', compute.processor.metricErrors({ period }), 1, 2],
    ['ProcessorThrottles', compute.processor.metricThrottles({ period }), 1, 2],
    ['WorkerErrors', failed, 1, 2],
    ['FailedJobAttempts', cloud('Worker', 'FailedAttempts'), 1, 2],
    ['QueueAge', queue, 120, 3],
    ['DeadLetters', data.failedJobs.metricApproximateNumberOfMessagesVisible({ period }), 1, 1],
    ['FailedKinesisBatches', data.failedRecords.metricApproximateNumberOfMessagesVisible({ period }), 1, 1],
    ['RecorderErrors', cloud('Recorder', 'ArchiveErrors'), 1, 2],
  ];
  for (const [id, metric, threshold, evaluationPeriods] of alarms) {
    new cw.Alarm(scope, id, {
      metric, threshold, evaluationPeriods,
      comparisonOperator: cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cw.TreatMissingData.NOT_BREACHING,
    });
  }

  new cw.Dashboard(scope, 'PipelineMetrics').addWidgets(
    new cw.GraphWidget({ title: 'Chat flow, records/minute', left: [
      data.chat.metric('IncomingRecords', { period, statistic: 'Sum' }),
      cloud('Processor', 'UniqueEvents'), cloud('Processor', 'DuplicateEvents'),
      cloud('Processor', 'LateEvents'),
    ] }),
    new cw.GraphWidget({ title: 'Consumer iterator age and batch duration', left: [
      lag, cloud('Processor', 'BatchDurationMs', 'Average'),
    ] }),
    new cw.GraphWidget({ title: 'Video processing and uploads', left: [
      cloud('Worker', 'ClipDurationMs', 'Average'), cloud('Worker', 'UploadDurationMs', 'Average'),
    ] }),
    new cw.GraphWidget({ title: 'Queue backlog and failures', left: [
      data.jobs.metricApproximateNumberOfMessagesVisible({ period }), failed,
    ] }),
    new cw.GraphWidget({ title: 'CloudFront cache hit rate', left: [
      cdn.metricCacheHitRate({ period, statistic: 'Average' }),
    ] }),
  );
}
