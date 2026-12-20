const cdk = require("aws-cdk-lib");
const { aws_iam: iam, aws_ecr: ecr, aws_lambda: lambda, aws_logs: logs } = cdk;
const app = new cdk.App();
const env = { account: process.env.CDK_DEFAULT_ACCOUNT, region: "ap-northeast-2" };
const base = new cdk.Stack(app, "LawDiffDelivery", { env });
const name = "lawdiff-mcp";
const repo = new ecr.Repository(base, "Images", {
  repositoryName: name,
  lifecycleRules: [{ maxImageCount: 5 }],
});
repo.grantPull(new iam.ServicePrincipal("lambda.amazonaws.com", {
  conditions: { ArnLike: { "aws:SourceArn": base.formatArn({
    service: "lambda", resource: "function", resourceName: name,
    arnFormat: cdk.ArnFormat.COLON_RESOURCE_NAME,
  }) } },
}));
const issuer = "token.actions.githubusercontent.com";
const provider = new iam.CfnOIDCProvider(base, "GitHub", {
  url: "https://" + issuer, clientIdList: ["sts.amazonaws.com"],
});
const role = new iam.Role(base, "Publish", {
  assumedBy: new iam.FederatedPrincipal(provider.ref, {
    StringEquals: {
      [issuer + ":aud"]: "sts.amazonaws.com",
      [issuer + ":sub"]: "repo:serithemage@3435720/law-semantic-diff@1494642222:ref:refs/heads/main",
    },
  }, "sts:AssumeRoleWithWebIdentity"),
});
repo.grantPullPush(role);
role.addToPolicy(new iam.PolicyStatement({
  // The release reads the previous image to restore it, and the URL to test it.
  actions: ["lambda:UpdateFunctionCode", "lambda:GetFunctionConfiguration",
    "lambda:GetFunction", "lambda:GetFunctionUrlConfig"],
  resources: [base.formatArn({ service: "lambda", resource: "function",
    resourceName: name, arnFormat: cdk.ArnFormat.COLON_RESOURCE_NAME })],
}));
new cdk.CfnOutput(base, "Publisher", { value: role.roleArn });

const runtime = new cdk.Stack(app, "LawDiffService", { env });
const images = ecr.Repository.fromRepositoryName(runtime, "Images", name);
const logGroup = new logs.LogGroup(runtime, "Logs", {
  retention: logs.RetentionDays.ONE_WEEK,
});
const fn = new lambda.DockerImageFunction(runtime, "Mcp", {
  functionName: name, logGroup,
  code: lambda.DockerImageCode.fromEcr(images, { tagOrDigest: "live" }),
  memorySize: 1024, timeout: cdk.Duration.seconds(40),
  // Keep the previous verified database until its replacement passes SHA-256.
  ephemeralStorageSize: cdk.Size.mebibytes(1024),
  reservedConcurrentExecutions: 3,
});
fn.addToRolePolicy(new iam.PolicyStatement({
  actions: ["ssm:GetParameter"],
  resources: [runtime.formatArn({ service: "ssm", resource: "parameter",
    resourceName: "lawdiff/mcp/token" })],
}));
const url = fn.addFunctionUrl({ authType: lambda.FunctionUrlAuthType.NONE });
new cdk.CfnOutput(runtime, "Endpoint", { value: url.url });

// Ephemeral OAuth records are shared across concurrent Lambda environments.
const sessions = new cdk.aws_dynamodb.Table(runtime, "OAuthSessions", {
  partitionKey: { name: "id", type: cdk.aws_dynamodb.AttributeType.STRING },
  billingMode: cdk.aws_dynamodb.BillingMode.PAY_PER_REQUEST,
  timeToLiveAttribute: "expires",
  removalPolicy: cdk.RemovalPolicy.DESTROY,
});
sessions.grant(fn, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem");
fn.addEnvironment("OAUTH_TABLE", sessions.tableName);
new cdk.CfnOutput(runtime, "OAuthTable", { value: sessions.tableName });

// CloudWatch supplies gzipped batches. Preserve event IDs, timestamps and streams.
const { aws_kinesisfirehose: firehose, aws_s3: s3, aws_logs_destinations: destinations } = cdk;
const archive = new s3.Bucket(runtime, "McpLogArchive", {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  removalPolicy: cdk.RemovalPolicy.RETAIN,
  lifecycleRules: [{
    id: "ExpireAfterOneYear",
    expiration: cdk.Duration.days(365),
    abortIncompleteMultipartUploadAfter: cdk.Duration.days(1),
  }],
});
const writer = new iam.Role(runtime, "McpArchiveWriter", {
  assumedBy: new iam.ServicePrincipal("firehose.amazonaws.com"),
});
writer.addToPolicy(new iam.PolicyStatement({
  effect: iam.Effect.DENY,
  actions: ["s3:DeleteObject*", "s3:PutObjectRetention", "s3:PutObjectLegalHold"],
  resources: [archive.arnForObjects("*")],
}));
const delivery = new firehose.DeliveryStream(runtime, "McpLogDelivery", {
  destination: new firehose.S3Bucket(archive, {
    role: writer,
    bufferingInterval: cdk.Duration.seconds(60),
    dataOutputPrefix: "live/!{timestamp:yyyy/MM/dd/HH}/",
    errorOutputPrefix: "errors/!{firehose:error-output-type}/",
    fileExtension: ".gz",
  }),
});
new logs.SubscriptionFilter(runtime, "ArchiveAllMcpLogs", {
  logGroup,
  filterPattern: logs.FilterPattern.allEvents(),
  destination: new destinations.FirehoseDestination(delivery),
});
new cdk.CfnOutput(runtime, "McpLogBucket", { value: archive.bucketName });

// Keep service editions independent of both research releases and log expiry.
const editions = new s3.Bucket(runtime, "LawEditions", {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  versioned: true,
  removalPolicy: cdk.RemovalPolicy.RETAIN,
});
fn.addEnvironment("LAW_EDITION_BUCKET", editions.bucketName);
fn.addToRolePolicy(new iam.PolicyStatement({
  actions: ["s3:GetObject"],
  resources: ["current.json", "editions/*.sqlite.gz", "inventories/*.json"].map(key => editions.arnForObjects(key)),
}));
new cdk.CfnOutput(runtime, "LawEditionBucket", { value: editions.bucketName });
// A release counts only after the deployed endpoint passes infra/smoke.py.
// That check signs in with the shared credential and reads the edition pointer.
new iam.Policy(runtime, "ReleaseCheck", { roles: [role], statements: [
  new iam.PolicyStatement({ actions: ["ssm:GetParameter"],
    resources: [runtime.formatArn({ service: "ssm", resource: "parameter",
      resourceName: "lawdiff/mcp/token" })] }),
  new iam.PolicyStatement({ actions: ["s3:GetObject"],
    resources: [editions.arnForObjects("current.json")] }),
] });
