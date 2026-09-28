import { Duration, RemovalPolicy } from 'aws-cdk-lib';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as s3 from 'aws-cdk-lib/aws-s3';
import type { Construct } from 'constructs';
import type { Profile } from './profile';

export function storage(scope: Construct, profile: Profile) {
  const common = {
    blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
    encryption: s3.BucketEncryption.S3_MANAGED,
    enforceSSL: true,
    removalPolicy: RemovalPolicy.DESTROY,
    autoDeleteObjects: true,
  };
  const media = new s3.Bucket(scope, 'Media', {
    ...common,
    lifecycleRules: [
      { prefix: 'streams/', expiration: Duration.days(1) },
      { prefix: 'clips/', expiration: Duration.days(profile.retainDays),
        abortIncompleteMultipartUploadAfter: Duration.days(1) },
    ],
  });
  const web = new s3.Bucket(scope, 'Web', common);
  return { media, web };
}

export function delivery(scope: Construct, assets: ReturnType<typeof storage>, apiHost: string) {
  const secure = {
    viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    responseHeadersPolicy: cloudfront.ResponseHeadersPolicy.SECURITY_HEADERS,
  };
  const spa = new cloudfront.Function(scope, 'SpaRouting', {
    code: cloudfront.FunctionCode.fromInline(
      "function handler(event) { var request = event.request; if (!request.uri.includes('.')) " +
      "{ request.uri = '/index.html'; } return request; }",
    ),
  });
  const clips = origins.S3BucketOrigin.withOriginAccessControl(assets.media);
  return new cloudfront.Distribution(scope, 'Cdn', {
    defaultRootObject: 'index.html',
    priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
    publishAdditionalMetrics: true,
    defaultBehavior: {
      ...secure, origin: origins.S3BucketOrigin.withOriginAccessControl(assets.web),
      cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED, compress: true,
      functionAssociations: [{ function: spa, eventType: cloudfront.FunctionEventType.VIEWER_REQUEST }],
    },
    additionalBehaviors: {
      'clips/*': { ...secure, origin: clips, cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED },
      'api/*': {
        ...secure, origin: new origins.HttpOrigin(apiHost),
        allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
        cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
        originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
        compress: true,
      },
    },
  });
}
