import { App, CfnOutput, Fn, Stack, Tags } from 'aws-cdk-lib';
import { data } from '../lib/data';
import { delivery, storage } from '../lib/delivery';
import { monitor } from '../lib/monitoring';
import { profiles } from '../lib/profile';
import { runtime } from '../lib/runtime';

const app = new App();
const requested: unknown = app.node.tryGetContext('environment') ?? 'demo';
if (requested !== 'demo' && requested !== 'benchmark') throw new Error('Use demo or benchmark');
const profile = profiles[requested];
const hosts = String(app.node.tryGetContext('hlsHosts') ?? '');
const capacity = app.node.tryGetContext('capacity') ?? 'provisioned';
if (!['provisioned', 'on-demand'].includes(capacity)) throw new Error('Use provisioned or on-demand');
const stack = new Stack(app, 'PeakClip-' + requested, {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: process.env.CDK_DEFAULT_REGION ?? 'us-east-1' },
});
Tags.of(stack).add('Application', 'PeakClip');
Tags.of(stack).add('Environment', requested);
const tables = data(stack, profile, capacity === 'on-demand');
const assets = storage(stack, profile);
const functions = runtime(stack, profile, tables, assets.media, hosts);
const cdn = delivery(stack, assets, Fn.select(2, Fn.split('/', functions.api.apiEndpoint)));
const metricDistribution = app.node.tryGetContext('cdnMetricDistribution');
if (typeof metricDistribution === 'string' && metricDistribution) {
  functions.apiHandler.addEnvironment('CDN_DISTRIBUTION', metricDistribution);
}
monitor(stack, tables, functions, cdn);
for (const [name, value] of Object.entries({
  Website: 'https://' + cdn.distributionDomainName,
  Api: functions.api.apiEndpoint,
  WebBucket: assets.web.bucketName,
  IngestionStream: tables.chat.streamName,
  DistributionId: cdn.distributionId,
  AdminSecretArn: functions.admin.secretArn,
})) new CfnOutput(stack, name, { value });
